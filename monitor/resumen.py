"""Movimientos del mercado: último dato y cambios a distintos horizontes.

Cada serie se mide desde su último dato disponible hasta la fecha consultada,
porque no todas se publican todos los días. Los cambios de tasas van en puntos
base y los de precios, en porcentaje.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from monitor.series import SERIES, Serie

HORIZONTES = ("1 día", "1 semana", "1 mes", "En el año", "12 meses")
DIAS_DESACTUALIZADO = 5


def fecha_referencia(serie: pd.Series, fecha: pd.Timestamp, horizonte: str) -> pd.Timestamp | None:
    """Fecha contra la que se compara el último dato de una serie."""
    validas = serie.dropna()
    if horizonte == "1 día":
        anteriores = validas.loc[: fecha - pd.Timedelta(days=1)]
        return anteriores.index[-1] if len(anteriores) else None
    objetivo = {
        "1 semana": fecha - pd.Timedelta(days=7),
        "1 mes": fecha - pd.DateOffset(months=1),
        "En el año": pd.Timestamp(fecha.year - 1, 12, 31),
        "12 meses": fecha - pd.DateOffset(years=1),
    }[horizonte]
    previas = validas.loc[:objetivo]
    return previas.index[-1] if len(previas) else None


def cambio(actual: float, referencia: float, unidad: str) -> float:
    if unidad == "tasa":
        return 100 * (actual - referencia)
    return 100 * (actual / referencia - 1)


def movimientos(panel: pd.DataFrame, fecha, series: list[Serie] | None = None) -> pd.DataFrame:
    """Tabla con el último dato hasta la fecha, su fecha y los cambios a cada horizonte."""
    fecha = pd.Timestamp(fecha)
    filas = []
    for serie in series or SERIES:
        datos = panel[serie.columna].loc[:fecha].dropna() if serie.columna in panel else pd.Series(dtype=float)
        if datos.empty:
            continue
        ultima = datos.index[-1]
        fila = {"columna": serie.columna, "serie": serie.nombre, "grupo": serie.grupo, "unidad": serie.unidad,
                "último": datos.iloc[-1], "fecha del dato": ultima,
                "desactualizado": (fecha - ultima).days > DIAS_DESACTUALIZADO}
        for horizonte in HORIZONTES:
            referencia = fecha_referencia(datos, ultima, horizonte)
            fila[horizonte] = np.nan if referencia is None else cambio(datos.iloc[-1], datos.loc[referencia], serie.unidad)
        filas.append(fila)
    return pd.DataFrame(filas)


def serie_historica(panel: pd.DataFrame, columnas: list[str], desde=None) -> pd.DataFrame:
    """Series seleccionadas desde una fecha, sin días vacíos."""
    tabla = panel[columnas].loc[desde:] if desde is not None else panel[columnas]
    return tabla.dropna(how="all")
