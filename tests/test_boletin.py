import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from boletin import calculo, campos, extraccion, narrativa, publicar, siguiente

DATOS = Path(__file__).parent / "datos"  # series v2 publicadas en mayo de 2026: valores de control


def trend(ym, v="p"):
    return pd.read_csv(DATOS / f"{v}_trend_{ym}.csv").assign(anomaly_pct=lambda d: 100 * d["anomaly"] / d["clim"])


def fila(tabla, etiqueta, region):
    return tabla[(tabla["Variable"] == etiqueta) & (tabla["Región"] == region)].iloc[0]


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


@pytest.mark.parametrize("ym, region, valor, pct, rank, frase", [
    ("202603", "Colombia", 176.2, -11.4, "31/36", "6.º más seco de 36"),
    ("202604", "Pacifica", 277.5, -23.5, "36/36", "el más seco de 36"),
])
def test_control_precip(ym, region, valor, pct, rank, frase):
    f = fila(calculo.ranking(trend(ym), 2026), "Precipitación", region)
    assert (round(f["Valor"], 1), round(f["Anomalía_%"], 1), f["Rank"], f["Frase"]) == (valor, pct, rank, frase)


def test_control_temp():
    f = fila(calculo.ranking(trend("202604", "t"), 2026), "T media", "Colombia")
    assert (round(f["Valor"], 1), round(f["Anomalía"], 2), f["Rank"]) == (24.0, 0.44, "7/36")
    assert f["Frase"] == "7.º más cálido de 36"


def test_rolling_control():
    df = pd.read_csv(DATOS / "p_allmonths_v2.csv")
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


@pytest.mark.parametrize("year, month, esperado", [
    (2027, 1, [(2026, 11), (2026, 12), (2027, 1)]),
    (2027, 2, [(2026, 12), (2027, 1), (2027, 2)]),
    (2027, 3, [(2027, 1), (2027, 2), (2027, 3)]),
])
def test_persistencia_cruza_el_ano(year, month, esperado):
    # Cada mes vale un número distinto, así la suma delata qué meses se usaron.
    filas = [("precip", y, m, r, y * 100.0 + m, 10.0) for y in (2026, 2027) for m in range(1, 13) for r in calculo.AMBITOS]
    df = pd.DataFrame(filas, columns=["variable", "year", "month", "region", "value", "clim"])
    f = calculo.persistencia_3m(df, year, month).iloc[0]
    assert f["Acum. 3M (mm)"] == sum(y * 100 + m for y, m in esperado)
    assert f["Clim. 3M (mm)"] == 30


@pytest.mark.parametrize("month, texto", [
    (1, "noviembre de 2026–enero de 2027"), (2, "diciembre de 2026–febrero de 2027"), (3, "enero–marzo de 2027"),
])
def test_nombre_del_trimestre(month, texto):
    assert narrativa._periodo_3m(2027, month) == texto


def test_anomalias_climatologia_1991_2020():
    filas = [("tmean", y, m, "Colombia", 20.0 + (y > 2020)) for y in range(1984, 2027) for m in range(1, 13)]
    df = calculo.con_anomalias(pd.DataFrame(filas, columns=["variable", "year", "month", "region", "value"]))
    assert (df["clim"] == 20).all()
    assert df["rolling_12"].iloc[:11].isna().all() and df["rolling_12"].iloc[-1] == 1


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


def test_record():
    assert narrativa._record("262 mm (2012)", "lluvioso", "marzo", 2026) == [
        "El marzo más lluvioso de la serie fue el de 2012, con 262 mm."]
    assert narrativa._record("30.1°C (2026)", "cálido", "mayo", 2026) == []


def test_pesos_fraccion_de_celda_y_latitud():
    campo = campos.Campo(np.zeros((1, 2, 2)), [(2026, 1)], (1, 0, -1, 1))  # lat de +1 a -1, lon de 0 a 2
    w = campo.pesos(box(0, -1, 1.5, 1))
    assert w[0, 1] / w[0, 0] == pytest.approx(0.5)
    assert w[0, 0] == pytest.approx(np.cos(np.radians(0.5)))


def test_media_y_area_ignoran_celdas_sin_dato():
    v, w = np.array([1.0, np.nan, 4.0]), np.array([1.0, 5.0, 2.0])
    assert campos.media(v, w) == pytest.approx(3)
    assert campos.area(v > 2, v, w) == 66.7
    assert np.isnan(campos.media(np.array([np.nan]), np.array([1.0])))


def test_regiones_naturales():
    g = campos.leer_regiones(publicar.RAIZ / "geo/regiones.geojson")
    assert list(g.index) == calculo.AMBITOS[1:]
    areas = g.set_crs(4326).to_crs("ESRI:102033").area / 1e6
    assert 1_120_000 < areas.sum() < 1_145_000
    # Límites naturales: la Pacífica es la franja costera, no cuatro departamentos (~131 000 km²).
    assert areas["Pacifica"] < 90_000
    assert 40 < areas[calculo.ARCHIPIELAGO] < 60


def test_archipielago_aparte_del_promedio_nacional():
    geo = {r: box(i, 0, i + 1, 1) for i, r in enumerate(calculo.AMBITOS[1:])}
    islas = calculo.REGIONES.index("Amazonia") + 1
    datos = np.ones((1, 1, 6))
    datos[0, 0, islas] = 100
    def serie(variable, extra=None):
        c = {variable: campos.Campo(datos, [(2026, 1)], (1, 0, -1, 1)), **(extra or {})}
        return campos.series(c, {variable: campos.pesos_por_unidad(c, variable, geo)}).set_index("region")["value"]

    con = serie("precip")
    assert con["Colombia"] == pytest.approx(1) and con[calculo.ARCHIPIELAGO] == pytest.approx(100)
    datos[0, 0, islas] = np.nan
    assert calculo.ARCHIPIELAGO not in serie("tmean").index
    # Con ERA5 para las islas, solo cambia el archipiélago.
    con_era5 = serie("tmean", {"tmean@islas": campos.Campo(np.full((1, 1, 6), 27.0), [(2026, 1)], (1, 0, -1, 1))})
    assert con_era5[calculo.ARCHIPIELAGO] == pytest.approx(27) and con_era5["Colombia"] == pytest.approx(1)


def test_medias_igual_a_media():
    datos = np.array([[[1.0, np.nan, 4.0]], [[np.nan, np.nan, np.nan]]])
    w = np.array([[1.0, 5.0, 2.0]])
    assert campos.medias(datos, w) == pytest.approx([campos.media(d, w) for d in datos], nan_ok=True)


def test_departamentos():
    g, nombres = campos.leer_departamentos(publicar.RAIZ / "geo/departamentos.geojson")
    assert len(g) == 33 and nombres["05"] == "Antioquia" and nombres["11"] == "Bogotá, D. C."
    assert g.is_valid.all()
    areas = g.set_crs(4326).to_crs("ESRI:102033").area / 1e6
    assert 1_130_000 < areas.sum() < 1_145_000
    assert areas["05"] == pytest.approx(63_000, rel=0.02)


def test_departamentos_coherentes_con_sus_series_y_con_la_region_insular():
    datos = publicar.RAIZ / "data"
    for ruta in datos.glob("d_resumen_*.csv"):
        year, month = int(ruta.stem[-6:-2]), int(ruta.stem[-2:])
        res = pd.read_csv(ruta, dtype={"Código": str})
        assert res.groupby("Variable").size().to_dict() == {
            m["etiqueta"]: 32 if v == "sm" else 33 for v, m in calculo.VARIABLES.items()}
        for codigo in ("05", "88"):
            s = pd.read_csv(datos / f"departamentos/{codigo}.csv")
            s = s[(s.year == year) & (s.month == month)].set_index("variable")["value"]
            for v, meta in calculo.VARIABLES.items():
                f = res[(res["Variable"] == meta["etiqueta"]) & (res["Código"] == codigo)]
                if len(f):
                    assert f["Valor"].iloc[0] == pytest.approx(s[v], abs=1e-3)
        isla = pd.read_csv(datos / f"p_ranking_{ruta.stem[-6:]}.csv").set_index("Región").loc["San Andres"]
        f = res[(res["Variable"] == "Precipitación") & (res["Código"] == "88")].iloc[0]
        assert (f["Valor"], f["Rank"]) == (isla["Valor"], isla["Rank"])


def test_mes_incompleto_no_se_publica(tmp_path, capsys):
    for a in publicar.archivos_mes(2026, 3) + publicar.archivos_mes(2026, 4):
        (tmp_path / a).parent.mkdir(exist_ok=True)
        (tmp_path / a).touch()
    (tmp_path / "img/panel_202604.png").unlink()
    assert publicar.escribir_indice(tmp_path) == [{"year": 2026, "month": 3}]
    assert "img/panel_202604.png" in capsys.readouterr().err


def test_datos_publicados_coherentes():
    """Una misma magnitud tiene un solo valor en resumen, ranking y serie."""
    datos = publicar.RAIZ / "data"
    for ruta in datos.glob("p_resumen_*.csv"):
        ym = ruta.stem[-6:]
        res = pd.read_csv(ruta).set_index("Región")
        rk = pd.read_csv(datos / f"p_ranking_{ym}.csv").set_index("Región")
        serie = pd.read_csv(datos / f"p_allmonths_{ym[:4]}.csv")
        mes = serie[(serie.year == int(ym[:4])) & (serie.month == int(ym[4:]))].set_index("region")
        assert list(res.index) == list(rk.index) == calculo.AMBITOS
        for r in calculo.AMBITOS:
            assert res.loc[r, "Anom. media (%)"] == rk.loc[r, "Anomalía_%"] == mes.loc[r, "anomaly_pct"]
            assert res.loc[r, "Precip. media (mm)"] == rk.loc[r, "Valor"] == mes.loc[r, "value"]


@pytest.mark.parametrize("ultimo, hoy, esperado", [
    ((2026, 11), dt.date(2026, 12, 31), None),  # diciembre no ha terminado
    ((2026, 11), dt.date(2027, 1, 1), "2026-12"),
    ((2026, 12), dt.date(2027, 2, 10), "2027-01"),
    ((2026, 9), dt.date(2027, 1, 5), "2026-10"),  # atrasado: uno a la vez, en orden
])
def test_siguiente_mes(ultimo, hoy, esperado):
    publicados = [{"year": 2026, "month": 1}, {"year": ultimo[0], "month": ultimo[1]}]
    mes = siguiente.siguiente_mes(publicados, hoy)
    assert (mes and str(mes)) == esperado


def test_mes_incompleto_dice_que_fuente_falta():
    completos = {"era5": [1, 2], "chirps": [1], "era5islas": []}
    assert extraccion.faltantes({"era5": [1, 2]}, 2027, 2) == []
    mensajes = extraccion.faltantes(completos, 2027, 2)
    assert len(mensajes) == 2
    assert "CHIRPS" in mensajes[0] and "2027-01" in mensajes[0] and "ninguno de 2027" in mensajes[1]


@pytest.mark.parametrize("hoy, falla", [(dt.date(2027, 1, 10), False), (dt.date(2027, 3, 1), True)])
def test_siguiente_avisa_solo_si_se_pasa_el_plazo(monkeypatch, tmp_path, hoy, falla):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/index.json").write_text('{"meses": [{"year": 2026, "month": 11}]}', encoding="utf-8")
    monkeypatch.setattr(publicar, "RAIZ", tmp_path)
    monkeypatch.setattr(extraccion, "conectar", lambda: None)
    monkeypatch.setattr(extraccion, "meses_completos", lambda ee, f, y: list(range(1, 12)))
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "salida"))
    if falla:
        with pytest.raises(SystemExit, match="siguen faltando datos"):
            siguiente.main(hoy)
    else:
        siguiente.main(hoy)
    assert "mes=2026-12" in (tmp_path / "salida").read_text() and "listo=false" in (tmp_path / "salida").read_text()


def test_clave_mal_pegada_no_se_muestra(monkeypatch):
    monkeypatch.setenv("EE_SERVICE_ACCOUNT_KEY", '{"private_key": "secreto-de-prueba"')
    with pytest.raises(SystemExit) as e:
        extraccion.conectar()
    assert "secreto-de-prueba" not in str(e.value) and e.value.__suppress_context__
