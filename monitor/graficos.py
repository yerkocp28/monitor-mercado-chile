"""Gráficos de Highcharts armados en Python.

Cada gráfico es un diccionario de opciones de Highcharts que viaja como JSON a
``www/monitor.js``. Los colores se escriben por rol, como ``"@s1"`` (primer color
de la paleta categórica), ``"@sube"`` o ``"@grilla"``, y opcionalmente con
opacidad, como ``"@s1/0.1"``. El navegador los cambia por el color del tema
activo, así los gráficos siguen el modo claro u oscuro sin volver al servidor.
Los formateadores se piden por nombre, como ``"fn:pb1"``, porque el JSON no
lleva funciones.
"""

from __future__ import annotations

import json
import math
import uuid
from datetime import date, datetime

import numpy as np
import pandas as pd
from htmltools import HTML

PALETA = [f"@s{k}" for k in range(1, 9)]

BOTONES_RANGO = [
    {"type": "month", "count": 1, "text": "1M"},
    {"type": "month", "count": 3, "text": "3M"},
    {"type": "month", "count": 6, "text": "6M"},
    {"type": "ytd", "text": "Año"},
    {"type": "year", "count": 1, "text": "1A"},
    {"type": "year", "count": 5, "text": "5A"},
    {"type": "all", "text": "Todo"},
]
RANGO = {boton["text"]: k for k, boton in enumerate(BOTONES_RANGO)}

FILA_TOOLTIP = ('<div class="mm-tt-fila"><span class="mm-tt-clave" style="background:{series.color}"></span>'
                '<b>%s</b><span class="mm-tt-nombre">%s</span></div>')


def fila_tooltip(valor: str = "{point.y}", nombre: str = "{series.name}") -> str:
    """Fila de tooltip: clave de color, valor en negrita y nombre de la serie."""
    return FILA_TOOLTIP % (valor, nombre)


def ms(fechas) -> list[int]:
    """Fechas como milisegundos desde 1970, el formato de tiempo de Highcharts."""
    indice = pd.DatetimeIndex(fechas)
    return ((indice - pd.Timestamp("1970-01-01")) // pd.Timedelta(milliseconds=1)).tolist()


def puntos(serie: pd.Series, decimales: int = 4) -> list[list]:
    """Serie de tiempo como pares [milisegundos, valor], sin datos faltantes."""
    serie = serie.dropna()
    return [[t, round(float(v), decimales)] for t, v in zip(ms(serie.index), serie.to_numpy())]


def _limpiar(x):
    """Lleva tipos de numpy y pandas a JSON; NaN e infinitos quedan como null."""
    if isinstance(x, dict):
        return {k: _limpiar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpiar(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(x) else None
    if isinstance(x, (pd.Timestamp, datetime, date)):
        return ms([x])[0]
    return x


def grafico(opciones: dict, alto: int = 320, tipo: str = "chart") -> HTML:
    """Contenedor del gráfico y la llamada que lo dibuja. ``tipo`` es "chart" o "stock"."""
    id_ = "g" + uuid.uuid4().hex[:12]
    texto = json.dumps(_limpiar(opciones), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return HTML(f'<div id="{id_}" class="mm-grafico" style="height:{alto}px" role="figure"></div>'
                f'<script>MM.grafico("{id_}",{texto},"{tipo}");</script>')


# --- Plantillas -----------------------------------------------------------------------


def historia(series: list[dict], sufijo: str = "%", decimales: int = 2, rango: str = "1A", navegador: bool = True,
             comparar: bool = False, eje: dict | None = None) -> dict:
    """Serie de tiempo con selector de rango y navegador, al estilo de Highcharts Stock.

    Con ``comparar=True`` cada serie se muestra como cambio porcentual desde el
    inicio del rango visible: así se comparan precios de distinta escala en un
    solo eje.
    """
    for k, serie in enumerate(series):
        serie.setdefault("color", PALETA[k])
    if comparar:
        eje_y = {"labels": {"format": "{value:.0f}%"}, "plotLines": [{"value": 0, "color": "@eje", "width": 1}]}
        formato = fila_tooltip("{point.y:,.%df}" % decimales, "{series.name} · {point.change:.2f}%")
        tooltip = {"pointFormat": formato}
    else:
        eje_y = {"labels": {"format": "{value:,.%df}%s" % (1 if sufijo == "%" else 0, sufijo)}}
        tooltip = {"valueDecimals": decimales, "valueSuffix": sufijo}
    return {
        "chart": {"zooming": {"type": "x"}},
        "rangeSelector": {"selected": RANGO[rango], "buttons": BOTONES_RANGO},
        "navigator": {"enabled": navegador},
        "legend": {"enabled": len(series) > 1},
        "xAxis": {"ordinal": False},
        "yAxis": {"opposite": True, **eje_y, **(eje or {})},
        "tooltip": tooltip,
        "plotOptions": {"series": {"showInNavigator": True, **({"compare": "percent"} if comparar else {})}},
        "series": series,
    }


def sparkline(serie: pd.Series, nombre: str, sufijo: str = "", decimales: int = 2) -> dict:
    """Mini gráfico de tendencia: línea en el tono de fondo y el último dato en el color de acento."""
    datos = puntos(serie, decimales + 2)
    if datos:
        ultimo = datos.pop()
        datos.append({"x": ultimo[0], "y": ultimo[1], "marker": {"enabled": True, "radius": 3.5, "fillColor": "@s1",
                                                              "lineColor": "@superficie", "lineWidth": 1.5}})
    return {
        "chart": {"type": "area", "margin": [4, 6, 4, 6], "spacing": [0, 0, 0, 0]},
        "xAxis": {"visible": False, "type": "datetime", "crosshair": False},
        "yAxis": {"visible": False, "startOnTick": False, "endOnTick": False},
        "legend": {"enabled": False},
        "exporting": {"enabled": False},
        "accessibility": {"description": f"Tendencia de {nombre} en los últimos tres meses."},
        "tooltip": {"shared": False, "outside": True, "valueDecimals": decimales, "valueSuffix": sufijo,
                    "pointFormat": "<b>{point.y}</b>"},
        "plotOptions": {"series": {"lineWidth": 1.5, "color": "@tinta-3", "fillColor": "@tinta-3/0.08",
                                   "threshold": None, "states": {"hover": {"lineWidth": 1.5}},
                                   "marker": {"enabled": False, "states": {"hover": {"radius": 3}}}}},
        "series": [{"name": nombre, "data": datos}],
    }


def barras_cambio(categorias: list[str], valores: list[float], horizontal: bool = True, formato: str = "fn:pb1",
                  unidad: str = "pb", decimales: int = 1, nombre: str = "Cambio") -> dict:
    """Barras de cambios con signo: azul si sube, rojo si baja, valor en la punta."""
    sufijo = f" {unidad}" if unidad == "pb" else unidad
    return {
        "chart": {"type": "bar" if horizontal else "column"},
        "xAxis": {"categories": categorias, "lineWidth": 0 if horizontal else 1, "tickLength": 0,
                  "labels": {"style": {"fontSize": "12px", "color": "@tinta-2"}}, "crosshair": False},
        "yAxis": {"title": {"text": None}, "labels": {"format": "{value}" + sufijo},
                  "plotLines": [{"value": 0, "color": "@eje", "width": 1, "zIndex": 3}]},
        "legend": {"enabled": False},
        "tooltip": {"shared": False, "valueDecimals": decimales, "valueSuffix": sufijo},
        "plotOptions": {"series": {"color": "@sube", "negativeColor": "@baja",
                                   "dataLabels": {"enabled": True, "formatter": formato, "crop": False,
                                                  "overflow": "allow"}}},
        "series": [{"name": nombre, "data": [None if v is None or not np.isfinite(v) else round(float(v), 4)
                                             for v in valores]}],
    }
