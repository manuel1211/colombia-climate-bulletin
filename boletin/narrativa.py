"""Texto automático del boletín. Describe los datos, sin atribuir causas.

Cada narrativa es un Markdown con tres apartados de viñetas ("### Promedio nacional",
"### Panorama regional" y "### Rankings por región"); `index.html` los busca por ese título.
"""

import re

from .calculo import REGIONES, posicion

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
NOMBRES = {"Pacifica": "Pacífica", "Orinoquia": "Orinoquía", "Amazonia": "Amazonía"}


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


def _frente_al_promedio(anomalia, decimales, unidad, mes):
    redondeado = round(anomalia, decimales)
    if not redondeado:
        return f"igual al promedio 1991–2020 para {mes}"
    lado = "por encima" if redondeado > 0 else "por debajo"
    return f"**{abs(redondeado):.{decimales}f}{unidad} {lado}** del promedio 1991–2020 para {mes}"


def _fue(frase):
    """'fue el 6.º más seco de 36', 'fue el más seco de 36' o 'fue el valor mediano de 43'."""
    return f"fue **{frase if frase.startswith('el ') else 'el ' + frase}**"


def _record(texto, adjetivo, mes, year):
    """`texto` es la columna Récord: '262 mm (2012)'."""
    valor, anio = re.fullmatch(r"(.+) \((\d{4})\)", texto).groups()
    if int(anio) == year:
        return f"Es el {mes} más {adjetivo} de la serie."
    return f"El {mes} más {adjetivo} de la serie fue el de {anio}, con {valor}."


def _documento(titulo, nacional, regional, rankings):
    apartados = (("Promedio nacional", nacional), ("Panorama regional", regional),
                 ("Rankings por región", rankings))
    cuerpo = "\n\n".join(
        f"### {nombre}\n\n" + "\n".join(f"- {v}" for v in vinetas) for nombre, vinetas in apartados
    )
    return f"## {titulo}\n\n{cuerpo}\n"


def narrativa_precip(resumen, ranking, year, month, primer_year):
    mes = MESES[month - 1]
    por_region = ranking.set_index("Región")
    nac = por_region.loc["Colombia"]
    area = resumen.set_index("Región").loc["Colombia"]
    return _documento(
        f"Precipitación — {mes} de {year}",
        [
            f"{mes.capitalize()} de {year} {_fue(nac['Frase'])} ({primer_year}–{year}), con una precipitación "
            f"media nacional de **{nac['Valor']:.0f} mm** según CHIRPS, "
            f"{_frente_al_promedio(nac['Anomalía_%'], 1, '%', mes)}.",
            _record(nac["Récord"], "lluvioso", mes, year),
        ],
        [
            frase_regiones(por_region["Anomalía_%"][REGIONES].to_dict(), 1, "%", "excesos", "déficits"),
            f"El {area['% área >+30%']:.0f}% del territorio superó +30% de anomalía y el "
            f"{area['% área <−30%']:.0f}% estuvo por debajo de −30%.",
        ],
        [f"**{NOMBRES.get(r, r)}**: {f['Frase']} — {f['Valor']:.0f} mm ({con_signo(f['Anomalía_%'], 1)}%)"
         for r, f in por_region.iterrows()],
    )


def narrativa_temp(resumen, ranking, year, month, primer_year):
    mes = MESES[month - 1]
    por_region = ranking[ranking["Variable"] == "T media"].set_index("Región")
    nac = por_region.loc["Colombia"]
    area = resumen[resumen["Variable"] == "T media"].set_index("Región").loc["Colombia"]

    def extremo(variable):
        fila = ranking[(ranking["Variable"] == variable) & (ranking["Región"] == "Colombia")].iloc[0]
        rank, n = map(int, fila["Rank"].split("/"))
        frase = posicion(rank, n, "alta", "baja", genero="a")
        return frase if frase.startswith("la ") else f"{'el' if 'mediano' in frase else 'la'} {frase}"

    return _documento(
        f"Temperatura — {mes} de {year}",
        [
            f"{mes.capitalize()} de {year} {_fue(nac['Frase'])} ({primer_year}–{year}), con una temperatura "
            f"media nacional de **{nac['Valor']:.1f}°C** según el reanálisis ERA5-Land, "
            f"{_frente_al_promedio(nac['Anomalía'], 2, '°C', mes)}.",
            _record(nac["Récord"], "cálido", mes, year),
            f"La media de las máximas diarias (Tmax) fue {extremo('Tmax')}, y la de las mínimas (Tmin), "
            f"{extremo('Tmin')}.",
        ],
        [
            frase_regiones(por_region["Anomalía"][REGIONES].to_dict(), 2, "°C",
                           "anomalías cálidas", "anomalías frías"),
            f"El {area['% área anom>0']:.0f}% del territorio tuvo anomalías positivas; el "
            f"{area['% área >+1°C']:.0f}% superó +1°C y el {area['% área <−1°C']:.0f}% estuvo por debajo de −1°C.",
        ],
        [f"**{NOMBRES.get(r, r)}**: {f['Frase']} — {f['Valor']:.1f}°C ({con_signo(f['Anomalía'], 2)}°C)"
         for r, f in por_region.iterrows()],
    )
