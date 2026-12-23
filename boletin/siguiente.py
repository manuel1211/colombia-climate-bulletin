"""Dice cuál es el siguiente mes por publicar y si sus datos ya están completos:

    python -m boletin.siguiente

En GitHub Actions deja `mes`, `year`, `month` y `listo` como salidas del paso. Termina con error si el mes
lleva más de PLAZO días esperando datos, para que GitHub avise por correo.
"""

import datetime as dt
import json
import os

import pandas as pd

from . import extraccion, publicar

PLAZO = 45  # días desde el fin del mes


def siguiente_mes(publicados, hoy):
    """Mes que sigue al último publicado, o None si todavía no ha terminado."""
    ultimo = max(pd.Period(year=m["year"], month=m["month"], freq="M") for m in publicados)
    siguiente = ultimo + 1
    return siguiente if siguiente < pd.Period(hoy, freq="M") else None


def salida(**valores):
    if ruta := os.environ.get("GITHUB_OUTPUT"):
        with open(ruta, "a", encoding="utf-8") as f:
            f.writelines(f"{k}={v}\n" for k, v in valores.items())


def main(hoy=None):
    hoy = hoy or dt.date.today()
    publicados = json.loads((publicar.RAIZ / "data/index.json").read_text(encoding="utf-8"))["meses"]
    mes = siguiente_mes(publicados, hoy)
    ee = extraccion.conectar()
    if mes is None:
        ee.Number(1).getInfo()  # prueba la credencial aunque no haya nada que generar
        salida(listo="false")
        print("Nada pendiente: el último mes terminado ya está publicado. Earth Engine responde.")
        return
    completos = {f: extraccion.meses_completos(ee, f, mes.year) for f in extraccion.FUENTES}
    mensajes = extraccion.faltantes(completos, mes.year, mes.month)
    salida(mes=mes, year=mes.year, month=mes.month, listo="false" if mensajes else "true")
    print("\n".join(mensajes) or f"{mes} está completo en todas las fuentes.")
    espera = (hoy - mes.end_time.date()).days
    if mensajes and espera > PLAZO:
        raise SystemExit(f"Han pasado {espera} días desde el fin de {mes} y siguen faltando datos.")


if __name__ == "__main__":
    main()
