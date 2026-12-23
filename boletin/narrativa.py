"""Texto automático del boletín. Describe los datos, sin atribuir causas.

Cada narrativa es un Markdown con apartados de viñetas ("### Promedio nacional", ...);
`index.html` los busca por ese título.
"""

import re

import pandas as pd

from .calculo import ARCHIPIELAGO, REGIONES, VARIABLES, posicion

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
NOMBRES = {"Pacifica": "Pacífica", "Orinoquia": "Orinoquía", "Amazonia": "Amazonía"}
NOMBRE_ARCHIPIELAGO = "San Andrés, Providencia y Santa Catalina"


def con_signo(valor, decimales):
    """'+0.73', '−1.20' o '0.00'; un valor que redondea a cero no lleva signo."""
    redondeado = round(valor, decimales)
    texto = f"{redondeado:+.{decimales}f}" if redondeado else f"{0:.{decimales}f}"
    return texto.replace("-", "−")


def _unir(partes):
    return partes[0] if len(partes) == 1 else f"{', '.join(partes[:-1])} y {partes[-1]}"


def frase_regiones(anomalias, decimales, unidad, positivas, negativas):
    """Describe las regiones según sean todas positivas, todas negativas o una mezcla.

    `anomalias`: {región: anomalía}. `positivas` y `negativas`: p. ej. 'excesos' y 'déficits'.
    """
    def lista(regiones):
        return _unir([
            f"**{NOMBRES.get(r, r)}** ({con_signo(anomalias[r], decimales)}{unidad})"
            for r in regiones
        ])

    # De mayor a menor magnitud dentro de cada signo.
    orden = sorted(anomalias, key=lambda r: -abs(anomalias[r]))
    altas = [r for r in orden if round(anomalias[r], decimales) > 0]
    bajas = [r for r in orden if round(anomalias[r], decimales) < 0]
    normales = [r for r in orden if r not in altas and r not in bajas]

    for grupo, nombre in ((altas, positivas), (bajas, negativas)):
        if len(grupo) == len(anomalias):
            return (f"Todas las regiones tuvieron {nombre}: las anomalías más marcadas fueron las de "
                    f"{lista(grupo[:2])}, y la más débil, la de {lista(grupo[-1:])}.")

    partes = [f"{nombre} en {lista(grupo)}"
              for grupo, nombre in ((altas, positivas), (bajas, negativas)) if grupo]
    texto = f"Hubo {_unir(partes)}" if partes else ""
    if normales:
        cerca = f"cerca de lo normal: {lista(normales)}"
        texto = f"{texto}; {cerca}" if texto else f"Todas las regiones estuvieron {cerca}"
    return texto + "."


def _frente_al_promedio(anomalia, decimales, unidad, periodo):
    redondeado = round(anomalia, decimales)
    if not redondeado:
        return f"igual al promedio 1991–2020 para {periodo}"
    lado = "por encima" if redondeado > 0 else "por debajo"
    return f"**{abs(redondeado):.{decimales}f}{unidad} {lado}** del promedio 1991–2020 para {periodo}"


def _fue(frase):
    """'fue el 6.º más seco de 36', 'fue el más seco de 36' o 'fue el valor mediano de 43'."""
    return f"fue **{frase if frase.startswith('el ') else 'el ' + frase}**"


def _record(texto, adjetivo, mes, year):
    """Viñeta con el máximo de la serie, o ninguna si es el propio mes. `texto`: '262 mm (2012)'."""
    valor, anio = re.fullmatch(r"(.+) \((\d{4})\)", texto).groups()
    if int(anio) == year:
        return []
    return [f"El {mes} más {adjetivo} de la serie fue el de {anio}, con {valor}."]


def _documento(titulo, apartados):
    cuerpo = "\n\n".join(
        f"### {nombre}\n\n" + "\n".join(f"- {v}" for v in vinetas) for nombre, vinetas in apartados.items()
    )
    return f"## {titulo}\n\n{cuerpo}\n"


def _de(tabla, variable):
    return tabla[tabla["Variable"] == VARIABLES[variable]["etiqueta"]].set_index("Región")


def _periodo_3m(year, month):
    fin = pd.Period(year=year, month=month, freq="M")
    ini = fin - 2
    anio = "" if ini.year == fin.year else f" de {ini.year}"
    return f"{MESES[ini.month - 1]}{anio}–{MESES[fin.month - 1]} de {fin.year}"


def _isla(rk, sujeto, mes, year, primer_year, valor, anomalia):
    """Viñeta del archipiélago, o ninguna si la variable no tiene datos allí."""
    if ARCHIPIELAGO not in rk.index:
        return []
    f = rk.loc[ARCHIPIELAGO]
    return [f"En {NOMBRE_ARCHIPIELAGO}, {mes} de {year} {_fue(f['Frase'])}{sujeto} ({primer_year}–{year}), con "
            f"**{valor.format(f['Valor'])}**, {_frente_al_promedio(f[anomalia[0]], *anomalia[1:], mes)}."]


def narrativa_precip(resumen, ranking, tres_meses, year, month, primer_year):
    mes = MESES[month - 1]
    rk = _de(ranking, "precip")
    nac, area = rk.loc["Colombia"], resumen.set_index("Región").loc["Colombia"]
    tri = tres_meses.set_index("Región")
    return _documento(f"Precipitación — {mes} de {year}", {
        "Promedio nacional": [
            f"{mes.capitalize()} de {year} {_fue(nac['Frase'])} ({primer_year}–{year}), con una precipitación "
            f"media nacional de **{nac['Valor']:.0f} mm** según CHIRPS, "
            f"{_frente_al_promedio(nac['Anomalía_%'], 1, '%', mes)}.",
            *_record(nac["Récord"], "lluvioso", mes, year),
        ],
        "Últimos 3 meses": [
            f"En {_periodo_3m(year, month)} cayeron en promedio **{tri.loc['Colombia', 'Acum. 3M (mm)']:.0f} mm** "
            f"en el país, {_frente_al_promedio(tri.loc['Colombia', 'Anom. 3M (%)'], 1, '%', 'ese periodo')}.",
            frase_regiones(tri["Anom. 3M (%)"][REGIONES].to_dict(), 1, "%", "excesos", "déficits"),
        ],
        "Panorama regional": [
            frase_regiones(rk["Anomalía_%"][REGIONES].to_dict(), 1, "%", "excesos", "déficits"),
            f"El {area['% área >+30%']:.0f}% del territorio superó +30% de anomalía y el "
            f"{area['% área <−30%']:.0f}% estuvo por debajo de −30%.",
        ],
        "Archipiélago": [
            *_isla(rk, "", mes, year, primer_year, "{:.0f} mm", ("Anomalía_%", 1, "%")),
        ],
    })


def narrativa_temp(resumen, ranking, year, month, primer_year):
    mes = MESES[month - 1]
    rk = _de(ranking, "tmean")
    nac, area = rk.loc["Colombia"], _de(resumen, "tmean").loc["Colombia"]

    def extremo(variable):
        rank, n = map(int, _de(ranking, variable).loc["Colombia", "Rank"].split("/"))
        frase = posicion(rank, n, "alta", "baja", genero="a")
        return frase if frase.startswith("la ") else f"{'el' if 'mediano' in frase else 'la'} {frase}"

    return _documento(f"Temperatura — {mes} de {year}", {
        "Promedio nacional": [
            f"{mes.capitalize()} de {year} {_fue(nac['Frase'])} ({primer_year}–{year}), con una temperatura "
            f"media nacional de **{nac['Valor']:.1f}°C** según el reanálisis ERA5-Land, "
            f"{_frente_al_promedio(nac['Anomalía'], 2, '°C', mes)}.",
            *_record(nac["Récord"], "cálido", mes, year),
            f"La media de las máximas diarias (Tmax) fue {extremo('tmax_mean')}, y la de las mínimas (Tmin), "
            f"{extremo('tmin_mean')}.",
        ],
        "Panorama regional": [
            frase_regiones(rk["Anomalía"][REGIONES].to_dict(), 2, "°C", "anomalías cálidas", "anomalías frías"),
            f"El {area['% área anom>0']:.0f}% del territorio tuvo anomalías positivas; el "
            f"{area['% área >+1°C']:.0f}% superó +1°C y el {area['% área <−1°C']:.0f}% estuvo por debajo de −1°C.",
        ],
        "Archipiélago": _isla(rk, "", mes, year, primer_year, "{:.1f}°C según ERA5", ("Anomalía", 2, "°C")),
    })


def narrativa_humedad(ranking, year, month, primer_year):
    mes = MESES[month - 1]
    apartados = {}
    for variable, sujeto in (("rh", "humedad relativa del aire"), ("sm", "humedad de los primeros 7 cm del suelo")):
        rk = _de(ranking, variable)
        nac = rk.loc["Colombia"]
        apartados[VARIABLES[variable]["etiqueta"]] = [
            f"Por la {sujeto}, {mes} de {year} {_fue(nac['Frase'])} ({primer_year}–{year}), con una media "
            f"nacional de **{nac['Valor']:.1f}%** según ERA5-Land, "
            f"{_frente_al_promedio(nac['Anomalía'], 1, ' puntos porcentuales', mes)}.",
            frase_regiones(rk["Anomalía"][REGIONES].to_dict(), 1, " pp", "anomalías húmedas", "anomalías secas"),
            *_isla(rk, "", mes, year, primer_year, "{:.1f}% según ERA5", ("Anomalía", 1, " puntos porcentuales")),
        ]
    return _documento(f"Humedad relativa y del suelo — {mes} de {year}", apartados)
