"""Regenera los archivos derivados a partir de las series publicadas, sin Earth Engine.

    python -m boletin.regenerar

Parte de `{t,p}_trend`, `{t,p}_resumen` y `p_allmonths`, y reescribe rankings, narrativas,
la anomalía de `p_resumen`, el `rolling_12` de `p_allmonths` y `data/index.json`.
Ejecutarlo dos veces da el mismo resultado.
"""

import json
import re
import sys
from pathlib import Path

import pandas as pd

from . import calculo, narrativa

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVOS_MES = [
    *(f"data/{v}_{tipo}_{{ym}}.csv" for v in "tp" for tipo in ("trend", "resumen", "ranking")),
    "data/t_narrativa_{ym}.md",
    "data/p_narrativa_{ym}.md",
    *(f"img/t_{v}_{m}_{{ym}}.png" for v in calculo.VARIABLES_T for m in ("current", "anom")),
    "img/p_total_{ym}.png",
    "img/p_anom_pct_{ym}.png",
    "data/t_allmonths_{y}.csv",
    "data/p_allmonths_{y}.csv",
]


def leer(ruta):
    return pd.read_csv(ruta, float_precision="round_trip")


def escribir_csv(df, ruta):
    df.to_csv(ruta, index=False, encoding="utf-8", lineterminator="\n")


def escribir_texto(texto, ruta):
    ruta.write_text(texto, encoding="utf-8", newline="\n")


def regenerar_mes(datos, year, month):
    ym = f"{year}{month:02d}"
    p_trend, t_trend = leer(datos / f"p_trend_{ym}.csv"), leer(datos / f"t_trend_{ym}.csv")
    p_rank, t_rank = calculo.ranking_precip(p_trend, year), calculo.ranking_temp(t_trend, year)
    p_res = calculo.resumen_precip(leer(datos / f"p_resumen_{ym}.csv"), p_rank)
    t_res = leer(datos / f"t_resumen_{ym}.csv")

    escribir_csv(p_rank, datos / f"p_ranking_{ym}.csv")
    escribir_csv(t_rank, datos / f"t_ranking_{ym}.csv")
    escribir_csv(p_res, datos / f"p_resumen_{ym}.csv")
    escribir_texto(narrativa.narrativa_precip(p_res, p_rank, year, month, p_trend["year"].min()),
                   datos / f"p_narrativa_{ym}.md")
    escribir_texto(narrativa.narrativa_temp(t_res, t_rank, year, month, t_trend["year"].min()),
                   datos / f"t_narrativa_{ym}.md")


def regenerar(raiz=RAIZ):
    datos = raiz / "data"
    for ruta in sorted(datos.glob("p_allmonths_*.csv")):
        df = leer(ruta)
        df["rolling_12"] = calculo.rolling_12_precip(df)
        escribir_csv(df, ruta)

    publicados = []
    for ruta in sorted(datos.glob("p_trend_*.csv")):
        year, month = map(int, re.fullmatch(r"p_trend_(\d{4})(\d{2})", ruta.stem).groups())
        ym = f"{year}{month:02d}"
        # Rankings y narrativas los crea este módulo; lo demás tiene que existir ya.
        faltan = [a for a in (f.format(ym=ym, y=year) for f in ARCHIVOS_MES)
                  if not (raiz / a).exists() and "_ranking_" not in a and "_narrativa_" not in a]
        if faltan:
            print(f"{ym}: no se publica, faltan {', '.join(faltan)}", file=sys.stderr)
            continue
        regenerar_mes(datos, year, month)
        publicados.append({"year": year, "month": month})

    escribir_texto(json.dumps({"meses": publicados}, indent=2) + "\n", datos / "index.json")
    return publicados


if __name__ == "__main__":
    meses = regenerar()
    print("Meses publicados:", ", ".join(f"{m['year']}-{m['month']:02d}" for m in meses))
