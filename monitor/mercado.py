"""Curvas de descuento de cada día, construidas con ``cuantbanca`` y guardadas en memoria.

El panel trae las tasas de mercado; aquí se convierten en curvas cero con el
bootstrapping exacto del proyecto de curvas de finanzas-cuantitativas-banca,
validado contra QuantLib.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from cuantbanca import curvas, inflacion

CURVAS = {
    "Swap cámara en pesos": {"prefijo": "spc", "moneda": "CLP"},
    "Swap cámara en UF": {"prefijo": "spcuf", "moneda": "UF"},
    "Tesoro de EE.UU.": {"prefijo": "ust", "moneda": "USD"},
}
METODOS = curvas.NOMBRES_METODOS  # clave interna -> nombre legible


def plazo_en_anios(etiqueta: str) -> float:
    cantidad, unidad = curvas.leer_plazo(etiqueta)
    return cantidad / 365 if unidad == "d" else cantidad / 12


class Mercado:
    """Acceso a las cotizaciones del panel y a las curvas de cada día."""

    def __init__(self, panel: pd.DataFrame):
        self.panel = panel
        self._curvas = lru_cache(maxsize=256)(self._construir)

    def columnas(self, nombre_curva: str) -> list[str]:
        prefijo = CURVAS[nombre_curva]["prefijo"] + "_"
        return [c for c in self.panel.columns if c.startswith(prefijo)]

    def fecha_completa(self, nombre_curva: str, fecha) -> pd.Timestamp:
        """Último día, hasta la fecha, con todas las cotizaciones de la curva."""
        completas = self.panel[self.columnas(nombre_curva)].loc[: pd.Timestamp(fecha)].dropna()
        if completas.empty:
            raise ValueError(f"No hay cotizaciones completas de {nombre_curva} hasta {pd.Timestamp(fecha):%d-%m-%Y}.")
        return completas.index[-1]

    def cotizaciones(self, nombre_curva: str, fecha) -> tuple[pd.Timestamp, pd.Series]:
        """Fecha efectiva y cotizaciones en porcentaje, indexadas por plazo ('90d', '2a', ...)."""
        efectiva = self.fecha_completa(nombre_curva, fecha)
        fila = self.panel.loc[efectiva, self.columnas(nombre_curva)]
        return efectiva, fila.rename(lambda c: c.split("_", 1)[1])

    def _construir(self, nombre_curva: str, fecha: pd.Timestamp, metodo: str) -> curvas.Curva:
        _, cot = self.cotizaciones(nombre_curva, fecha)
        if CURVAS[nombre_curva]["moneda"] == "USD":
            instrumentos = [curvas.bono_par_tesoro(plazo_en_anios(p), t / 100) for p, t in cot.items()]
            return curvas.bootstrap(instrumentos, metodo, fecha=fecha.date())
        return curvas.curva_swap_camara(fecha.date(), (cot / 100).to_dict(), metodo)

    def curva(self, nombre_curva: str, fecha, metodo: str = "loglineal_factores") -> curvas.Curva:
        return self._curvas(nombre_curva, self.fecha_completa(nombre_curva, fecha), metodo)

    def valor(self, columna: str, fecha) -> tuple[pd.Timestamp, float]:
        """Último valor disponible de una serie hasta la fecha."""
        datos = self.panel[columna].loc[: pd.Timestamp(fecha)].dropna()
        return datos.index[-1], float(datos.iloc[-1])

    def tabla_curva(self, nombre_curva: str, fecha, metodo: str) -> pd.DataFrame:
        """Cotización, tasa cero y factor de descuento en cada nodo."""
        efectiva, cot = self.cotizaciones(nombre_curva, fecha)
        curva = self.curva(nombre_curva, efectiva, metodo)
        return pd.DataFrame({
            "plazo": cot.index, "cotización, %": cot.to_numpy(), "años": curva.tiempos,
            "tasa cero anual, %": 100 * np.expm1(curva.ceros_nodos), "factor de descuento": curva.factores,
        })

    def compensacion(self, fecha, metodo: str = "loglineal_factores", plazos=range(1, 11)) -> pd.DataFrame:
        """Compensación inflacionaria spot y forward de cada año, desde las curvas en pesos y en UF."""
        pesos = self.curva("Swap cámara en pesos", fecha, metodo)
        uf = self.curva("Swap cámara en UF", fecha, metodo)
        return pd.DataFrame({
            "plazo": list(plazos),
            "spot, %": [100 * inflacion.compensacion(pesos, uf, t) for t in plazos],
            "forward del año, %": [100 * inflacion.compensacion(pesos, uf, t - 1, t) for t in plazos],
        })
