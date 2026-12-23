"""Mapas PNG con el estilo de los Climate Bulletins de C3S (sin sus logos)."""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import PathPatch
from matplotlib.path import Path as Trazo
from PIL import Image
from shapely.geometry import box

from .calculo import ARCHIPIELAGO

for _f in (Path(__file__).parent / "fuentes").glob("*.ttf"):
    font_manager.fontManager.addfont(_f)
plt.rcParams.update({"font.family": ["Roboto Condensed", "DejaVu Sans"], "text.color": "#333c4e"})

AZUL, GRIS = "#34456b", "#7a808a"
VENTANA = (-79.6, -4.6, -66.4, 12.9)
# Recuadros ampliados de las islas: (nombre, centro lon, centro lat, borde izquierdo en el mapa principal).
ISLAS = [("San Andrés", -81.715, 12.54, -79.35), ("Providencia", -81.375, 13.36, -77.45)]
LADO_ISLA, LADO_RECUADRO, BASE_RECUADRO = 0.15, 1.7, 10.75  # grados
_CAFE = ["#5c3205", "#8f5a14", "#b9812f", "#d4b06a", "#e9d6a5", "#f7eedb"]
_LLUVIA = ["#e6f0f8", "#bcd7ec", "#8bbbdc", "#5597c8", "#2b6ba8", "#123f75"]
_HR = ["#eeedf6", "#d3d1e8", "#b1acd3", "#8b82bd", "#6a51a3", "#3f1d7d"]
_SUELO = ["#e3f3f0", "#bfe3db", "#8fcdc1", "#55ab9f", "#1f7f75", "#064e46"]
_TEMP = ["#1f3b78", "#3f6fb5", "#63a5d6", "#93cbea", "#c2e4f5", "#e8f4fa",
         "#fff3cf", "#ffd98a", "#fdab4f", "#f3703a", "#d62f2b", "#8c1420"]
_ABS_T = ["#2c4f8f", "#5e97c9", "#a5d0e6", "#dcedc8", "#fff3b0", "#ffd98a", "#fdab4f", "#f3703a", "#d62f2b", "#8c1420"]
_ABS_T_LIM = [5, 10, 14, 18, 21, 24, 27, 30, 33]

# Paleta con un color más que intervalos: los extremos son los triángulos de la barra.
# Las anomalías cambian de tono exactamente en 0, así el color siempre indica el signo.
ESTILO = {
    "anom": {
        "tmean": (_TEMP, [-3, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, 3], "°C", "Más frío que el promedio", "Más cálido que el promedio"),
        "precip": (_CAFE + _LLUVIA, [-75, -50, -30, -20, -10, 0, 10, 20, 30, 50, 75], "%", "Más seco que el promedio", "Más lluvioso que el promedio"),
        "rh": (_CAFE + _HR, [-10, -8, -6, -4, -2, 0, 2, 4, 6, 8, 10], " pp", "Más seco que el promedio", "Más húmedo que el promedio"),
        "sm": (_CAFE + _SUELO, [-10, -8, -6, -4, -2, 0, 2, 4, 6, 8, 10], " pp", "Más seco que el promedio", "Más húmedo que el promedio"),
    },
    "valor": {
        "tmean": (_ABS_T, _ABS_T_LIM, "°C", "", ""),
        "precip": (["#f7f3ea", *_LLUVIA, "#0b2a52"], [25, 50, 100, 200, 300, 450, 600], " mm", "", ""),
        "rh": (["#d4b06a", "#f7eedb", *_HR], [60, 65, 70, 75, 80, 85, 90], "%", "", ""),
        "sm": (["#d4b06a", "#f7eedb", *_SUELO], [15, 20, 25, 30, 35, 40, 45], "%", "", ""),
    },
}
for _tipo in ESTILO.values():
    _tipo["tmax_mean"] = _tipo["tmin_mean"] = _tipo["tmean"]


def _trazo(geometria):
    """Contorno de matplotlib a partir de un (multi)polígono, con sus huecos."""
    vertices, codigos = [], []
    for poligono in getattr(geometria, "geoms", [geometria]):
        if poligono.geom_type != "Polygon":
            continue
        for anillo in (poligono.exterior, *poligono.interiors):
            xy = np.asarray(anillo.coords)[:, :2]
            vertices.append(xy)
            codigos += [Trazo.MOVETO, *[Trazo.LINETO] * (len(xy) - 2), Trazo.CLOSEPOLY]
    return Trazo(np.concatenate(vertices), codigos)


class Base:
    """Geometrías ya preparadas para dibujar."""

    def __init__(self, regiones, carpeta):
        self.islas = _trazo(regiones[ARCHIPIELAGO])
        regiones = regiones.drop(ARCHIPIELAGO)
        self.regiones = {r: _trazo(g) for r, g in regiones.items()}
        self.rotulos = {r: g.representative_point().coords[0] for r, g in regiones.items()}
        pais = regiones.union_all().buffer(0.01).buffer(-0.01)
        self.pais = _trazo(pais)
        marco = box(*VENTANA).buffer(1)
        paises = gpd.read_file(carpeta / "paises.geojson")
        vecinos = paises[paises["country_co"] != "CO"].geometry.make_valid().intersection(marco)
        self.vecinos = [_trazo(g) for g in vecinos if not g.is_empty and "Polygon" in g.geom_type]
        deptos = gpd.read_file(carpeta / "departamentos.geojson").geometry.make_valid().simplify(0.01)
        self.deptos = [_trazo(g) for g in deptos if "Polygon" in g.geom_type]


def _recuadros(ax, base, campo, extent, cmap, norma):
    """Las islas, unas 11 veces más grandes que el resto del mapa."""
    for nombre, lon, lat, x in ISLAS:
        r = ax.inset_axes((x, BASE_RECUADRO, LADO_RECUADRO, LADO_RECUADRO), transform=ax.transData, zorder=6)
        r.set_facecolor("white")
        r.add_patch(PathPatch(base.islas, fc="#c9cdd3", ec="none"))
        im = r.imshow(np.ma.masked_invalid(campo), cmap=cmap, norm=norma, interpolation="nearest",
                      extent=extent, zorder=2)
        im.set_clip_path(base.islas, r.transData)
        r.add_patch(PathPatch(base.islas, fc="none", ec="#1f2530", lw=0.6, zorder=4))
        m = LADO_ISLA / 2
        r.set(xlim=(lon - m, lon + m), ylim=(lat - m, lat + m), xticks=[], yticks=[], aspect="equal")
        r.spines[:].set(color="#8a919c", linewidth=0.7)
        dentro = (abs(np.linspace(extent[0], extent[1], campo.shape[1], endpoint=False) - lon) < m)
        filas = (abs(np.linspace(extent[3], extent[2], campo.shape[0], endpoint=False) - lat) < m)
        sin_dato = not np.isfinite(campo[np.ix_(filas, dentro)]).any()
        r.set_xlabel(nombre + ("\n(sin dato)" if sin_dato else ""), fontsize=7.5, color="#333c4e", labelpad=2)


def dibujar(ax, base, campo, xyt, variable, tipo, rotulos=False):
    """Pinta el campo recortado a Colombia. `xyt` = (dx, x0, dy, y0) de la malla."""
    colores, limites, *_ = ESTILO[tipo][variable]
    cmap = ListedColormap(colores[1:-1]).with_extremes(under=colores[0], over=colores[-1])
    norma = BoundaryNorm(limites, len(limites) - 1)
    for t in base.vecinos:
        ax.add_patch(PathPatch(t, fc="#eef0f2", ec="white", lw=0.8))
    ax.add_patch(PathPatch(base.pais, fc="#c9cdd3", ec="none"))  # se ve donde no hay dato
    dx, x0, dy, y0 = xyt
    alto, ancho = campo.shape
    extent = (x0, x0 + ancho * dx, y0 + alto * dy, y0)
    im = ax.imshow(np.ma.masked_invalid(campo), cmap=cmap, norm=norma, interpolation="nearest",
                   extent=extent, zorder=2)
    recorte = PathPatch(base.pais, transform=ax.transData, fc="none", ec="none")
    ax.add_patch(recorte)
    im.set_clip_path(recorte)
    for t in base.deptos:
        p = ax.add_patch(PathPatch(t, fc="none", ec="#33333355", lw=0.25, zorder=3))
        p.set_clip_path(base.pais, ax.transData)
    for t in base.regiones.values():
        ax.add_patch(PathPatch(t, fc="none", ec="#1f2530", lw=0.8, zorder=4))
    if rotulos:
        from .narrativa import NOMBRES
        for r, (x, y) in base.rotulos.items():
            ax.text(x, y, NOMBRES.get(r, r), ha="center", va="center", fontsize=8.5, weight="bold", zorder=5,
                    bbox={"fc": "white", "ec": "none", "alpha": 0.7, "pad": 1.5})
    ax.set(xlim=(VENTANA[0], VENTANA[2]), ylim=(VENTANA[1], VENTANA[3]), xticks=[], yticks=[], aspect="equal")
    ax.spines[:].set(color="#b9bfc8", linewidth=0.8)
    _recuadros(ax, base, campo, extent, cmap, norma)
    return im


def _numero(v):
    return f"{v:g}".replace("-", "−")


def barra(fig, cax, im, variable, tipo, vertical=False):
    _, limites, unidad, bajo, alto = ESTILO[tipo][variable]
    cb = fig.colorbar(im, cax=cax, orientation="vertical" if vertical else "horizontal", extend="both",
                      spacing="uniform", drawedges=True, ticks=limites, extendfrac=0.07)
    cb.outline.set_visible(False)
    cb.dividers.set(color="white", linewidth=1.5)
    etiquetas = [_numero(v) for v in limites]
    etiquetas[-1] += unidad
    cax.tick_params(length=0, labelsize=9, pad=3)
    if vertical:
        cax.set_yticklabels(etiquetas)
        return
    cax.set_xticklabels(etiquetas)
    colores = ESTILO[tipo][variable][0]
    if bajo:
        cax.text(0, 1.35, bajo, transform=cax.transAxes, fontsize=9, color=colores[1], ha="left", va="bottom")
        cax.text(1, 1.35, alto, transform=cax.transAxes, fontsize=9, color=colores[-2], ha="right", va="bottom")


def guardar(fig, ruta):
    """PNG con paleta de 256 colores: pesa unas 3 veces menos y no se nota en estos mapas."""
    memoria = io.BytesIO()
    fig.savefig(memoria, dpi=170, facecolor="white")
    plt.close(fig)
    Image.open(memoria).convert("RGB").quantize(256, dither=Image.Dither.NONE).save(ruta, optimize=True)


def mapa(ruta, base, campo, xyt, variable, tipo, titulo, subtitulo):
    fig = plt.figure(figsize=(5.4, 7.6))
    fig.text(0.5, 0.965, titulo, ha="center", va="center", fontsize=15, weight="bold", color=AZUL)
    fig.text(0.5, 0.932, subtitulo, ha="center", va="center", fontsize=9, color=GRIS)
    im = dibujar(fig.add_axes((0.03, 0.115, 0.94, 0.80)), base, campo, xyt, variable, tipo, rotulos=True)
    barra(fig, fig.add_axes((0.1, 0.052, 0.8, 0.02)), im, variable, tipo)
    guardar(fig, ruta)


def panel(ruta, base, paneles, titulo, subtitulo, nota):
    """Cuatro anomalías en 2 x 2. `paneles`: [(título, campo, malla, variable)]."""
    fig = plt.figure(figsize=(9.4, 11.6))
    fig.text(0.5, 0.977, titulo, ha="center", va="center", fontsize=20, weight="bold", color=AZUL)
    fig.text(0.5, 0.952, subtitulo, ha="center", va="center", fontsize=11, color=GRIS)
    for i, (nombre, campo, xyt, variable) in enumerate(paneles):
        x, y = 0.025 + 0.495 * (i % 2), 0.502 - 0.462 * (i // 2)
        ax = fig.add_axes((x, y, 0.385, 0.414))
        ax.set_title(nombre, fontsize=14, weight="bold", color=AZUL, pad=5)
        im = dibujar(ax, base, campo, xyt, variable, "anom")
        barra(fig, fig.add_axes((x + 0.397, y + 0.03, 0.014, 0.354)), im, variable, "anom", vertical=True)
    fig.text(0.5, 0.017, nota, ha="center", va="center", fontsize=9.5, color=GRIS)
    guardar(fig, ruta)
