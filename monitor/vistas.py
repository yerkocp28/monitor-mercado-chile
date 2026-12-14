"""Piezas de HTML de la aplicación: cambios con flecha, cinta de indicadores y tablas.

Las tablas se arman a mano, sin el Styler de pandas, para controlar el formato
chileno, el color de cada celda y los mini gráficos de tendencia en SVG.
"""

from __future__ import annotations

from html import escape

import numpy as np
import pandas as pd

from monitor import resumen
from monitor.formato import cambio, fecha_corta, num, vacio, valor
from monitor.series import GRUPOS, POR_COLUMNA

# Escala del color de fondo por horizonte: a ese cambio, o más, el color llega a su máxima intensidad.
ESCALAS = {"1 día": (10, 1), "1 semana": (20, 2), "1 mes": (40, 4), "En el año": (100, 10), "12 meses": (100, 10)}

CINTA = {"tpm": "TPM", "dolar": "USD/CLP", "euro": "EUR/CLP", "uf": "UF", "cobre": "COBRE", "wti": "WTI",
         "spc_2a": "SPC 2A", "spc_10a": "SPC 10A", "spcuf_10a": "SPC UF 10A", "btu_10a": "BTU 10A", "ust_10a": "UST 10A"}


def delta(x, unidad: str = "tasa", texto: str | None = None) -> str:
    """Cambio con flecha de color (azul sube, rojo baja) y número en tinta: el color nunca va solo."""
    contenido = texto if texto is not None else cambio(x, unidad)
    clase = "sube" if contenido.startswith("+") else "baja" if contenido.startswith("−") else "igual"
    flecha = {"sube": "▲", "baja": "▼", "igual": "●"}[clase]
    etiqueta = {"sube": "sube", "baja": "baja", "igual": "sin cambio"}[clase]
    return (f'<span class="mm-delta {clase}"><span class="mm-flecha" aria-label="{etiqueta}">{flecha}</span>'
            f'{contenido}</span>')


def spark_svg(valores, ancho: int = 84, alto: int = 22) -> str:
    """Mini gráfico de tendencia en SVG: línea gris y último dato en el color de acento."""
    v = np.asarray(pd.Series(valores).dropna(), dtype=float)
    if len(v) < 2:
        return ""
    margen = 3
    x = np.linspace(margen, ancho - margen, len(v))
    rango = np.ptp(v)
    y = (np.full_like(v, alto / 2) if rango == 0
         else alto - margen - (v - v.min()) / rango * (alto - 2 * margen))
    camino = "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in zip(x, y))
    return (f'<svg class="mm-spark" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}" aria-hidden="true">'
            f'<path d="{camino}"/><circle cx="{x[-1]:.1f}" cy="{y[-1]:.1f}" r="2.6"/></svg>')


def cinta(tabla: pd.DataFrame) -> str:
    """Cinta superior con los indicadores clave y su cambio en el día."""
    t = tabla.set_index("columna")
    elementos = []
    for columna, nombre in CINTA.items():
        if columna not in t.index:
            continue
        fila = t.loc[columna]
        elementos.append(
            f'<div class="mm-cinta-item" title="{escape(fila["serie"])}, dato del {fecha_corta(fila["fecha del dato"])}">'
            f'<span class="mm-cinta-nombre">{nombre}</span>'
            f'<span class="mm-cinta-valor">{valor(fila["último"], fila["unidad"])}</span>'
            f'{delta(fila["1 día"], fila["unidad"])}</div>')
    return f'<div class="mm-cinta" role="region" aria-label="Indicadores del día">{"".join(elementos)}</div>'


def _celda_calor(x, unidad: str, horizonte: str, resaltada: bool) -> str:
    clase = "num mm-calor" + (" resaltado" if resaltada else "")
    if vacio(x):
        return f"<td class='{clase}'>–</td>"
    escala = ESCALAS[horizonte][0 if unidad == "tasa" else 1]
    intensidad = round(min(abs(x) / escala, 1.0) * 26, 1)
    color = "var(--mm-sube)" if x > 0 else "var(--mm-baja)"
    fondo = f"background: color-mix(in srgb, {color} {intensidad}%, transparent)" if intensidad >= 1 else ""
    return f"<td class='{clase}' style='{fondo}'>{cambio(x, unidad)}</td>"


def tabla_movimientos(tabla: pd.DataFrame, panel: pd.DataFrame, fecha, horizonte: str,
                      grupos: list[str] | None = None) -> str:
    """Tabla de movimientos por grupo, con tendencia de tres meses y celdas coloreadas por la magnitud del cambio."""
    desde = pd.Timestamp(fecha) - pd.DateOffset(months=3)
    encabezado = "".join(f"<th class='num{' resaltado' if h == horizonte else ''}'>{h}</th>" for h in resumen.HORIZONTES)
    filas = []
    for grupo in grupos or GRUPOS:
        parte = tabla[tabla["grupo"] == grupo]
        if parte.empty:
            continue
        filas.append(f"<tr class='mm-grupo'><td colspan='{3 + len(resumen.HORIZONTES)}'>{escape(grupo)}</td></tr>")
        for _, r in parte.iterrows():
            marca = (f"<span class='mm-viejo' title='Último dato: {fecha_corta(r['fecha del dato'])}'>*</span>"
                     if r["desactualizado"] else "")
            historia = panel[r["columna"]].loc[desde:fecha]
            celdas = "".join(_celda_calor(r[h], r["unidad"], h, h == horizonte) for h in resumen.HORIZONTES)
            filas.append(f"<tr><td class='mm-nombre'>{escape(r['serie'])}{marca}</td>"
                         f"<td class='num'><b>{valor(r['último'], r['unidad'])}</b></td>"
                         f"<td>{spark_svg(historia)}</td>{celdas}</tr>")
    return (f"<div class='mm-tabla-marco'><table class='mm-tabla'><thead><tr><th>Serie</th><th class='num'>Último</th>"
            f"<th>3 meses</th>{encabezado}</tr></thead><tbody>{''.join(filas)}</tbody></table></div>")


def tabla(df: pd.DataFrame, formatos: dict | None = None, numericas: set | None = None) -> str:
    """Tabla simple con formato por columna. Las columnas numéricas van alineadas a la derecha."""
    formatos = formatos or {}
    numericas = numericas if numericas is not None else {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
    encabezado = "".join(f"<th class='{'num' if c in numericas else ''}'>{escape(str(c))}</th>" for c in df.columns)
    filas = []
    for _, r in df.iterrows():
        celdas = []
        for c in df.columns:
            texto = formatos[c](r[c]) if c in formatos else escape(str(r[c]))
            celdas.append(f"<td class='{'num' if c in numericas else ''}'>{texto}</td>")
        filas.append(f"<tr>{''.join(celdas)}</tr>")
    return (f"<div class='mm-tabla-marco'><table class='mm-tabla'><thead><tr>{encabezado}</tr></thead>"
            f"<tbody>{''.join(filas)}</tbody></table></div>")


def nombre(columna: str) -> str:
    return POR_COLUMNA[columna].nombre


def numero(decimales: int):
    """Formateador de columna con decimales fijos."""
    return lambda x: num(x, decimales)
