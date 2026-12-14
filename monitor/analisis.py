"""Análisis derivados de las curvas y del panel.

- TPM implícita: tasa forward a un mes de la curva swap cámara en pesos, en base
  act/360, comparable con la TPM porque la pata variable del swap acumula la
  tasa interbancaria. Incluye premio por plazo, así que no es una expectativa pura.
- UF proyectada: UF de hoy por el factor en UF dividido por el factor en pesos.
- Compensación inflacionaria histórica: aproximación de Fisher con tasas swap par,
  rápida para miles de días. Las cifras del día usan las curvas cero exactas.
- Pendiente de la curva y fechas de comparación.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from cuantbanca import inflacion

PENDIENTES = {
    "Swap cámara en pesos": ("spc_2a", "spc_10a"),
    "Swap cámara en UF": ("spcuf_2a", "spcuf_10a"),
    "Tesoro de EE.UU.": ("ust_2a", "ust_10a"),
}

COMPARACIONES = {
    "Día hábil anterior": pd.DateOffset(days=1),
    "1 semana": pd.DateOffset(weeks=1),
    "1 mes": pd.DateOffset(months=1),
    "Inicio del año": "inicio del año",
    "12 meses": pd.DateOffset(years=1),
    "Sin comparación": None,
}


def fecha_comparacion(fecha, opcion: str) -> pd.Timestamp | None:
    """Fecha objetivo de una comparación; el día efectivo lo fija después cada curva."""
    fecha = pd.Timestamp(fecha)
    desfase = COMPARACIONES[opcion]
    if desfase is None:
        return None
    if isinstance(desfase, str):
        return pd.Timestamp(fecha.year - 1, 12, 31)
    return fecha - desfase


def trayectoria_implicita(curva, fecha, meses: int = 36) -> pd.DataFrame:
    """Tasa forward de cada mes futuro, en base act/360 y en porcentaje."""
    fecha = pd.Timestamp(fecha)
    inicios = [fecha + pd.DateOffset(months=m) for m in range(meses)]
    fines = [fecha + pd.DateOffset(months=m + 1) for m in range(meses)]
    dias_inicio = np.array([(d - fecha).days for d in inicios], dtype=float)
    dias_fin = np.array([(d - fecha).days for d in fines], dtype=float)
    factor_inicio = np.asarray(curva.factor(dias_inicio / 365), dtype=float)
    factor_fin = np.asarray(curva.factor(dias_fin / 365), dtype=float)
    tasa = (factor_inicio / factor_fin - 1) * 360 / (dias_fin - dias_inicio)
    return pd.DataFrame({"desde": inicios, "hasta": fines, "tasa, %": 100 * tasa})


def tasa_en(trayectoria: pd.DataFrame, meses: int) -> float:
    """TPM implícita del mes que termina en ``meses`` desde hoy."""
    return float(trayectoria["tasa, %"].iloc[meses - 1])


def ultimo_cambio(serie: pd.Series, fecha) -> tuple[pd.Timestamp, float] | None:
    """Fecha y tamaño, en puntos base, del último cambio de una tasa administrada como la TPM."""
    datos = serie.loc[: pd.Timestamp(fecha)].dropna()
    cambios = datos.diff()
    cambios = cambios[cambios.abs() > 1e-9]
    if cambios.empty:
        return None
    return cambios.index[-1], float(100 * cambios.iloc[-1])


def uf_proyectada(curva_pesos, curva_uf, fecha, uf_hoy: float, meses: int = 24) -> pd.DataFrame:
    """UF que se puede pactar hoy para cada mes futuro, por paridad entre las curvas en pesos y en UF."""
    fecha = pd.Timestamp(fecha)
    fechas = [fecha + pd.DateOffset(months=m) for m in range(meses + 1)]
    plazos = np.array([(d - fecha).days for d in fechas], dtype=float) / 365
    multiplo = np.asarray(inflacion.uf_forward(curva_pesos, curva_uf, plazos), dtype=float)
    return pd.DataFrame({"fecha": fechas, "uf": uf_hoy * multiplo})


def compensacion_aproximada(panel: pd.DataFrame, plazos=("2a", "5a", "10a")) -> pd.DataFrame:
    """Compensación inflacionaria diaria con tasas swap par: (1 + pesos)/(1 + UF) − 1, en porcentaje."""
    resultado = {}
    for plazo in plazos:
        nominal, real = f"spc_{plazo}", f"spcuf_{plazo}"
        if nominal in panel and real in panel:
            resultado[plazo] = 100 * ((1 + panel[nominal] / 100) / (1 + panel[real] / 100) - 1)
    return pd.DataFrame(resultado).dropna(how="all")


def pendiente(panel: pd.DataFrame, nombre_curva: str) -> pd.Series:
    """Tasa a 10 años menos tasa a 2 años, en puntos base."""
    corta, larga = PENDIENTES[nombre_curva]
    return (100 * (panel[larga] - panel[corta])).dropna()
