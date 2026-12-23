"""Descarga de Earth Engine: campos mensuales sobre Colombia y límites. Es el único módulo que usa la red.

Guarda un archivo por fuente y año en `cache/`, con los meses completos en la malla nativa.
Lo demás (promedios regionales, climatología, mapas) se calcula en local a partir de ahí.
"""

import calendar
import json
import os
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np

PROYECTO = os.environ.get("EE_PROJECT", "climamensualcolombia")
INICIO = 1984
BBOX = (-82.0, -4.6, -66.5, 13.7)  # oeste, sur, este, norte; incluye San Andrés

ERA5 = "ECMWF/ERA5_LAND/DAILY_AGGR"
CHIRPS = "UCSB-CHC/CHIRPS/V3/DAILY_RNL"  # DAILY_SAT empieza en 1998
ERA5_GLOBAL = "ECMWF/ERA5/HOURLY"  # ~28 km; a diferencia de ERA5-Land, también cubre el mar

FUENTES = {
    "era5": {"coleccion": ERA5, "variables": ["tmean", "tmax_mean", "tmin_mean", "rh", "sm"], "bbox": BBOX},
    "chirps": {"coleccion": CHIRPS, "variables": ["precip"], "bbox": BBOX},
    # San Andrés y Providencia, donde ERA5-Land no tiene datos.
    "era5islas": {"coleccion": ERA5_GLOBAL, "variables": ["tmean", "tmax_mean", "tmin_mean", "rh"],
                  "bbox": (-81.9, 12.3, -81.2, 13.5), "por_dia": 24},
}


def conectar():
    import ee

    warnings.filterwarnings("ignore", category=DeprecationWarning, module="ee")
    # En GitHub Actions, la clave JSON de la cuenta de servicio llega en EE_SERVICE_ACCOUNT_KEY.
    clave, credenciales = os.environ.get("EE_SERVICE_ACCOUNT_KEY", "").strip(), "persistent"
    if clave:
        try:
            correo = json.loads(clave)["client_email"]
        except (ValueError, KeyError, TypeError):
            # `from None`: el error original podría mostrar parte de la clave.
            raise SystemExit("EE_SERVICE_ACCOUNT_KEY no es la clave JSON completa de una cuenta de servicio.") from None
        credenciales = ee.ServiceAccountCredentials(correo, key_data=clave)
    ee.Initialize(credenciales, project=PROYECTO, opt_url="https://earthengine-highvolume.googleapis.com")
    return ee


def _humedad_relativa(t, td):
    """Magnus sobre agua, con medias diarias en °C: HR = 100 * e(Td) / es(T)."""
    return t.expression(
        "100 * exp(17.625 * td / (243.04 + td) - 17.625 * t / (243.04 + t))", {"t": t, "td": td}
    ).min(100).rename("rh")


def _mensual(ee, fuente, year, month):
    """Imagen del mes con una banda por variable."""
    inicio = ee.Date.fromYMD(year, month, 1)
    dias = ee.ImageCollection(FUENTES[fuente]["coleccion"]).filterDate(inicio, inicio.advance(1, "month"))
    if fuente == "chirps":
        return dias.select(["precipitation"], ["precip"]).sum()

    def diaria(img):
        t = img.select("temperature_2m").subtract(273.15)
        td = img.select("dewpoint_temperature_2m").subtract(273.15)
        return ee.Image.cat(
            t.rename("tmean"),
            img.select("temperature_2m_max").subtract(273.15).rename("tmax_mean"),
            img.select("temperature_2m_min").subtract(273.15).rename("tmin_mean"),
            _humedad_relativa(t, td),
            img.select("volumetric_soil_water_layer_1").multiply(100).rename("sm"),
        )

    def de_horas(d):
        dia = inicio.advance(d, "day")
        horas = dias.filterDate(dia, dia.advance(1, "day"))
        t = horas.select("temperature_2m")
        media = t.mean().subtract(273.15)
        td = horas.select("dewpoint_temperature_2m").mean().subtract(273.15)
        return ee.Image.cat(
            media.rename("tmean"),
            t.max().subtract(273.15).rename("tmax_mean"),
            t.min().subtract(273.15).rename("tmin_mean"),
            _humedad_relativa(media, td),
        )

    if fuente == "era5islas":
        n = calendar.monthrange(year, month)[1]
        return ee.ImageCollection(ee.List.sequence(0, n - 1).map(de_horas)).mean()
    return dias.map(diaria).mean()


def malla(ee, fuente):
    """Malla nativa recortada a la caja de la fuente, en el formato de computePixels."""
    caja = FUENTES[fuente]["bbox"]
    a, _, x0, _, e, y0 = (
        ee.ImageCollection(FUENTES[fuente]["coleccion"]).first().select(0).projection().getInfo()["transform"]
    )
    c0, c1 = int(np.floor((caja[0] - x0) / a)), int(np.ceil((caja[2] - x0) / a))
    f0, f1 = int(np.floor((caja[3] - y0) / e)), int(np.ceil((caja[1] - y0) / e))
    return {
        "dimensions": {"width": c1 - c0, "height": f1 - f0},
        "affineTransform": {"scaleX": a, "shearX": 0, "translateX": x0 + c0 * a,
                            "shearY": 0, "scaleY": e, "translateY": y0 + f0 * e},
        "crsCode": "EPSG:4326",
    }


def meses_completos(ee, fuente, year):
    """Meses de `year` que tienen todos sus días (o todas sus horas)."""
    coleccion = ee.ImageCollection(FUENTES[fuente]["coleccion"])
    por_dia = FUENTES[fuente].get("por_dia", 1)

    def cuantas(m):
        inicio = ee.Date.fromYMD(year, m, 1)
        return coleccion.filterDate(inicio, inicio.advance(1, "month")).size()

    n = ee.List([cuantas(m) for m in range(1, 13)]).getInfo()
    return [m for m in range(1, 13) if n[m - 1] >= por_dia * calendar.monthrange(year, m)[1]]


def faltantes(completos, year, month):
    """Un mensaje por cada fuente que aún no tiene completo el mes. `completos`: {fuente: meses}."""
    mensajes = []
    for fuente, meses in completos.items():
        if month not in meses:
            ultimo = f"{year}-{max(meses):02d}" if meses else f"ninguno de {year}"
            mensajes.append(f"{year}-{month:02d} no está completo en {FUENTES[fuente]['coleccion']} "
                            f"(último mes completo: {ultimo}).")
    return mensajes


def descargar_mes(ee, fuente, year, month, rejilla):
    # Un mes por petición: un año de ERA5-Land excede la memoria de Earth Engine.
    imagen = _mensual(ee, fuente, year, month).toFloat().unmask(-9999)
    return ee.data.computePixels({"expression": imagen, "fileFormat": "NUMPY_NDARRAY", "grid": rejilla})


def guardar_anio(fuente, year, meses, rejilla, crudos, carpeta):
    datos = {v: np.stack([c[v] for c in crudos]) for v in FUENTES[fuente]["variables"]}
    datos = {v: np.where(a <= -9000, np.nan, a).astype("float32") for v, a in datos.items()}
    t = rejilla["affineTransform"]
    destino = carpeta / f"{fuente}_{year}.npz"
    temporal = destino.with_suffix(".tmp.npz")
    np.savez_compressed(temporal, meses=np.array(meses),
                        transform=[t["scaleX"], t["translateX"], t["scaleY"], t["translateY"]], **datos)
    temporal.replace(destino)


def descargar_limites(ee, carpeta):
    caja = ee.Geometry.Rectangle([BBOX[0] - 2, BBOX[1] - 2, BBOX[2] + 2, BBOX[3] + 2], "EPSG:4326", False)
    destino = carpeta / "paises.geojson"
    if not destino.exists():
        paises = (ee.FeatureCollection("USDOS/LSIB_SIMPLE/2017").filterBounds(caja)
                  .map(lambda f: f.intersection(caja, 100)).select(["country_co"]))
        destino.write_text(json.dumps(paises.getInfo()), encoding="utf-8")


def actualizar(carpeta, hasta, hilos=30):
    """Completa la caché hasta el mes `hasta` = (año, mes). Falla si ese mes no está completo."""
    ee = conectar()
    carpeta.mkdir(exist_ok=True)
    descargar_limites(ee, carpeta)
    year, month = hasta
    tareas = []
    por_fuente = {fuente: meses_completos(ee, fuente, year) for fuente in FUENTES}
    if mensajes := faltantes(por_fuente, year, month):
        raise SystemExit("\n".join(mensajes))
    for fuente, completos in por_fuente.items():
        rejilla = malla(ee, fuente)
        for y in range(INICIO, year + 1):
            quiere = completos if y == year else list(range(1, 13))
            archivo = carpeta / f"{fuente}_{y}.npz"
            if archivo.exists():
                with np.load(archivo) as z:
                    if set(quiere) <= set(z["meses"].tolist()):
                        continue
            tareas.append((fuente, y, quiere, rejilla))
    with ThreadPoolExecutor(hilos) as grupo:
        pedidos = [
            (fuente, y, meses, rejilla, [grupo.submit(descargar_mes, ee, fuente, y, m, rejilla) for m in meses])
            for fuente, y, meses, rejilla in tareas
        ]
        for fuente, y, meses, rejilla, partes in pedidos:
            guardar_anio(fuente, y, meses, rejilla, [p.result() for p in partes], carpeta)
            print(f"{fuente} {y}", flush=True)
    return len(tareas)
