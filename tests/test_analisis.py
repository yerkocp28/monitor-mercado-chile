import json
import re

import numpy as np
import pandas as pd
import pytest
from cuantbanca import curvas

from monitor import analisis, graficos, resumen, textos, vistas
from monitor.formato import con_signo, fecha_larga, num
from monitor.mercado import Mercado
from monitor.series import POR_COLUMNA
from tests.test_monitor import FECHA, panel_sintetico


def test_formato_chileno_con_signo_tipografico():
    assert num(1234567.891, 2) == "1.234.567,89"
    assert num(-0.0001, 2) == "0,00"  # sin «menos cero»
    assert num(-1.5, 1) == "−1,5"
    assert con_signo(2, 1, " pb") == "+2,0 pb"
    assert con_signo(-0.04, 1, " pb") == "0,0 pb"
    assert con_signo(np.nan, 1) == "–"
    assert fecha_larga(pd.Timestamp("2026-12-11")) == "viernes 11 de diciembre de 2026"


def test_trayectoria_implicita_con_curva_plana():
    tasa = 0.05
    tiempos = np.array([0.25, 1.0, 5.0])
    curva = curvas.Curva(tiempos, np.exp(-tasa * tiempos), fecha=FECHA)
    trayectoria = analisis.trayectoria_implicita(curva, FECHA, meses=12)
    dias = np.array([(h - d).days for d, h in zip(trayectoria["desde"], trayectoria["hasta"])])
    esperado = 100 * np.expm1(tasa * dias / 365) * 360 / dias
    assert trayectoria["tasa, %"].to_numpy() == pytest.approx(esperado, rel=1e-12)
    assert analisis.tasa_en(trayectoria, 12) == pytest.approx(esperado[11])


def test_trayectoria_reprecia_el_swap_a_90_dias():
    curva = Mercado(panel_sintetico()).curva("Swap cámara en pesos", FECHA)
    trayectoria = analisis.trayectoria_implicita(curva, FECHA, meses=3)
    # Componer las forwards mensuales devuelve el factor de descuento a tres meses.
    dias = np.array([(h - d).days for d, h in zip(trayectoria["desde"], trayectoria["hasta"])])
    compuesto = np.prod(1 + trayectoria["tasa, %"].to_numpy() / 100 * dias / 360)
    assert 1 / compuesto == pytest.approx(curva.factor(dias.sum() / 365), rel=1e-12)


def test_ultimo_cambio_de_la_tpm():
    fechas = pd.to_datetime(["2026-01-05", "2026-03-02", "2026-03-03", "2026-06-01"])
    tpm = pd.Series([5.0, 4.75, 4.75, 4.75], index=fechas)
    fecha, pb = analisis.ultimo_cambio(tpm, "2026-12-01")
    assert fecha == pd.Timestamp("2026-03-02") and pb == pytest.approx(-25.0)
    assert analisis.ultimo_cambio(tpm.iloc[:1], "2026-12-01") is None


def test_uf_proyectada_crece_con_la_compensacion():
    mercado = Mercado(panel_sintetico())
    pesos, real = mercado.curva("Swap cámara en pesos", FECHA), mercado.curva("Swap cámara en UF", FECHA)
    proyeccion = analisis.uf_proyectada(pesos, real, FECHA, 41_000.0, meses=24)
    assert proyeccion["uf"].iloc[0] == pytest.approx(41_000.0)
    assert proyeccion["uf"].is_monotonic_increasing
    t = (proyeccion["fecha"].iloc[12] - pd.Timestamp(FECHA)).days / 365
    assert proyeccion["uf"].iloc[12] == pytest.approx(41_000.0 * real.factor(t) / pesos.factor(t))


def test_compensacion_aproximada_y_pendiente():
    panel = pd.DataFrame({"spc_2a": [5.0], "spcuf_2a": [2.0], "spc_10a": [6.0]}, index=pd.to_datetime(["2026-12-04"]))
    comp = analisis.compensacion_aproximada(panel)
    assert comp.loc["2026-12-04", "2a"] == pytest.approx(100 * (1.05 / 1.02 - 1))
    assert list(comp.columns) == ["2a"]
    assert analisis.pendiente(panel, "Swap cámara en pesos").iloc[0] == pytest.approx(100.0)


def test_fechas_de_comparacion():
    fecha = pd.Timestamp("2026-12-11")
    assert analisis.fecha_comparacion(fecha, "1 mes") == pd.Timestamp("2026-11-11")
    assert analisis.fecha_comparacion(fecha, "Inicio del año") == pd.Timestamp("2025-12-31")
    assert analisis.fecha_comparacion(fecha, "Sin comparación") is None


def test_grafico_limpia_nan_y_no_cierra_el_script():
    serie = pd.Series([1.0, np.nan, 3.0], index=pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-05"]))
    assert graficos.puntos(serie) == [[1767225600000, 1.0], [1767571200000, 3.0]]
    html = str(graficos.grafico({"series": [{"name": "</script>", "data": [np.nan, np.float64(2.5)]}]}))
    assert html.count("</script>") == 1
    opciones = json.loads(re.search(r'MM\.grafico\("g\w+",(.*),"chart"\);', html).group(1).replace("<\\/", "</"))
    assert opciones["series"][0]["data"] == [None, 2.5]


def test_delta_sigue_al_numero_mostrado():
    assert "baja" in vistas.delta(-2.0, "tasa") and "−2,0 pb" in vistas.delta(-2.0, "tasa")
    assert "igual" in vistas.delta(-0.04, "tasa")  # se muestra 0,0 pb: sin flecha de baja
    assert "sube" in vistas.delta(0.5, "precio")


def test_lectura_del_dia_y_glosario():
    fechas = pd.to_datetime(["2026-12-03", "2026-12-04"])
    panel = pd.DataFrame({"tpm": [4.75, 4.5], "spc_2a": [5.0, 5.1], "spc_10a": [5.5, 5.4], "dolar": [950.0, 960.0]},
                         index=fechas)
    series = [POR_COLUMNA[c] for c in panel.columns]
    tabla = resumen.movimientos(panel, "2026-12-04", series)
    frases = dict(textos.lectura_resumen(tabla, "1 día", (fechas[1], -25.0)))
    assert "4,50%" in frases["Política monetaria"] and "recorte de 25 pb" in frases["Política monetaria"]
    assert "se aplanó" in frases["Tasas en pesos"]
    assert "subió 1,05%" in frases["Monedas y cobre"]
    for termino in textos.GLOSARIO.values():
        assert termino.categoria in textos.CATEGORIAS and termino.corto and termino.largo


def test_las_ayudas_de_la_aplicacion_existen_en_el_glosario():
    import app

    fuente = open(app.__file__, encoding="utf-8").read()
    claves = set(re.findall(r'clave="(\w+)"', fuente)) | {v[2] for v in app.INDICADORES.values()}
    # Último argumento de las tarjetas kpi(...): la clave del glosario; "tasa" y "precio" son unidades de delta() y "todos" es un filtro.
    claves |= set(re.findall(r',\s*"([a-z_0-9]+)"\)', fuente)) - {"tasa", "precio", "todos"}
    assert len(claves) > 15
    assert claves <= set(textos.GLOSARIO), claves - set(textos.GLOSARIO)
