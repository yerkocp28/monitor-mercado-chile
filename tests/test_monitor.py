from datetime import date

import numpy as np
import pandas as pd
import pytest
from cuantbanca import curvas

from monitor import calculadora as calc
from monitor import resumen
from monitor.actualizar import armar_panel
from monitor.mercado import Mercado
from monitor.series import POR_COLUMNA, SERIES

FECHA = date(2026, 12, 4)
SWAP_PESOS = {"90d": 4.64, "180d": 4.67, "360d": 4.81, "2a": 5.12, "3a": 5.25, "4a": 5.35, "5a": 5.44, "10a": 5.82}
SWAP_UF = {"1a": 1.58, "2a": 1.67, "3a": 1.87, "4a": 2.02, "5a": 2.18, "10a": 2.64, "20a": 2.38}
TESORO = {"1m": 4.2, "3m": 4.3, "6m": 4.5, "1a": 4.6, "2a": 4.7, "3a": 4.75, "5a": 4.8, "7a": 4.9, "10a": 5.0,
          "20a": 5.4, "30a": 5.35}


def panel_sintetico() -> pd.DataFrame:
    fila = {**{f"spc_{k}": v for k, v in SWAP_PESOS.items()}, **{f"spcuf_{k}": v for k, v in SWAP_UF.items()},
            **{f"ust_{k}": v for k, v in TESORO.items()}, "dolar": 950.0, "uf": 41_000.0, "tpm": 4.5}
    return pd.DataFrame([fila], index=pd.DatetimeIndex([pd.Timestamp(FECHA)], name="fecha"))


def test_catalogo_sin_columnas_repetidas_y_con_unidades_validas():
    columnas = [s.columna for s in SERIES]
    assert len(columnas) == len(set(columnas))
    assert {s.unidad for s in SERIES} == {"tasa", "precio"}
    assert POR_COLUMNA["spc_2a"].plazo == "2a"


def test_movimientos_en_puntos_base_y_porcentaje():
    fechas = pd.to_datetime(["2025-12-31", "2026-11-04", "2026-11-27", "2026-12-03", "2026-12-04"])
    panel = pd.DataFrame({"tpm": [5.0, 4.75, 4.75, 4.5, 4.5], "dolar": [900.0, 950.0, 960.0, 1000.0, 1010.0]}, index=fechas)
    tabla = resumen.movimientos(panel, "2026-12-04", [POR_COLUMNA["tpm"], POR_COLUMNA["dolar"]]).set_index("columna")
    assert tabla.loc["tpm", "1 día"] == pytest.approx(0.0)
    assert tabla.loc["tpm", "1 mes"] == pytest.approx(-25.0)
    assert tabla.loc["tpm", "En el año"] == pytest.approx(-50.0)
    assert tabla.loc["dolar", "1 día"] == pytest.approx(1.0)
    assert tabla.loc["dolar", "1 semana"] == pytest.approx(100 * (1010 / 960 - 1))
    assert np.isnan(tabla.loc["dolar", "12 meses"])


def test_movimientos_marcan_datos_desactualizados():
    fechas = pd.to_datetime(["2026-11-20", "2026-12-04"])
    panel = pd.DataFrame({"bcp_10a": [5.9, np.nan], "dolar": [950.0, 960.0]}, index=fechas)
    tabla = resumen.movimientos(panel, "2026-12-04", [POR_COLUMNA["bcp_10a"], POR_COLUMNA["dolar"]]).set_index("columna")
    assert tabla.loc["bcp_10a", "desactualizado"]
    assert not tabla.loc["dolar", "desactualizado"]


def test_armar_panel_usa_dias_chilenos_y_solo_arrastra_encuestas():
    crudo = pd.DataFrame({"dolar": [950.0, np.nan, 955.0], "spc_2a": [5.1, np.nan, 5.2], "ust_10a": [4.9, 5.0, np.nan],
                          "eof_tpm_12m": [4.75, np.nan, np.nan]},
                         index=pd.to_datetime(["2026-12-03", "2026-12-04", "2026-12-07"]))
    panel = armar_panel(crudo, date(2026, 12, 31))
    assert list(panel.index) == list(pd.to_datetime(["2026-12-03", "2026-12-07"]))
    assert np.isnan(panel.loc["2026-12-07", "ust_10a"])  # sin dato del Tesoro ese día: no se inventa
    assert panel.loc["2026-12-07", "eof_tpm_12m"] == 4.75  # la encuesta sigue vigente


def test_mercado_reprecia_las_cotizaciones():
    mercado = Mercado(panel_sintetico())
    for nombre, cotizaciones in [("Swap cámara en pesos", SWAP_PESOS), ("Swap cámara en UF", SWAP_UF)]:
        curva = mercado.curva(nombre, FECHA)
        for plazo, tasa in cotizaciones.items():
            par = curvas.tasa_par(curva, curvas.swap_camara(FECHA, plazo, 1.0))
            assert 100 * par == pytest.approx(tasa, abs=1e-9)
    compensacion = mercado.compensacion(FECHA)
    assert len(compensacion) == 10 and compensacion["spot, %"].between(0, 10).all()


def test_bono_a_la_par_en_fecha_de_cupon():
    flujos = calc.flujos_bono(date(2026, 6, 1), date(2031, 6, 1), 0.05)
    assert len(flujos) == 10
    # Con tasa anual compuesta y cupón semestral, la par no es exacta: se compara con la fórmula cerrada.
    tir = 0.05
    esperado = sum(2.5 / (1 + tir) ** t for t in flujos["años"]) + 100 / (1 + tir) ** flujos["años"].iloc[-1]
    assert calc.valor_con_tir(flujos, tir) == pytest.approx(esperado)
    assert calc.tir_desde_valor(flujos, calc.valor_con_tir(flujos, 0.061)) == pytest.approx(0.061, abs=1e-12)


def test_dv01_del_bono_coincide_con_la_revaluacion():
    flujos = calc.flujos_bono(FECHA, date(2036, 3, 1), 0.023)
    m = calc.metricas_bono(flujos, 0.027)
    revaluado = (calc.valor_con_tir(flujos, 0.027 - 1e-4) - calc.valor_con_tir(flujos, 0.027 + 1e-4)) / 2
    assert m["DV01"] == pytest.approx(revaluado, rel=1e-3)


def test_swap_a_la_par_vale_cero_y_sus_nodos_suman_el_dv01():
    curva = Mercado(panel_sintetico()).curva("Swap cámara en pesos", FECHA)
    s = calc.swap_camara(FECHA, "5a", None, 10_000, curva, paga_fija=True)
    assert s["valor"] == pytest.approx(0.0, abs=1e-8)
    assert s["DV01"] > 0  # quien paga fija gana si las tasas suben
    assert s["por nodo"].sum() == pytest.approx(s["DV01"], rel=1e-3)


def test_forward_al_precio_justo_vale_cero():
    mercado = Mercado(panel_sintetico())
    pesos, dolar = mercado.curva("Swap cámara en pesos", FECHA), mercado.curva("Tesoro de EE.UU.", FECHA)
    f = calc.forward_dolar(FECHA, 6, pesos, dolar, 950.0, 10)
    assert f["valor"] == pytest.approx(0.0, abs=1e-9)
    assert f["puntos forward"] > 0  # tasa en pesos mayor que en dólares
    pactado = calc.forward_dolar(FECHA, 6, pesos, dolar, 950.0, 10, precio_pactado=f["precio forward"] + 5, vende=True)
    assert pactado["valor"] == pytest.approx(10 * 5 * pesos.factor(f["días"] / 365))
    # Quien vende dólares a plazo pierde N·DF en dólares por cada peso que sube el dólar, también a precio de mercado.
    assert f["delta por peso de dólar"] == pytest.approx(-10 * dolar.factor(f["días"] / 365))
    assert f["DV01 pesos"] != 0 and f["DV01 dólares"] != 0


def test_la_aplicacion_carga():
    import app

    assert app.app is not None
    assert app.ULTIMA >= app.PRIMERA


def test_descargar_fred_omite_la_serie_que_falla_con_un_aviso(monkeypatch):
    from monitor import actualizar

    def cargar_falso(codigo, carpeta, actualizar=False):
        if codigo == "DGS10":
            raise RuntimeError("403")
        return pd.Series([4.3, 4.31], index=pd.DatetimeIndex(["2026-12-16", "2026-12-17"], name="fecha"), name=codigo)

    monkeypatch.setattr(actualizar, "cargar_fred", cargar_falso)
    series = [s for s in SERIES if s.fuente == "FRED" and s.codigo in ("DGS2", "DGS10")]
    with pytest.warns(UserWarning, match="DGS10"):
        tabla = actualizar.descargar_fred(series, date(2026, 12, 1))
    assert [s.codigo for s in series if s.columna in tabla] == ["DGS2"]

    monkeypatch.setattr(actualizar, "cargar_fred", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("403")))
    with pytest.warns(UserWarning):
        assert actualizar.descargar_fred(series, date(2026, 12, 1)).empty


def test_actualizar_conserva_el_tesoro_anterior_si_fred_falla(tmp_path, monkeypatch):
    from monitor import actualizar

    dias = pd.bdate_range("2026-11-02", "2026-12-04", name="fecha")
    ust = [s.columna for s in SERIES if s.fuente == "FRED"]
    anterior = pd.DataFrame({"dolar": 950.0, "spc_2a": 5.1, **{c: 4.5 for c in ust}}, index=dias)
    monkeypatch.setattr(actualizar, "CARPETA", tmp_path)
    monkeypatch.setattr(actualizar, "PANEL", tmp_path / "panel.csv")
    monkeypatch.setattr(actualizar, "METADATOS", tmp_path / "actualizacion.json")
    anterior.to_csv(tmp_path / "panel.csv")

    nuevos_dias = pd.bdate_range("2026-10-01", "2026-12-08", name="fecha")
    bcch_falso = pd.DataFrame({"dolar": 960.0, "spc_2a": 5.2}, index=nuevos_dias)
    monkeypatch.setattr(actualizar, "descargar_bcch", lambda *a, **k: bcch_falso)
    monkeypatch.setattr(actualizar, "descargar_fred", lambda *a, **k: pd.DataFrame(index=pd.DatetimeIndex([], name="fecha")))
    monkeypatch.setattr(actualizar.bcch, "ClienteBCCh", lambda *a, **k: object())
    panel = actualizar.actualizar(token="x")
    assert panel.index[-1] == pd.Timestamp("2026-12-08")
    assert panel.loc["2026-12-04", ust].eq(4.5).all()
    assert panel.loc["2026-12-08", ust].isna().all()
    assert panel.loc["2026-12-08", "dolar"] == 960.0
