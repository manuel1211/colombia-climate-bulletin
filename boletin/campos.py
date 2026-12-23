"""Campos mensuales en caché -> promedios regionales y climatología. No usa la red."""

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.features import rasterize
from rasterio.transform import Affine

from .calculo import AMBITOS, ARCHIPIELAGO, REF, REGIONES
from .extraccion import FUENTES

SUFIJO_ISLAS = "@islas"  # campos de ERA5 que cubren San Andrés y Providencia
SUBPIXEL = 10  # cada celda se divide en 10 x 10 para estimar qué fracción cae en la región


def leer_regiones(ruta):
    gdf = gpd.read_file(ruta).set_index("region")
    unidades = AMBITOS[1:]
    faltan = set(unidades) - set(gdf.index)
    if faltan:
        raise SystemExit(f"{ruta} no tiene las regiones {', '.join(sorted(faltan))}.")
    return gdf.loc[unidades, "geometry"]


def leer_departamentos(ruta):
    """(geometrías, nombres), indexados por código DANE."""
    gdf = gpd.read_file(ruta, dtype={"codigo": str}).set_index("codigo")
    return gdf["geometry"], gdf["nombre"]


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
    """{variable: Campo} con todos los años de la caché; los de las islas llevan el sufijo `@islas`."""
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
            campos[v + (SUFIJO_ISLAS if fuente == "era5islas" else "")] = Campo(np.concatenate(trozos), meses, transform)
    return campos


def clave(variable, unidad, campos):
    """Qué campo describe la unidad: el archipiélago usa los de las islas cuando existen."""
    islas = variable + SUFIJO_ISLAS
    return islas if unidad in (ARCHIPIELAGO, "88") and islas in campos else variable


def pesos_por_unidad(campos, variable, geometrias):
    """{unidad: (clave del campo, pesos)}. Agrega Colombia si están las regiones naturales."""
    pesos = {}
    for unidad, g in geometrias.items():
        k = clave(variable, unidad, campos)
        pesos[unidad] = (k, campos[k].pesos(g))
    if set(REGIONES) <= set(pesos):
        pesos = {"Colombia": (variable, sum(pesos[r][1] for r in REGIONES)), **pesos}
    return pesos


def media(campo2d, pesos):
    """Promedio ponderado por área sobre las celdas con dato (NaN si no hay ninguna)."""
    usar = np.isfinite(campo2d) & (pesos > 0)
    return float(np.average(campo2d[usar], weights=pesos[usar])) if usar.any() else np.nan


def area(condicion, campo2d, pesos):
    """% del área con dato que cumple la condición."""
    return round(100 * media(np.where(np.isfinite(campo2d), condicion, np.nan), pesos), 1)


def medias(datos, pesos):
    """`media` de cada mes de una pila de campos."""
    usar = pesos > 0
    v, w = datos[:, usar].astype(float), pesos[usar]
    peso = np.isfinite(v) @ w
    return np.divide(np.nan_to_num(v) @ w, peso, out=np.full(len(v), np.nan), where=peso > 0)


def series(campos, pesos):
    """Tabla larga variable, year, month, region, value. Omite las unidades sin ninguna celda con dato.

    `pesos`: {variable: resultado de pesos_por_unidad}.
    """
    filas = []
    for variable, por_unidad in pesos.items():
        for unidad, (k, w) in por_unidad.items():
            valores = medias(campos[k].datos, w)
            if not np.isnan(valores).all():
                filas += [(variable, y, m, unidad, v) for (y, m), v in zip(campos[k].meses, valores)]
    return pd.DataFrame(filas, columns=["variable", "year", "month", "region", "value"])
