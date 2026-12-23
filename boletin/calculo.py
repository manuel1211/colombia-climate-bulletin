"""Cálculos sobre las series regionales. Solo pandas: ni archivos ni Earth Engine."""

import pandas as pd

REGIONES = ["Caribe", "Andina", "Pacifica", "Orinoquia", "Amazonia"]
AMBITOS = ["Colombia", *REGIONES]
VARIABLES_T = {"tmean": "T media", "tmax_mean": "Tmax", "tmin_mean": "Tmin"}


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


def _filas(trend, variable, year):
    sub = trend[trend["variable"] == variable]
    for region in AMBITOS:
        serie = sub[sub["region"] == region].set_index("year")
        rank, n, record = rango(serie["value"], year)
        yield region, serie.loc[year], rank, n, record, serie["value"].max()


def _percentil(rank, n):
    return f"p{100 * (n - rank + 1) / n:.0f}"


def ranking_precip(trend, year):
    return pd.DataFrame(
        {
            "Región": region,
            "Valor": fila["value"],
            "Anomalía_mm": fila["anomaly"],
            "Anomalía_%": fila["anomaly_pct"],
            "Rank": f"{rank}/{n}",
            "Percentil": _percentil(rank, n),
            "Récord": f"{maximo:.0f} mm ({record})",
            "Frase": posicion(rank, n, "lluvioso", "seco"),
        }
        for region, fila, rank, n, record, maximo in _filas(trend, "precip", year)
    )


def ranking_temp(trend, year):
    return pd.DataFrame(
        {
            "Variable": etiqueta,
            "Región": region,
            "Valor": fila["value"],
            "Anomalía": fila["anomaly"],
            "Rank": f"{rank}/{n}",
            "Percentil": _percentil(rank, n),
            "Récord": f"{maximo:.1f}°C ({record})",
            "Frase": posicion(rank, n, "cálido", "frío"),
        }
        for variable, etiqueta in VARIABLES_T.items()
        for region, fila, rank, n, record, maximo in _filas(trend, variable, year)
    )


def resumen_precip(resumen, ranking):
    """Pone en el resumen la anomalía regional (promedios espaciales primero).

    El notebook guarda ahí la media de anomalías por píxel, que no coincide con el ranking.
    Los percentiles y las áreas siguen siendo la distribución por píxel.
    """
    salida = resumen.copy()
    salida["Anom. media (%)"] = salida["Región"].map(ranking.set_index("Región")["Anomalía_%"])
    return salida
