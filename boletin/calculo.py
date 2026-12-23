"""Cálculos sobre las series regionales. Solo pandas: ni archivos ni Earth Engine."""

import pandas as pd

REF = (1991, 2020)
REGIONES = ["Caribe", "Andina", "Pacifica", "Orinoquia", "Amazonia"]
ARCHIPIELAGO = "San Andres"  # unidad aparte: no entra en el promedio nacional
AMBITOS = ["Colombia", *REGIONES, ARCHIPIELAGO]

# grupo: prefijo de los archivos. umbral: anomalía que define las áreas extremas.
VARIABLES = {
    "tmean": {"grupo": "t", "etiqueta": "T media", "alto": "cálido", "bajo": "frío",
              "dec": 1, "unidad": "°C", "umbral": 1},
    "tmax_mean": {"grupo": "t", "etiqueta": "Tmax", "alto": "cálido", "bajo": "frío",
                  "dec": 1, "unidad": "°C", "umbral": 1},
    "tmin_mean": {"grupo": "t", "etiqueta": "Tmin", "alto": "cálido", "bajo": "frío",
                  "dec": 1, "unidad": "°C", "umbral": 1},
    "precip": {"grupo": "p", "etiqueta": "Precipitación", "alto": "lluvioso", "bajo": "seco",
               "dec": 0, "unidad": " mm", "umbral": 30},
    "rh": {"grupo": "h", "etiqueta": "Humedad relativa", "alto": "húmedo", "bajo": "seco",
           "dec": 1, "unidad": "%", "umbral": 5},
    "sm": {"grupo": "h", "etiqueta": "Humedad del suelo", "alto": "húmedo", "bajo": "seco",
           "dec": 1, "unidad": "%", "umbral": 5},
}


def variables_de(grupo):
    return [v for v, meta in VARIABLES.items() if meta["grupo"] == grupo]


def con_anomalias(series):
    """Agrega clim (media 1991-2020 del mes), anomaly, anomaly_pct, date y rolling_12."""
    df = series.sort_values(["variable", "region", "year", "month"], ignore_index=True)
    clave = ["variable", "region", "month"]
    clim = df[df["year"].between(*REF)].groupby(clave)["value"].mean().rename("clim")
    df = df.join(clim, on=clave)
    df["anomaly"] = df["value"] - df["clim"]
    df["anomaly_pct"] = 100 * df["anomaly"] / df["clim"]
    df["date"] = pd.to_datetime(df[["year", "month"]].assign(day=1)).dt.strftime("%Y-%m-%d")
    df["rolling_12"] = (
        df.groupby(["variable", "region"])["anomaly"].transform(lambda s: s.rolling(12).mean())
    )
    lluvia = df["variable"] == "precip"
    if lluvia.any():
        df.loc[lluvia, "rolling_12"] = rolling_12_precip(df[lluvia])
    return df


def rolling_12_precip(df):
    """Anomalía (%) de los últimos 12 meses: 100 * sum(anomaly) / sum(clim), por región.

    No es la media de 12 porcentajes: así los meses secos pesarían igual que los lluviosos.
    Devuelve una serie con el índice de `df`; los primeros 11 meses quedan vacíos.
    """
    orden = df.sort_values(["region", "year", "month"])
    sumas = orden.groupby("region")[["anomaly", "clim"]].transform(
        lambda s: s.rolling(12).sum()
    )
    return (100 * sumas["anomaly"] / sumas["clim"]).reindex(df.index)


def posicion(rank, n, alto, bajo, genero="o"):
    """Posición contada desde el extremo más cercano: '6.º más seco de 36'.

    `rank` 1 es el valor más alto (más cálido o más lluvioso).
    """
    desde_bajo = n - rank + 1
    if rank == desde_bajo:
        return f"valor mediano de {n}"
    puesto, adjetivo = (rank, alto) if rank < desde_bajo else (desde_bajo, bajo)
    if puesto == 1:
        return f"{'el' if genero == 'o' else 'la'} más {adjetivo} de {n}"
    return f"{puesto}.{'º' if genero == 'o' else 'ª'} más {adjetivo} de {n}"


def rango(valores, year):
    """(rank, n, año del máximo) de `year` en una serie indexada por año; 1 = más alto."""
    return int(valores.rank(ascending=False, method="min")[year]), len(valores), int(valores.idxmax())


def ranking(trend, year, ambitos=AMBITOS):
    """Una fila por variable y ámbito, con el puesto de `year` entre los mismos meses de la serie."""
    filas = []
    for variable, meta in VARIABLES.items():
        for region in ambitos:
            sub = trend[(trend["variable"] == variable) & (trend["region"] == region)].set_index("year")
            if sub.empty:
                continue
            rank, n, record = rango(sub["value"], year)
            fila = sub.loc[year]
            filas.append({
                "Variable": meta["etiqueta"],
                "Región": region,
                "Valor": fila["value"],
                "Anomalía": fila["anomaly"],
                "Anomalía_%": fila["anomaly_pct"],
                "Rank": f"{rank}/{n}",
                "Percentil": f"p{100 * (n - rank + 1) / n:.0f}",
                "Récord": f"{sub['value'].max():.{meta['dec']}f}{meta['unidad']} ({record})",
                "Frase": posicion(rank, n, meta["alto"], meta["bajo"]),
            })
    return pd.DataFrame(filas)


def persistencia_3m(mensual, year, month):
    """Precipitación acumulada en los 3 meses que terminan en year-month, frente a su climatología."""
    fin = pd.Period(year=year, month=month, freq="M")
    trimestre = [((fin - k).year, (fin - k).month) for k in (2, 1, 0)]
    p = mensual[mensual["variable"] == "precip"].set_index(["region", "year", "month"])
    filas = []
    for region in AMBITOS:
        meses = p.loc[[(region, *ym) for ym in trimestre]]
        total, clim = meses["value"].sum(), meses["clim"].sum()
        filas.append({"Región": region, "Acum. 3M (mm)": total, "Clim. 3M (mm)": clim,
                      "Anom. 3M (%)": 100 * (total - clim) / clim})
    return pd.DataFrame(filas)
