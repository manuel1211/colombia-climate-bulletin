"""Texto automático del boletín. Describe los datos, sin atribuir causas."""

from .calculo import REGIONES, posicion

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
NOMBRES = {"Pacifica": "Pacífica", "Orinoquia": "Orinoquía", "Amazonia": "Amazonía"}


def con_signo(valor, decimales):
    """'+0.73', '-1.20' o '0.00'; un valor que redondea a cero no lleva signo."""
    redondeado = round(valor, decimales)
    return f"{redondeado:+.{decimales}f}" if redondeado else f"{0:.{decimales}f}"


def _unir(partes):
    return partes[0] if len(partes) == 1 else f"{', '.join(partes[:-1])} y {partes[-1]}"


def _estado(valor, decimales, alto, bajo):
    redondeado = round(valor, decimales)
    if not redondeado:
        return "cerca de lo normal"
    return f"más {alto if redondeado > 0 else bajo} de lo normal"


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


def _fue(frase):
    """'fue el 6.º más seco de 36', 'fue el más seco de 36' o 'fue el valor mediano de 43'."""
    return f"fue **{frase if frase.startswith('el ') else 'el ' + frase}**"


def _posicion_nacional(rank_texto, year, primer_year, mes):
    return f"A escala nacional, {mes} de {year} {_fue(rank_texto)} ({primer_year}–{year})."


def narrativa_precip(resumen, ranking, year, month, primer_year):
    mes = MESES[month - 1]
    nac = ranking.set_index("Región").loc["Colombia"]
    area = resumen.set_index("Región").loc["Colombia"]
    por_region = ranking.set_index("Región")
    anomalias = por_region["Anomalía_%"][REGIONES].to_dict()
    lineas = [
        f"## Precipitación — {mes} {year}",
        "",
        f"En {mes} de {year}, la precipitación media nacional estimada con CHIRPS fue de "
        f"**{nac['Valor']:.0f} mm**, con una anomalía de **{con_signo(nac['Anomalía_%'], 1)}%** respecto a "
        f"1991–2020 ({_estado(nac['Anomalía_%'], 1, 'lluvioso', 'seco')}). "
        f"El {area['% área >+30%']:.0f}% del territorio superó +30% de anomalía y el "
        f"{area['% área <−30%']:.0f}% estuvo por debajo de −30%.",
        "",
        frase_regiones(anomalias, 1, "%", "excesos", "déficits"),
        "",
        _posicion_nacional(nac["Frase"], year, primer_year, mes),
        "",
        "### Rankings por región",
        "",
    ]
    lineas += [
        f"- **{NOMBRES.get(r, r)}**: {f['Frase']} — {f['Valor']:.0f} mm ({con_signo(f['Anomalía_%'], 1)}%)"
        for r, f in por_region.iterrows()
    ]
    return "\n".join(lineas) + "\n"


def narrativa_temp(resumen, ranking, year, month, primer_year):
    mes = MESES[month - 1]
    por_region = ranking[ranking["Variable"] == "T media"].set_index("Región")
    nac = por_region.loc["Colombia"]
    area = resumen[resumen["Variable"] == "T media"].set_index("Región").loc["Colombia"]
    anomalias = por_region["Anomalía"][REGIONES].to_dict()

    def extremo(variable):
        fila = ranking[(ranking["Variable"] == variable) & (ranking["Región"] == "Colombia")].iloc[0]
        rank, n = map(int, fila["Rank"].split("/"))
        frase = posicion(rank, n, "alta", "baja", genero="a")
        return frase if frase.startswith("la ") else f"{'el' if 'mediano' in frase else 'la'} {frase}"

    lineas = [
        f"## Temperatura — {mes} {year}",
        "",
        f"En {mes} de {year}, la temperatura media nacional según el reanálisis ERA5-Land fue de "
        f"**{nac['Valor']:.1f}°C**, con una anomalía de **{con_signo(nac['Anomalía'], 2)}°C** respecto a "
        f"1991–2020 ({_estado(nac['Anomalía'], 2, 'cálido', 'frío')}). "
        f"El {area['% área anom>0']:.0f}% del territorio tuvo anomalías positivas; el "
        f"{area['% área >+1°C']:.0f}% superó +1°C y el {area['% área <−1°C']:.0f}% estuvo por debajo de −1°C.",
        "",
        frase_regiones(anomalias, 2, "°C", "anomalías cálidas", "anomalías frías"),
        "",
        f"{_posicion_nacional(nac['Frase'], year, primer_year, mes)} "
        f"La Tmax media fue {extremo('Tmax')}, y la Tmin media, {extremo('Tmin')}.",
        "",
        "### Rankings por región (T media)",
        "",
    ]
    lineas += [
        f"- **{NOMBRES.get(r, r)}**: {f['Frase']} — {f['Valor']:.1f}°C ({con_signo(f['Anomalía'], 2)}°C)"
        for r, f in por_region.iterrows()
    ]
    return "\n".join(lineas) + "\n"
