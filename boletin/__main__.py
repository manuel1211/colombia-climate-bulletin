"""Genera uno o varios meses del boletín:

    python -m boletin --year 2026 --month 11
    python -m boletin --year 2026 --month 11 --desde 2026-03     (también los meses anteriores)

La primera vez descarga toda la serie de Earth Engine a `cache/`; después, solo lo que falte.
Con `--sin-descarga` usa la caché tal como está.
"""

import argparse

from . import extraccion, publicar


def main():
    ap = argparse.ArgumentParser(prog="python -m boletin", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--month", type=int, required=True, choices=range(1, 13), metavar="1-12")
    ap.add_argument("--desde", metavar="AAAA-MM", help="genera también los meses desde este")
    ap.add_argument("--sin-descarga", action="store_true")
    a = ap.parse_args()
    hasta = (a.year, a.month)
    desde = tuple(map(int, a.desde.split("-"))) if a.desde else hasta
    if desde > hasta:
        ap.error("--desde es posterior al mes pedido")
    cache = publicar.RAIZ / "cache"
    if not a.sin_descarga:
        extraccion.actualizar(cache, hasta)
    meses = publicar.generar(publicar.RAIZ, cache, desde, hasta)
    print("Meses publicados:", ", ".join(f"{m['year']}-{m['month']:02d}" for m in meses))


if __name__ == "__main__":
    main()
