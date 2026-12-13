"""Calculadora de instrumentos: bonos, swaps cámara y forwards de dólar.

Los bonos usan la convención chilena: tasa anual compuesta en base 365. Los
swaps usan las convenciones del swap promedio cámara y las curvas exactas del
día. El forward de dólar se valoriza por paridad de tasas con la curva en pesos
y la del Tesoro de EE.UU.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from cuantbanca import cartera, curvas
from cuantbanca.calendario import ajustar, sumar_meses
from scipy.optimize import brentq

PUNTO_BASE = 1e-4


# --- Bonos ---------------------------------------------------------------------------


def flujos_bono(fecha_valor: date, vencimiento: date, cupon: float, nominal: float = 100.0) -> pd.DataFrame:
    """Flujos pendientes de un bono bullet con cupón semestral, generados hacia atrás desde el vencimiento."""
    if vencimiento <= fecha_valor:
        raise ValueError("El vencimiento debe ser posterior a la fecha de valorización.")
    fechas, k = [], 0
    while (fecha := sumar_meses(vencimiento, -6 * k)) > fecha_valor:
        fechas.append(fecha)
        k += 1
    fechas = sorted(fechas)
    montos = np.full(len(fechas), nominal * cupon / 2)
    montos[-1] += nominal
    tiempos = np.array([(f - fecha_valor).days / 365 for f in fechas])
    return pd.DataFrame({"fecha": fechas, "años": tiempos, "flujo": montos})


def valor_con_tir(flujos: pd.DataFrame, tir: float) -> float:
    return float(np.sum(flujos["flujo"] / (1 + tir) ** flujos["años"]))


def tir_desde_valor(flujos: pd.DataFrame, valor: float) -> float:
    return brentq(lambda y: valor_con_tir(flujos, y) - valor, -0.5, 2.0, xtol=1e-14)


def metricas_bono(flujos: pd.DataFrame, tir: float) -> dict[str, float]:
    """Valor, duraciones, convexidad y DV01 por 100 de nominal, con tasa anual compuesta."""
    t, f = flujos["años"].to_numpy(), flujos["flujo"].to_numpy()
    vp = f / (1 + tir) ** t
    valor = vp.sum()
    macaulay = float((t * vp).sum() / valor)
    modificada = macaulay / (1 + tir)
    convexidad = float((t * (t + 1) * vp).sum() / (valor * (1 + tir) ** 2))
    return {"valor": float(valor), "duración de Macaulay": macaulay, "duración modificada": modificada,
            "convexidad": convexidad, "DV01": float(valor * modificada * PUNTO_BASE)}


def spread_sobre_curva(flujos: pd.DataFrame, fecha_valor: date, curva, tir: float) -> float:
    """Spread continuo sobre la curva swap que reproduce el valor del bono (z-spread), en decimales."""
    pata = cartera.PataFija(tuple(flujos["fecha"]), tuple(flujos["flujo"]), "CLP")
    return cartera.calibrar_spread(pata, curva, fecha_valor, tir)


# --- Swaps cámara ----------------------------------------------------------------------


def sensibilidad_por_nodo(valorizar, curva) -> pd.Series:
    """Cambio de valor por un punto base en la tasa cero de cada nodo, por diferencias centrales."""
    resultado = []
    for k in range(len(curva.tiempos)):
        cambios = []
        for signo in (1, -1):
            factores = curva.factores.copy()
            factores[k] *= np.exp(-signo * PUNTO_BASE * curva.tiempos[k])
            cambios.append(valorizar(curvas.Curva(curva.tiempos, factores, curva.metodo, curva.fecha)))
        resultado.append((cambios[0] - cambios[1]) / 2)
    return pd.Series(resultado)


def swap_camara(fecha_valor: date, plazo: str, tasa: float | None, nocional: float, curva, paga_fija: bool = True,
                conversion: float = 1.0) -> dict:
    """Swap nuevo que parte hoy: tasa par, valor, DV01, sensibilidad por nodo y flujos.

    ``tasa`` en decimales; si es None se usa la tasa par. ``conversion`` lleva el
    valor a pesos: 1 para un swap en pesos, la UF del día para uno en UF.
    """
    unitario = curvas.swap_camara(fecha_valor, plazo, 1.0)
    par = curvas.tasa_par(curva, unitario)
    pactada = par if tasa is None else tasa
    signo = -1.0 if paga_fija else 1.0

    def valorizar(c):
        # Quien recibe la tasa fija tiene la pata fija con su nocional y entrega la pata cámara, que vale el nocional.
        instrumento = curvas.swap_camara(fecha_valor, plazo, pactada)
        return signo * nocional * (instrumento.valor(c) - 1) * conversion

    instrumento = curvas.swap_camara(fecha_valor, plazo, pactada)
    fechas = list(instrumento.fechas)
    devengo = np.diff([(f - fechas[0]).days / 360 for f in fechas])
    flujos = pd.DataFrame({
        "fecha de pago": fechas[1:], "días": np.diff([(f - fechas[0]).days for f in fechas]),
        "devengo act/360": devengo, "interés fijo": signo * nocional * pactada * devengo,
        "factor de descuento": curva.factor(instrumento.tiempos),
    })
    return {"tasa par": par, "tasa pactada": pactada, "valor": valorizar(curva),
            "DV01": (valorizar(curva.desplazar(1)) - valorizar(curva.desplazar(-1))) / 2,
            "por nodo": sensibilidad_por_nodo(valorizar, curva), "flujos": flujos}


# --- Forward de dólar ----------------------------------------------------------------


def forward_dolar(fecha_valor: date, meses: int, curva_pesos, curva_dolar, spot: float, nocional_usd: float,
                  precio_pactado: float | None = None, vende: bool = True) -> dict:
    """Precio forward por paridad de tasas, puntos forward y valor del contrato en pesos."""
    vencimiento = ajustar(sumar_meses(fecha_valor, meses))
    dias = (vencimiento - fecha_valor).days
    t = dias / 365
    # El precio pactado queda fijo; si no se da, es el precio justo de hoy. Así las sensibilidades no se anulan.
    pactado = spot * curva_dolar.factor(t) / curva_pesos.factor(t) if precio_pactado is None else precio_pactado
    signo = 1.0 if vende else -1.0

    def valorizar(c_pesos, c_dolar, s):
        justo = s * c_dolar.factor(t) / c_pesos.factor(t)
        return signo * nocional_usd * (pactado - justo) * c_pesos.factor(t), justo

    valor, justo = valorizar(curva_pesos, curva_dolar, spot)
    return {
        "vencimiento": vencimiento, "días": dias, "precio forward": justo, "puntos forward": justo - spot,
        "tasa en pesos, base 360, %": 100 * (1 / curva_pesos.factor(t) - 1) * 360 / dias,
        "tasa en dólares, base 360, %": 100 * (1 / curva_dolar.factor(t) - 1) * 360 / dias,
        "valor": valor,
        "delta por peso de dólar": (valorizar(curva_pesos, curva_dolar, spot + 1)[0] - valorizar(curva_pesos, curva_dolar, spot - 1)[0]) / 2,
        "DV01 pesos": (valorizar(curva_pesos.desplazar(1), curva_dolar, spot)[0]
                       - valorizar(curva_pesos.desplazar(-1), curva_dolar, spot)[0]) / 2,
        "DV01 dólares": (valorizar(curva_pesos, curva_dolar.desplazar(1), spot)[0]
                         - valorizar(curva_pesos, curva_dolar.desplazar(-1), spot)[0]) / 2,
    }
