"""Arma los archivos del sitio (CSV, textos, mapas e índice) a partir de la caché."""

import json
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import calculo, campos, mapas, narrativa
from .calculo import VARIABLES

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = {"t": "ERA5-Land • Referencia: 1991–2020 • Crédito: C3S/ECMWF",
          "p": "CHIRPS v3 • Referencia: 1991–2020 • Crédito: UCSB-CHC",
          "h": "ERA5-Land • Referencia: 1991–2020 • Crédito: C3S/ECMWF"}
TITULO = {"tmean": "Temperatura media", "tmax_mean": "Temperatura máxima media",
          "tmin_mean": "Temperatura mínima media", "precip": "Precipitación",
          "rh": "Humedad relativa", "sm": "Humedad del suelo"}


def rutas_mapa(variable, ym):
    """(valor, anomalía). Los nombres de T y P son los que ya usaba el sitio."""
    if variable == "precip":
        return f"img/p_total_{ym}.png", f"img/p_anom_pct_{ym}.png"
    g = VARIABLES[variable]["grupo"]
    return f"img/{g}_{variable}_current_{ym}.png", f"img/{g}_{variable}_anom_{ym}.png"


def archivos_mes(year, month):
    """Todo lo que la página necesita para mostrar un mes."""
    ym = f"{year}{month:02d}"
    salida = [f"data/{g}_{tipo}_{ym}.csv" for g in "tph" for tipo in ("trend", "resumen", "ranking")]
    salida += [f"data/{g}_narrativa_{ym}.md" for g in "tph"] + [f"data/{g}_allmonths_{year}.csv" for g in "tph"]
    salida += [f"data/d_resumen_{ym}.csv", "data/estilos.json"]
    salida += [ruta for v in VARIABLES for ruta in rutas_mapa(v, ym)] + [f"img/panel_{ym}.png"]
    return salida


def escribir_csv(df, ruta):
    df.round(4).to_csv(ruta, index=False, encoding="utf-8", lineterminator="\n")


def anomalia(campo, variable, year, month):
    valor, clim = campo.mes(year, month), campo.climatologia(month)
    if variable == "precip":
        return valor, 100 * (valor - clim) / np.maximum(clim, 1)  # evita dividir por ~0 en zonas áridas
    return valor, valor - clim


def resumenes(ranking, clim, anomalias, pesos):
    """Tablas regionales por grupo. Valor y anomalía salen del ranking: una sola cifra por dato."""
    tablas = {"t": [], "p": [], "h": []}
    for variable, meta in VARIABLES.items():
        u = meta["umbral"]
        filas = ranking[ranking["Variable"] == meta["etiqueta"]].set_index("Región")
        for region in filas.index:  # solo ámbitos con dato
            (k, w), f = pesos[variable][region], filas.loc[region]
            a = anomalias[k]
            areas = [campos.area(a > 0, a, w), campos.area(a > u, a, w), campos.area(a < -u, a, w)]
            if meta["grupo"] == "p":
                fila = {"Región": region, "Precip. media (mm)": f["Valor"], "Clim. (mm)": clim[variable, region],
                        "Anom. media (%)": f["Anomalía_%"]}
                nombres = ("% área anom>0", "% área >+30%", "% área <−30%")
            elif meta["grupo"] == "t":
                fila = {"Variable": meta["etiqueta"], "Región": region, "T mes (°C)": f["Valor"],
                        "Clim. (°C)": clim[variable, region], "Anomalía media (°C)": f["Anomalía"]}
                nombres = ("% área anom>0", "% área >+1°C", "% área <−1°C")
            else:
                fila = {"Variable": meta["etiqueta"], "Región": region, "Valor (%)": f["Valor"],
                        "Clim. (%)": clim[variable, region], "Anomalía media (pp)": f["Anomalía"]}
                nombres = ("% área anom>0", "% área >+5 pp", "% área <−5 pp")
            tablas[meta["grupo"]].append({**fila, **dict(zip(nombres, areas))})
    return {g: pd.DataFrame(f) for g, f in tablas.items()}


def generar_datos(mensual, year, month, anom, pesos, datos):
    ym = f"{year}{month:02d}"
    trend = mensual[mensual["month"] == month]
    trend = trend[trend["year"] <= year]
    primer = int(trend["year"].min())
    ranking = calculo.ranking(trend, year)
    clim = trend[trend["year"] == year].set_index(["variable", "region"])["clim"]
    tablas = resumenes(ranking, clim, anom, pesos)
    tres = calculo.persistencia_3m(mensual, year, month)
    escribir_csv(tres, datos / f"p_persistencia_3m_{ym}.csv")

    columnas = ["variable", "year", "region", "value", "clim", "anomaly"]
    for g in "tph":
        extra = ["anomaly_pct"] if g == "p" else []
        del_grupo = trend[trend["variable"].isin(calculo.variables_de(g))]
        escribir_csv(del_grupo[columnas + extra], datos / f"{g}_trend_{ym}.csv")
        escribir_csv(tablas[g], datos / f"{g}_resumen_{ym}.csv")
        rk = ranking[ranking["Variable"].isin([VARIABLES[v]["etiqueta"] for v in calculo.variables_de(g)])]
        if g == "p":
            rk = rk.rename(columns={"Anomalía": "Anomalía_mm"}).drop(columns="Variable")
        else:
            rk = rk.drop(columns="Anomalía_%")
        escribir_csv(rk, datos / f"{g}_ranking_{ym}.csv")

    textos = {
        "t": narrativa.narrativa_temp(tablas["t"], ranking, year, month, primer),
        "p": narrativa.narrativa_precip(tablas["p"], ranking, tres, year, month, primer),
        "h": narrativa.narrativa_humedad(ranking, year, month, primer),
    }
    for g, texto in textos.items():
        (datos / f"{g}_narrativa_{ym}.md").write_text(texto, encoding="utf-8", newline="\n")


def escribir_departamentos(mensual, datos):
    """Serie mensual completa de cada departamento, para la página "Por departamento"."""
    carpeta = datos / "departamentos"
    carpeta.mkdir(exist_ok=True)
    columnas = ["variable", "year", "month", "value", "clim", "anomaly", "anomaly_pct", "rolling_12"]
    decimales = {c: 3 for c in columnas[3:]}
    for codigo, sub in mensual.groupby("region"):
        sub = sub[columnas].round(decimales)
        sub.loc[sub["variable"] != "precip", "anomaly_pct"] = np.nan
        sub.to_csv(carpeta / f"{codigo}.csv", index=False, encoding="utf-8", lineterminator="\n")


def resumen_departamentos(mensual, nombres, year, month):
    trend = mensual[(mensual["month"] == month) & (mensual["year"] <= year)]
    tabla = calculo.ranking(trend, year, list(nombres.index)).rename(columns={"Región": "Código"})
    tabla.insert(2, "Departamento", tabla["Código"].map(nombres))
    clim = trend[trend["year"] == year].set_index(["variable", "region"])["clim"]
    por_etiqueta = {meta["etiqueta"]: v for v, meta in VARIABLES.items()}
    tabla.insert(4, "Clim.", [clim[por_etiqueta[v], c] for v, c in zip(tabla["Variable"], tabla["Código"])])
    tabla.loc[tabla["Variable"] != "Precipitación", "Anomalía_%"] = np.nan
    return tabla


def escribir_estilos(datos):
    """Colores y límites de los mapas, para que la página use los mismos."""
    campos_estilo = ("colores", "limites", "unidad", "bajo", "alto")
    estilos = {tipo: {v: dict(zip(campos_estilo, e)) for v, e in por_variable.items()}
               for tipo, por_variable in mapas.ESTILO.items()}
    (datos / "estilos.json").write_text(json.dumps(estilos, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


_base = None


def _preparar(raiz, cache):
    global _base
    _base = mapas.Base(campos.leer_regiones(raiz / "geo/regiones.geojson"),
                       campos.leer_departamentos(raiz / "geo/departamentos.geojson")[0], cache)


def _dibujar_mes(raiz, year, month, valor, anom, mallas):
    ym, mes = f"{year}{month:02d}", f"{narrativa.MESES[month - 1]} de {year}"

    def isla(campos_mes, v):
        k = v + campos.SUFIJO_ISLAS
        return (campos_mes[k], mallas[k]) if k in campos_mes else None

    for v, meta in VARIABLES.items():
        rutas = [raiz / r for r in rutas_mapa(v, ym)]
        sub = f"Datos: {FUENTE[meta['grupo']]}"
        mapas.mapa(rutas[0], _base, valor[v], mallas[v], v, "valor", f"{TITULO[v]} • {mes}", sub, isla(valor, v))
        mapas.mapa(rutas[1], _base, anom[v], mallas[v], v, "anom", f"Anomalía • {mes}" if len(TITULO[v]) > 20
                   else f"{TITULO[v]}: anomalía • {mes}", sub if len(TITULO[v]) <= 20 else f"{TITULO[v]} • {sub}",
                   isla(anom, v))
    mapas.panel(
        raiz / f"img/panel_{ym}.png", _base,
        [("Precipitación", anom["precip"], mallas["precip"], "precip", None),
         ("Humedad relativa del aire", anom["rh"], mallas["rh"], "rh", isla(anom, "rh")),
         ("Humedad del suelo", anom["sm"], mallas["sm"], "sm", None),
         ("Temperatura del aire", anom["tmean"], mallas["tmean"], "tmean", isla(anom, "tmean"))],
        f"Anomalías mensuales • {mes}",
        "Datos: CHIRPS v3 (precipitación) y ERA5-Land • Referencia: 1991–2020 • Crédito: UCSB-CHC y C3S/ECMWF",
        "Precipitación: % frente al promedio. Humedad relativa y del suelo (0–7 cm): diferencia en puntos porcentuales (pp).",
    )
    return ym


def escribir_indice(raiz):
    """Publica en data/index.json los meses que tienen todos sus archivos."""
    meses = []
    for ruta in sorted((raiz / "data").glob("p_trend_??????.csv")):
        year, month = int(ruta.stem[-6:-2]), int(ruta.stem[-2:])
        faltan = [a for a in archivos_mes(year, month) if not (raiz / a).exists()]
        if faltan:
            print(f"{year}-{month:02d}: no se publica, faltan {', '.join(faltan)}", file=sys.stderr)
        else:
            meses.append({"year": year, "month": month})
    (raiz / "data/index.json").write_text(json.dumps({"meses": meses}, indent=2) + "\n", encoding="utf-8", newline="\n")
    return meses


def generar(raiz, cache, desde, hasta, procesos=None):
    todos = campos.cargar(cache)
    deptos, nombres = campos.leer_departamentos(raiz / "geo/departamentos.geojson")
    # La serie llega al último mes publicado aunque se regenere uno anterior: los archivos anuales son compartidos.
    indice = raiz / "data/index.json"
    publicados = json.loads(indice.read_text(encoding="utf-8"))["meses"] if indice.exists() else []
    fin = max([hasta, *((m["year"], m["month"]) for m in publicados)])

    def calcular(geometrias):
        pesos = {v: campos.pesos_por_unidad(todos, v, geometrias) for v in VARIABLES}
        serie = campos.series(todos, pesos)
        serie = serie[(serie["year"] * 100 + serie["month"]) <= fin[0] * 100 + fin[1]]
        return pesos, calculo.con_anomalias(serie)

    pesos, mensual = calcular(campos.leer_regiones(raiz / "geo/regiones.geojson"))
    _, por_depto = calcular(deptos)
    mallas = {v: (c.dx, c.x0, c.dy, c.y0) for v, c in todos.items()}
    datos = raiz / "data"
    escribir_departamentos(por_depto, datos)
    escribir_estilos(datos)

    columnas = ["variable", "year", "month", "region", "value", "date", "clim", "anomaly"]
    periodos = [(p.year, p.month) for p in pd.period_range(pd.Period(year=desde[0], month=desde[1], freq="M"),
                                                           pd.Period(year=hasta[0], month=hasta[1], freq="M"))]
    for year in {y for y, _ in periodos}:
        for g in "tph":
            sub = mensual[mensual["variable"].isin(calculo.variables_de(g)) & (mensual["year"] <= year)]
            extra = ["anomaly_pct"] if g == "p" else []
            escribir_csv(sub[columnas + extra + ["rolling_12"]], datos / f"{g}_allmonths_{year}.csv")

    with ProcessPoolExecutor(min(procesos or max(1, os.cpu_count() // 2), 8, len(periodos)),
                             mp_context=multiprocessing.get_context("spawn"),
                             initializer=_preparar, initargs=(raiz, cache)) as grupo:
        pendientes = []
        for year, month in periodos:
            pares = {v: anomalia(c, v.removesuffix(campos.SUFIJO_ISLAS), year, month) for v, c in todos.items()}
            valor, anom = ({v: p[i] for v, p in pares.items()} for i in (0, 1))
            generar_datos(mensual, year, month, anom, pesos, datos)
            escribir_csv(resumen_departamentos(por_depto, nombres, year, month),
                         datos / f"d_resumen_{year}{month:02d}.csv")
            pendientes.append(grupo.submit(_dibujar_mes, raiz, year, month, valor, anom, mallas))
        for p in pendientes:
            print("mapas", p.result(), flush=True)
    return escribir_indice(raiz)
