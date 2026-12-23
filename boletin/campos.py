"""Campos mensuales en caché -> promedios regionales y climatología. No usa la red."""

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.features import rasterize
from rasterio.transform import Affine

from .calculo import AMBITOS, REF, REGIONES
from .extraccion import FUENTES

SUBPIXEL = 10  # cada celda se divide en 10 x 10 para estimar qué fracción cae en la región


def leer_regiones(ruta):
    gdf = gpd.read_file(ruta).set_index("region")
    unidades = AMBITOS[1:]
    faltan = set(unidades) - set(gdf.index)
    if faltan:
        raise SystemExit(f"{ruta} no tiene las regiones {', '.join(sorted(faltan))}.")
    return gdf.loc[unidades, "geometry"]


class Campo:
    """Una variable en su malla: `datos[i]` es el campo del mes `meses[i]` = (año, mes)."""

    def __init__(self, datos, meses, transform):
        self.datos, self.meses = datos, meses
        self.dx, self.x0, self.dy, self.y0 = transform
        self.indice = {ym: i for i, ym in enumerate(meses)}

    def mes(self, year, month):
        return self.datos[self.indice[year, month]]

    def climatologia(self, month):
        return np.mean([self.mes(y, month) for y in range(REF[0], REF[1] + 1)], axis=0)

    def pesos(self, geometria):
        """Área relativa de cada celda dentro de la geometría."""
        alto, ancho = self.datos.shape[1:]
        fino = rasterize(
            [geometria], out_shape=(alto * SUBPIXEL, ancho * SUBPIXEL),
            transform=Affine(self.dx / SUBPIXEL, 0, self.x0, 0, self.dy / SUBPIXEL, self.y0),
        )
        fraccion = fino.reshape(alto, SUBPIXEL, ancho, SUBPIXEL).mean(axis=(1, 3))
        lat = self.y0 + (np.arange(alto) + 0.5) * self.dy
        return fraccion * np.cos(np.radians(lat))[:, None]


def cargar(carpeta):
    """{variable: Campo} con todos los años de la caché."""
    campos = {}
    for fuente, meta in FUENTES.items():
        partes, meses, transform = {v: [] for v in meta["variables"]}, [], None
        for ruta in sorted(carpeta.glob(f"{fuente}_????.npz")):
            with np.load(ruta) as z:
                transform = z["transform"].tolist()
                meses += [(int(ruta.stem[-4:]), int(m)) for m in z["meses"]]
                for v in partes:
                    partes[v].append(z[v])
        for v, trozos in partes.items():
            campos[v] = Campo(np.concatenate(trozos), meses, transform)
    return campos


def pesos_por_ambito(campo, regiones):
    pesos = {r: campo.pesos(g) for r, g in regiones.items()}
    return {"Colombia": sum(pesos[r] for r in REGIONES), **pesos}


def media(campo2d, pesos):
    """Promedio ponderado por área sobre las celdas con dato (NaN si no hay ninguna)."""
    usar = np.isfinite(campo2d) & (pesos > 0)
    return float(np.average(campo2d[usar], weights=pesos[usar])) if usar.any() else np.nan


def area(condicion, campo2d, pesos):
    """% del área con dato que cumple la condición."""
    return round(100 * media(np.where(np.isfinite(campo2d), condicion, np.nan), pesos), 1)


def series(campos, regiones):
    """Tabla larga variable, year, month, region, value. Omite los ámbitos sin ninguna celda con dato."""
    filas = []
    for variable, campo in campos.items():
        for region, w in pesos_por_ambito(campo, regiones).items():
            valores = [media(campo2d, w) for campo2d in campo.datos]
            if not np.isnan(valores).all():
                filas += [(variable, y, m, region, v) for (y, m), v in zip(campo.meses, valores)]
    return pd.DataFrame(filas, columns=["variable", "year", "month", "region", "value"])
