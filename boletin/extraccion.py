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
GAUL = "FAO/GAUL_SIMPLIFIED_500m/2015/level1"

FUENTES = {
    "era5": {"coleccion": ERA5, "variables": ["tmean", "tmax_mean", "tmin_mean", "rh", "sm"]},
    "chirps": {"coleccion": CHIRPS, "variables": ["precip"]},
}


def conectar():
    import ee

    warnings.filterwarnings("ignore", category=DeprecationWarning, module="ee")
    ee.Initialize(project=PROYECTO, opt_url="https://earthengine-highvolume.googleapis.com")
    return ee


def _mensual(ee, fuente, year, month):
    """Imagen del mes con una banda por variable."""
    inicio = ee.Date.fromYMD(year, month, 1)
    dias = ee.ImageCollection(FUENTES[fuente]["coleccion"]).filterDate(inicio, inicio.advance(1, "month"))
    if fuente == "chirps":
        return dias.select(["precipitation"], ["precip"]).sum()

    def diaria(img):
        t = img.select("temperature_2m").subtract(273.15)
        td = img.select("dewpoint_temperature_2m").subtract(273.15)
        # Magnus sobre agua: HR = 100 * e(Td) / es(T), con medias diarias.
        rh = img.expression(
            "100 * exp(17.625 * td / (243.04 + td) - 17.625 * t / (243.04 + t))", {"t": t, "td": td}
        ).min(100)
        return ee.Image.cat(
            t.rename("tmean"),
            img.select("temperature_2m_max").subtract(273.15).rename("tmax_mean"),
            img.select("temperature_2m_min").subtract(273.15).rename("tmin_mean"),
            rh.rename("rh"),
            img.select("volumetric_soil_water_layer_1").multiply(100).rename("sm"),
        )

    return dias.map(diaria).mean()


def malla(ee, fuente):
    """Malla nativa recortada a BBOX, en el formato de computePixels."""
    a, _, x0, _, e, y0 = (
        ee.ImageCollection(FUENTES[fuente]["coleccion"]).first().select(0).projection().getInfo()["transform"]
    )
    c0, c1 = int(np.floor((BBOX[0] - x0) / a)), int(np.ceil((BBOX[2] - x0) / a))
    f0, f1 = int(np.floor((BBOX[3] - y0) / e)), int(np.ceil((BBOX[1] - y0) / e))
    return {
        "dimensions": {"width": c1 - c0, "height": f1 - f0},
        "affineTransform": {"scaleX": a, "shearX": 0, "translateX": x0 + c0 * a,
                            "shearY": 0, "scaleY": e, "translateY": y0 + f0 * e},
        "crsCode": "EPSG:4326",
    }


def meses_completos(ee, fuente, year):
    """Meses de `year` que tienen un dato por cada día."""
    dias = (
        ee.ImageCollection(FUENTES[fuente]["coleccion"])
        .filterDate(f"{year}-01-01", f"{year + 1}-01-01")
        .aggregate_array("system:time_start")
        .map(lambda t: ee.Date(t).get("month"))
        .getInfo()
    )
    return [m for m in range(1, 13) if dias.count(m) >= calendar.monthrange(year, m)[1]]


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
    consultas = {
        "departamentos": ee.FeatureCollection(GAUL).filter(ee.Filter.eq("ADM0_NAME", "Colombia"))
        .select(["ADM1_NAME"]),
        "paises": ee.FeatureCollection("USDOS/LSIB_SIMPLE/2017").filterBounds(caja)
        .map(lambda f: f.intersection(caja, 100)).select(["country_co"]),
    }
    for nombre, fc in consultas.items():
        destino = carpeta / f"{nombre}.geojson"
        if not destino.exists():
            destino.write_text(json.dumps(fc.getInfo()), encoding="utf-8")


def actualizar(carpeta, hasta, hilos=30):
    """Completa la caché hasta el mes `hasta` = (año, mes). Falla si ese mes no está completo."""
    ee = conectar()
    carpeta.mkdir(exist_ok=True)
    descargar_limites(ee, carpeta)
    year, month = hasta
    tareas = []
    for fuente in FUENTES:
        completos = meses_completos(ee, fuente, year)
        if month not in completos:
            ultimo = f"{year}-{max(completos):02d}" if completos else f"ninguno de {year}"
            raise SystemExit(
                f"{year}-{month:02d} no está completo en {FUENTES[fuente]['coleccion']} (último mes completo: {ultimo})."
            )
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
