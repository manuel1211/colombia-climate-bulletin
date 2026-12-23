import json
import shutil

import pandas as pd
import pytest

from boletin import calculo, narrativa, regenerar

DATOS = regenerar.RAIZ / "data"


def trend(ym, v="p"):
    return regenerar.leer(DATOS / f"{v}_trend_{ym}.csv")


@pytest.mark.parametrize("rank, n, esperado", [
    (1, 36, "el más lluvioso de 36"),
    (9, 36, "9.º más lluvioso de 36"),
    (18, 36, "18.º más lluvioso de 36"),
    (19, 36, "18.º más seco de 36"),
    (31, 36, "6.º más seco de 36"),
    (36, 36, "el más seco de 36"),
    (22, 43, "valor mediano de 43"),
])
def test_posicion(rank, n, esperado):
    assert calculo.posicion(rank, n, "lluvioso", "seco") == esperado


def test_control_precip():
    marzo = calculo.ranking_precip(trend("202603"), 2026).set_index("Región")
    abril = calculo.ranking_precip(trend("202604"), 2026).set_index("Región")
    col, pac = marzo.loc["Colombia"], abril.loc["Pacifica"]
    assert (round(col["Valor"], 1), round(col["Anomalía_%"], 1)) == (176.2, -11.4)
    assert (col["Rank"], col["Frase"]) == ("31/36", "6.º más seco de 36")
    assert (round(pac["Valor"], 1), round(pac["Anomalía_%"], 1)) == (277.5, -23.5)
    assert (pac["Rank"], pac["Frase"]) == ("36/36", "el más seco de 36")


def test_control_temp():
    col = calculo.ranking_temp(trend("202604", "t"), 2026).iloc[0]
    assert (col["Variable"], col["Región"]) == ("T media", "Colombia")
    assert (round(col["Valor"], 1), round(col["Anomalía"], 2)) == (24.0, 0.44)
    assert (col["Rank"], col["Frase"]) == ("7/36", "7.º más cálido de 36")


def test_rolling_control():
    df = regenerar.leer(DATOS / "p_allmonths_2026.csv")
    df["r"] = calculo.rolling_12_precip(df)
    abril = df[(df.year == 2026) & (df.month == 4)].set_index("region")["r"]
    assert round(abril["Colombia"], 1) == 4.4
    assert round(abril["Caribe"], 1) == 5.1


def test_rolling_pondera_y_cruza_el_ano():
    # 11 meses normales de 100 mm y uno seco (10 mm) con el triple: 20/1110, no 200/12.
    filas = [("X", 2025 + (i + 5) // 12, (i + 5) % 12 + 1, 100.0, 0.0) for i in range(11)]
    filas.append(("X", 2026, 5, 10.0, 20.0))
    df = pd.DataFrame(filas, columns=["region", "year", "month", "clim", "anomaly"])
    r = calculo.rolling_12_precip(df.iloc[::-1])
    assert r[11] == pytest.approx(100 * 20 / 1110)
    assert r.drop(11).isna().all()


def frase(*valores):
    return narrativa.frase_regiones(dict(zip(calculo.REGIONES, valores)), 1, "%", "excesos", "déficits")


def test_regiones_todas_secas():
    t = frase(-14.4, -1.7, -24.7, -1.2, -12.7)
    assert "excesos" not in t
    assert "Todas las regiones tuvieron déficits" in t
    assert "**Pacífica** (−24.7%) y **Caribe** (−14.4%)" in t
    assert "la más débil, la de **Orinoquía** (−1.2%)" in t


def test_regiones_todas_humedas():
    t = frase(5, 40, 3, 12, 8)
    assert "déficits" not in t
    assert "**Andina** (+40.0%) y **Orinoquía** (+12.0%)" in t
    assert "la más débil, la de **Pacífica** (+3.0%)" in t


def test_regiones_mezcla():
    t = frase(-19.8, -11.1, -23.5, 17.9, -9.9)
    assert t.startswith("Hubo excesos en **Orinoquía** (+17.9%) y déficits en **Pacífica** (−23.5%), ")


def test_regiones_cerca_de_lo_normal():
    assert frase(5, -5, 0.01, 3, 2).endswith("; cerca de lo normal: **Pacífica** (0.0%).")
    assert frase(0, 0, 0, 0, 0).startswith("Todas las regiones estuvieron cerca de lo normal")


def test_con_signo():
    assert [narrativa.con_signo(v, 2) for v in (0.734, -1.2, 0.001, -0.001)] == ["+0.73", "−1.20", "0.00", "0.00"]


@pytest.fixture
def copia(tmp_path):
    shutil.copytree(DATOS, tmp_path / "data")
    (tmp_path / "img").mkdir()
    for png in (regenerar.RAIZ / "img").glob("*.png"):
        (tmp_path / "img" / png.name).touch()
    return tmp_path


def test_regenerar_es_idempotente_y_coherente(copia):
    regenerar.regenerar(copia)
    primera = {f.name: f.read_bytes() for f in (copia / "data").iterdir()}
    regenerar.regenerar(copia)
    assert primera == {f.name: f.read_bytes() for f in (copia / "data").iterdir()}
    for ym in ("202603", "202604"):
        res = regenerar.leer(copia / "data" / f"p_resumen_{ym}.csv").set_index("Región")["Anom. media (%)"]
        rank = regenerar.leer(copia / "data" / f"p_ranking_{ym}.csv").set_index("Región")["Anomalía_%"]
        assert res.to_dict() == rank.to_dict()


def test_mes_incompleto_no_se_publica(copia, capsys):
    (copia / "img" / "p_total_202604.png").unlink()
    regenerar.regenerar(copia)
    assert json.loads((copia / "data" / "index.json").read_text()) == {"meses": [{"year": 2026, "month": 3}]}
    assert "img/p_total_202604.png" in capsys.readouterr().err


def test_narrativa_nacional():
    rank = calculo.ranking_precip(trend("202603"), 2026)
    texto = narrativa.narrativa_precip(regenerar.leer(DATOS / "p_resumen_202603.csv"), rank, 2026, 3, 1991)
    assert "Marzo de 2026 fue **el 6.º más seco de 36** (1991–2026)" in texto
    assert "**11.4% por debajo** del promedio 1991–2020 para marzo" in texto
    assert "El marzo más lluvioso de la serie fue el de 2012, con 262 mm." in texto


def test_record_del_mes_en_curso():
    assert narrativa._record("30.1°C (2026)", "cálido", "mayo", 2026) == "Es el mayo más cálido de la serie."
