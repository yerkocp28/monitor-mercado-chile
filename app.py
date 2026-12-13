"""Monitor de mercado Chile: tasas, monedas y materias primas, con herramientas cuantitativas.

Ejecutar con:  shiny run app.py
La aplicación solo lee datos/panel.csv; los datos se actualizan con monitor/actualizar.py.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import plotly
import plotly.graph_objects as go
from shiny import App, reactive, render, req, ui

from monitor import calculadora as calc
from monitor import resumen
from monitor.mercado import METODOS, Mercado
from monitor.series import GRUPOS, POR_COLUMNA, SERIES

RAIZ = Path(__file__).parent
PANEL = pd.read_csv(RAIZ / "datos" / "panel.csv", index_col="fecha", parse_dates=True)
METADATOS = json.loads((RAIZ / "datos" / "actualizacion.json").read_text(encoding="utf-8"))
MERCADO = Mercado(PANEL)
ULTIMA, PRIMERA = PANEL.index[-1].date(), PANEL.index[0].date()
REPO_METODOS = "https://github.com/yerkocp28/finanzas-cuantitativas-banca"

# Misma paleta categórica que dsaplicado.graficos, validada para daltonismo.
COLORES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"]
TINTA, TINTA_SECUNDARIA, GRILLA, CRITICO = "#0b0b0b", "#52514e", "#e1e0d9", "#d03b3b"


# --- Formato -------------------------------------------------------------------------


def num(x, decimales: int = 2) -> str:
    """Número con formato chileno: punto de miles y coma decimal."""
    if x is None or (isinstance(x, (float, np.floating)) and np.isnan(x)):
        return "–"
    texto = f"{x:,.{decimales}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def con_signo(x, decimales: int, sufijo: str) -> str:
    if x is None or np.isnan(x):
        return "–"
    return ("+" if x > 0 else "") + num(x, decimales) + sufijo


def figura(titulo_y: str, alto: int = 340) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        height=alto, margin=dict(l=10, r=10, t=10, b=10), template="simple_white", colorway=COLORES,
        hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None),
        font=dict(family="Segoe UI, Helvetica, Arial, sans-serif", size=12, color=TINTA_SECUNDARIA),
        yaxis=dict(title=titulo_y, gridcolor=GRILLA, showgrid=True, zeroline=False),
        xaxis=dict(gridcolor=GRILLA, showgrid=False),
        separators=",.",
    )
    return fig


def grafico(fig: go.Figure):
    """Gráfico de Plotly como HTML. plotly.js se carga una sola vez en la página, desde los archivos estáticos."""
    configuracion = {"displaylogo": False, "responsive": True, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
    return ui.HTML(fig.to_html(full_html=False, include_plotlyjs=False, config=configuracion))


def mensaje(texto: str):
    return ui.div(texto, class_="text-muted p-3")


# --- Tabla de movimientos ---------------------------------------------------------


ESCALAS = {"1 día": (10, 1), "1 semana": (20, 2), "1 mes": (40, 4), "En el año": (100, 10), "12 meses": (100, 10)}


def celda_cambio(valor: float, unidad: str, horizonte: str) -> str:
    if valor is None or np.isnan(valor):
        return "<td class='num'>–</td>"
    escala = ESCALAS[horizonte][0 if unidad == "tasa" else 1]
    alfa = round(min(abs(valor) / escala, 1.0) * 0.45, 3)
    fondo = f"rgba(42,120,214,{alfa})" if valor > 0 else f"rgba(208,59,59,{alfa})"
    texto = con_signo(valor, 1, " pb") if unidad == "tasa" else con_signo(valor, 2, "%")
    return f"<td class='num' style='background:{fondo}'>{texto}</td>"


def html_movimientos(tabla: pd.DataFrame) -> str:
    encabezado = "".join(f"<th class='num'>{h}</th>" for h in resumen.HORIZONTES)
    filas = []
    for grupo in GRUPOS:
        parte = tabla[tabla["grupo"] == grupo]
        if parte.empty:
            continue
        filas.append(f"<tr class='grupo'><td colspan='{2 + len(resumen.HORIZONTES)}'>{grupo}</td></tr>")
        for _, r in parte.iterrows():
            ultimo = f"{num(r['último'], 2)}%" if r["unidad"] == "tasa" else num(r["último"], 2)
            marca = (f" <span class='viejo' title='Último dato: {r['fecha del dato']:%d-%m-%Y}'>*</span>"
                     if r["desactualizado"] else "")
            celdas = "".join(celda_cambio(r[h], r["unidad"], h) for h in resumen.HORIZONTES)
            filas.append(f"<tr><td>{r['serie']}{marca}</td><td class='num'>{ultimo}</td>{celdas}</tr>")
    return (f"<table class='movimientos'><thead><tr><th>Serie</th><th class='num'>Último</th>{encabezado}</tr></thead>"
            f"<tbody>{''.join(filas)}</tbody></table>")


# --- Interfaz ------------------------------------------------------------------------

CSS = """
body { background: #fcfcfb; }
table.movimientos { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
table.movimientos th { font-weight: 600; color: #52514e; border-bottom: 1px solid #c3c2b7; padding: 4px 6px; }
table.movimientos td { padding: 3px 6px; border-bottom: 1px solid #efeee9; }
table.movimientos tr.grupo td { font-weight: 600; background: #f3f2ee; color: #0b0b0b; padding-top: 6px; }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.viejo { color: #d03b3b; cursor: help; }
.pie { color: #898781; font-size: 0.8rem; padding: 12px 16px; }
.tabla-simple table { font-size: 0.85rem; border-collapse: collapse; }
.tabla-simple th, .tabla-simple td { padding: 3px 10px; text-align: right; font-variant-numeric: tabular-nums; }
.tabla-simple th { color: #52514e; font-weight: 600; border-bottom: 1px solid #c3c2b7; }
.leyenda { font-size: 0.78rem; color: #52514e; }
.bslib-value-box .value-box-value { font-size: 1.35rem; }
"""

OPCIONES_TASAS = {g: {s.columna: s.nombre for s in SERIES if s.grupo == g and s.unidad == "tasa"} for g in GRUPOS}
OPCIONES_TASAS = {g: v for g, v in OPCIONES_TASAS.items() if v}
OPCIONES_PRECIOS = {s.columna: s.nombre for s in SERIES if s.unidad == "precio"}
RANGOS = {"3 meses": 92, "1 año": 366, "5 años": 1827, "Todo": None}
INDICADORES = ["tpm", "dolar", "uf", "spc_2a", "spcuf_10a", "cobre"]
PLAZOS_SWAP = {"Swap cámara en pesos": ["90d", "180d", "360d", "18m", "2a", "3a", "4a", "5a", "7a", "10a"],
               "Swap cámara en UF": ["1a", "2a", "3a", "4a", "5a", "7a", "10a", "15a", "20a"]}


def entrada_fecha(id_: str, etiqueta: str, valor: date = ULTIMA):
    return ui.input_date(id_, etiqueta, value=valor, min=PRIMERA, max=ULTIMA, format="dd-mm-yyyy", language="es",
                         weekstart=1)


pestaña_resumen = ui.nav_panel(
    "Resumen",
    ui.layout_columns(entrada_fecha("fecha_resumen", "Fecha"), ui.output_ui("aviso_resumen"), col_widths=(3, 9)),
    ui.output_ui("indicadores"),
    ui.layout_columns(
        ui.card(
            ui.card_header("Movimientos"),
            ui.output_ui("tabla_movimientos"),
            ui.card_footer(ui.span("Cambios de tasas en puntos base y de precios en porcentaje. Azul: sube; rojo: baja. "
                                   "* El dato tiene más de cinco días; el cursor muestra su fecha.", class_="leyenda")),
            ui.download_button("descargar_movimientos", "Descargar CSV", class_="btn-sm"),
        ),
        ui.div(
            ui.card(
                ui.card_header("Tasas"),
                ui.layout_columns(
                    ui.input_selectize("series_tasas", None, OPCIONES_TASAS, multiple=True,
                                       selected=["tpm", "spc_2a", "spc_10a", "spcuf_10a"]),
                    ui.input_radio_buttons("rango", None, list(RANGOS), selected="1 año", inline=True),
                    col_widths=(7, 5)),
                ui.output_ui("grafico_tasas"),
            ),
            ui.card(
                ui.card_header("Precios"),
                ui.input_select("serie_precio", None, OPCIONES_PRECIOS, selected="dolar"),
                ui.output_ui("grafico_precio"),
            ),
        ),
        col_widths=(6, 6),
    ),
)

pestaña_curvas = ui.nav_panel(
    "Curvas",
    ui.layout_sidebar(
        ui.sidebar(
            ui.input_radio_buttons("curva", "Curva", ["Swap cámara en pesos", "Swap cámara en UF", "Tesoro de EE.UU.",
                                                      "Compensación inflacionaria"]),
            entrada_fecha("fecha_curva", "Fecha"),
            ui.input_checkbox("comparar", "Comparar con otra fecha", True),
            entrada_fecha("fecha_comparacion", "Fecha de comparación", ULTIMA - timedelta(days=30)),
            ui.input_select("metodo", "Interpolación", METODOS, selected="loglineal_factores"),
            ui.download_button("descargar_curva", "Descargar curva en CSV", class_="btn-sm"),
            ui.accordion(ui.accordion_panel("Cómo se calcula", ui.markdown(
                "Bootstrapping exacto con las convenciones del swap cámara: un pago hasta 18 meses, pagos semestrales "
                "después, base act/360 y días hábiles de Chile. La curva coincide con QuantLib en cada día. "
                f"[Metodología y validación]({REPO_METODOS}/blob/main/01_curvas/01_curvas_de_descuento.ipynb).")),
                open=False),
            width=290,
        ),
        ui.layout_columns(
            ui.card(ui.card_header(ui.output_text("titulo_curva")), ui.output_ui("grafico_curva"),
                    ui.card_footer(ui.span("En las curvas de tasas, los puntos son tasas swap o par y la línea, tasas "
                                           "cero anuales: la diferencia es de convención y efecto cupón.", class_="leyenda"))),
            ui.card(ui.card_header(ui.output_text("titulo_forward")), ui.output_ui("grafico_forward")),
            col_widths=(6, 6)),
        ui.card(ui.card_header("Nodos"), ui.output_ui("tabla_curva")),
    ),
)

calc_bono = ui.nav_panel(
    "Bono",
    ui.layout_sidebar(
        ui.sidebar(
            ui.input_radio_buttons("bono_moneda", "Moneda", {"CLP": "Pesos (BCP, BTP)", "UF": "UF (BCU, BTU)"}),
            entrada_fecha("bono_fecha", "Fecha de valorización"),
            ui.input_date("bono_vencimiento", "Vencimiento", value=ULTIMA + timedelta(days=5 * 365), format="dd-mm-yyyy",
                          language="es", weekstart=1),
            ui.input_numeric("bono_cupon", "Cupón anual, %", 5.0, step=0.05),
            ui.input_checkbox("bono_tasa_mercado", "Usar la tasa de mercado de su plazo", True),
            ui.input_numeric("bono_tir", "Tasa de valorización, %", 5.5, step=0.01),
            ui.input_numeric("bono_nominal", "Nominal, millones", 1_000, step=100),
            width=290,
        ),
        ui.output_ui("bono_indicadores"),
        ui.layout_columns(
            ui.card(ui.card_header("Precio frente a tasa: exacto, con duración y con convexidad"), ui.output_ui("bono_grafico")),
            ui.card(ui.card_header("Flujos pendientes"), ui.output_ui("bono_flujos")),
            col_widths=(7, 5)),
    ),
)

calc_swap = ui.nav_panel(
    "Swap cámara",
    ui.layout_sidebar(
        ui.sidebar(
            ui.input_radio_buttons("swap_curva", "Swap", ["Swap cámara en pesos", "Swap cámara en UF"]),
            entrada_fecha("swap_fecha", "Fecha de valorización"),
            ui.input_select("swap_plazo", "Plazo", PLAZOS_SWAP["Swap cámara en pesos"], selected="5a"),
            ui.input_numeric("swap_nocional", "Nocional: millones de pesos o miles de UF", 10_000, step=1_000),
            ui.input_radio_buttons("swap_direccion", "Posición", {"paga": "Paga tasa fija", "recibe": "Recibe tasa fija"}),
            ui.input_checkbox("swap_a_la_par", "Pactado a la tasa par", False),
            ui.input_numeric("swap_tasa", "Tasa pactada, %", 5.0, step=0.01),
            ui.input_select("swap_metodo", "Interpolación", METODOS, selected="loglineal_factores"),
            width=290,
        ),
        ui.output_ui("swap_indicadores"),
        ui.layout_columns(
            ui.card(ui.card_header("Sensibilidad por nodo: millones de pesos por un punto base"), ui.output_ui("swap_grafico")),
            ui.card(ui.card_header("Flujos de la pata fija"), ui.output_ui("swap_flujos")),
            col_widths=(6, 6)),
    ),
)

calc_forward = ui.nav_panel(
    "Forward de dólar",
    ui.layout_sidebar(
        ui.sidebar(
            entrada_fecha("fwd_fecha", "Fecha de valorización"),
            ui.input_slider("fwd_meses", "Plazo, meses", 1, 24, 3),
            ui.input_numeric("fwd_nocional", "Nocional, millones de dólares", 10, step=1),
            ui.input_radio_buttons("fwd_direccion", "Posición", {"vende": "Vende dólares", "compra": "Compra dólares"}),
            ui.input_checkbox("fwd_a_mercado", "Pactado al precio de mercado", True),
            ui.input_numeric("fwd_precio", "Precio pactado, pesos por dólar", 950.0, step=0.5),
            ui.accordion(ui.accordion_panel("Cómo se calcula", ui.markdown(
                "Paridad cubierta de tasas: forward = spot × DF dólares / DF pesos, con la curva swap cámara en pesos y la "
                "del Tesoro de EE.UU. No incluye la base entre monedas, así que es una referencia y no una cotización.")),
                open=False),
            width=290,
        ),
        ui.output_ui("fwd_indicadores"),
        ui.card(ui.card_header("Precio forward justo por plazo"), ui.output_ui("fwd_grafico")),
    ),
)

pestaña_acerca = ui.nav_panel("Acerca de", ui.div(ui.markdown(f"""
### Monitor de mercado Chile

Herramienta de consulta para profesionales de tesorería, riesgo y mercados. Reúne datos públicos y gratuitos del
mercado chileno y los procesa con métodos cuantitativos validados.

**Fuentes**

- **Banco Central de Chile, Base de Datos Estadísticos:** TPM, tasa interbancaria, swaps promedio cámara en pesos y en UF,
  tasas de bonos del Banco Central y la Tesorería, UF, dólar observado, euro, cobre, petróleo y la Encuesta de
  Operadores Financieros.
- **FRED, Reserva Federal de St. Louis:** rendimientos del Tesoro de EE.UU.

**Métodos.** Las curvas, la calculadora y la compensación inflacionaria usan el paquete `cuantbanca`, con pruebas
contra QuantLib, el Banco Central y la Reserva Federal. La metodología está documentada en
[finanzas-cuantitativas-banca]({REPO_METODOS}).

**Actualización.** Datos de cierre hasta el {ULTIMA:%d-%m-%Y}, actualizados el {METADATOS['actualizado'][:10]}.
Algunas series no se publican todos los días; la tabla de movimientos marca las que tienen más de cinco días.

**Aviso.** Información con fines educativos y de análisis. No es una recomendación de inversión ni una cotización.
"""), class_="p-4", style="max-width: 820px;"))

app_ui = ui.page_navbar(
    pestaña_resumen,
    pestaña_curvas,
    ui.nav_panel("Calculadora", ui.navset_card_tab(calc_bono, calc_swap, calc_forward)),
    pestaña_acerca,
    title="Monitor de mercado Chile",
    window_title="Monitor de mercado Chile",
    header=ui.TagList(ui.head_content(ui.tags.script(src="plotly/plotly.min.js")), ui.tags.style(CSS)),
    footer=ui.div(f"Datos de cierre hasta el {ULTIMA:%d-%m-%Y}. Fuentes: Banco Central de Chile y FRED. "
                  "No es asesoría financiera.", class_="pie"),
    lang="es",
    fillable=False,
)


# --- Lógica --------------------------------------------------------------------------


def server(input, output, session):

    # Resumen ------------------------------------------------------------------------

    @reactive.calc
    def fecha_resumen() -> pd.Timestamp:
        req(input.fecha_resumen())
        return pd.Timestamp(input.fecha_resumen())

    @reactive.calc
    def tabla_resumen() -> pd.DataFrame:
        return resumen.movimientos(PANEL, fecha_resumen())

    @render.ui
    def aviso_resumen():
        dias = PANEL.index[PANEL.index <= fecha_resumen()]
        if len(dias) == 0:
            return mensaje("No hay datos antes de esa fecha.")
        if dias[-1] != fecha_resumen():
            return mensaje(f"Sin datos ese día: se muestra el último día hábil anterior, el {dias[-1]:%d-%m-%Y}.")
        return mensaje(f"Datos al {dias[-1]:%d-%m-%Y}. Último día disponible: {ULTIMA:%d-%m-%Y}.")

    @render.ui
    def indicadores():
        tabla = tabla_resumen().set_index("columna")
        cajas = []
        for columna in INDICADORES:
            if columna not in tabla.index:
                continue
            fila = tabla.loc[columna]
            tasa = fila["unidad"] == "tasa"
            valor = f"{num(fila['último'], 2)}%" if tasa else num(fila["último"], 2)
            cambio = con_signo(fila["1 día"], 1, " pb") if tasa else con_signo(fila["1 día"], 2, "%")
            cajas.append(ui.value_box(POR_COLUMNA[columna].nombre, valor, ui.span(f"1 día: {cambio}", class_="leyenda")))
        return ui.layout_columns(*cajas, col_widths=[2] * len(cajas))

    @render.ui
    def tabla_movimientos():
        return ui.HTML(html_movimientos(tabla_resumen()))

    @render.download_button(filename=lambda: f"movimientos_{fecha_resumen():%Y%m%d}.csv")
    def descargar_movimientos():
        tabla = tabla_resumen().drop(columns=["columna", "desactualizado"])
        yield tabla.to_csv(index=False, sep=";", decimal=",")

    def desde_rango() -> pd.Timestamp | None:
        dias = RANGOS[input.rango()]
        return None if dias is None else fecha_resumen() - pd.Timedelta(days=dias)

    @render.ui
    def grafico_tasas():
        columnas = list(input.series_tasas())
        fig = figura("%")
        if not columnas:
            return mensaje("Elige al menos una serie.")
        datos = resumen.serie_historica(PANEL.loc[: fecha_resumen()], columnas, desde_rango())
        for columna in columnas:
            serie = datos[columna].dropna()
            fig.add_trace(go.Scatter(x=serie.index, y=serie, name=POR_COLUMNA[columna].nombre, mode="lines",
                                     line=dict(width=1.8, shape="hv" if columna == "tpm" else "linear"),
                                     hovertemplate="%{y:.2f}%"))
        return grafico(fig)

    @render.ui
    def grafico_precio():
        columna = input.serie_precio()
        datos = resumen.serie_historica(PANEL.loc[: fecha_resumen()], [columna], desde_rango())[columna].dropna()
        fig = figura(POR_COLUMNA[columna].nombre, alto=280)
        fig.add_trace(go.Scatter(x=datos.index, y=datos, name=POR_COLUMNA[columna].nombre, mode="lines",
                                 line=dict(width=1.8, color=COLORES[0]), hovertemplate="%{y:,.2f}"))
        fig.update_layout(showlegend=False)
        return grafico(fig)

    # Curvas -------------------------------------------------------------------------

    @reactive.calc
    def fechas_curva() -> list[pd.Timestamp]:
        req(input.fecha_curva())
        fechas = [pd.Timestamp(input.fecha_curva())]
        if input.comparar() and input.fecha_comparacion():
            fechas.append(pd.Timestamp(input.fecha_comparacion()))
        return fechas

    def etiqueta(fecha: pd.Timestamp) -> str:
        return f"{fecha:%d-%m-%Y}"

    @render.text
    def titulo_curva():
        return "Compensación inflacionaria spot, % anual" if input.curva() == "Compensación inflacionaria" \
            else "Tasa cero anual compuesta, % (puntos: cotizaciones de mercado)"

    @render.text
    def titulo_forward():
        return "Compensación inflacionaria de cada año, forward, %" if input.curva() == "Compensación inflacionaria" \
            else "Tasa forward instantánea, % continua"

    @reactive.calc
    def datos_curvas() -> list[dict]:
        resultado = []
        for fecha in fechas_curva():
            try:
                if input.curva() == "Compensación inflacionaria":
                    efectiva = max(MERCADO.fecha_completa("Swap cámara en pesos", fecha),
                                   MERCADO.fecha_completa("Swap cámara en UF", fecha))
                    resultado.append({"fecha": efectiva, "compensacion": MERCADO.compensacion(efectiva, input.metodo())})
                else:
                    efectiva, cot = MERCADO.cotizaciones(input.curva(), fecha)
                    curva = MERCADO.curva(input.curva(), efectiva, input.metodo())
                    resultado.append({"fecha": efectiva, "curva": curva, "cotizaciones": cot,
                                      "tabla": MERCADO.tabla_curva(input.curva(), efectiva, input.metodo())})
            except ValueError:
                continue
        return resultado

    @render.ui
    def grafico_curva():
        fig = figura("%")
        for i, d in enumerate(datos_curvas()):
            color = COLORES[i]
            if "compensacion" in d:
                c = d["compensacion"]
                fig.add_trace(go.Scatter(x=c["plazo"], y=c["spot, %"], name=etiqueta(d["fecha"]), mode="lines+markers",
                                         line=dict(color=color, width=2), hovertemplate="%{y:.2f}%"))
                continue
            curva = d["curva"]
            plazos = np.linspace(0.02, curva.tiempos[-1], 300)
            fig.add_trace(go.Scatter(x=plazos, y=100 * np.expm1(curva.cero(plazos)), name=etiqueta(d["fecha"]),
                                     mode="lines", line=dict(color=color, width=2, dash="solid" if i == 0 else "dash"),
                                     hovertemplate="%{y:.3f}%"))
            fig.add_trace(go.Scatter(x=curva.tiempos, y=d["cotizaciones"].to_numpy(), mode="markers", showlegend=False,
                                     marker=dict(color=color, size=8, line=dict(color="white", width=1)),
                                     name=f"cotización {etiqueta(d['fecha'])}", hovertemplate="%{y:.3f}%"))
        fig.update_xaxes(title="plazo, años")
        return grafico(fig)

    @render.ui
    def grafico_forward():
        fig = figura("%")
        for i, d in enumerate(datos_curvas()):
            color = COLORES[i]
            if "compensacion" in d:
                c = d["compensacion"]
                fig.add_trace(go.Bar(x=c["plazo"], y=c["forward del año, %"], name=etiqueta(d["fecha"]),
                                     marker_color=color, hovertemplate="%{y:.2f}%"))
                fig.add_hline(y=3, line=dict(color="#898781", width=1, dash="dot"), annotation_text="meta 3%")
                fig.update_layout(barmode="group")
                fig.update_xaxes(title="año")
                continue
            curva = d["curva"]
            plazos = np.linspace(0.02, curva.tiempos[-1], 400)
            fig.add_trace(go.Scatter(x=plazos, y=100 * curva.forward_instantaneo(plazos), name=etiqueta(d["fecha"]),
                                     mode="lines", line=dict(color=color, width=2, dash="solid" if i == 0 else "dash"),
                                     hovertemplate="%{y:.3f}%"))
        fig.update_xaxes(title="plazo, años")
        return grafico(fig)

    @render.ui
    def tabla_curva():
        datos = datos_curvas()
        if not datos:
            return mensaje("No hay cotizaciones completas para esa fecha.")
        if "compensacion" in datos[0]:
            tabla = datos[0]["compensacion"].set_index("plazo")
            tabla.columns = [f"{c} ({etiqueta(datos[0]['fecha'])})" for c in tabla.columns]
            if len(datos) > 1:
                previa = datos[1]["compensacion"].set_index("plazo")
                tabla["cambio spot, pb"] = 100 * (datos[0]["compensacion"].set_index("plazo")["spot, %"] - previa["spot, %"])
            tabla.index = [f"{p} años" if p > 1 else "1 año" for p in tabla.index]
        else:
            tabla = datos[0]["tabla"].set_index("plazo")[["cotización, %", "tasa cero anual, %", "factor de descuento"]]
            tabla.columns = [f"{c} ({etiqueta(datos[0]['fecha'])})" if c != "factor de descuento" else c for c in tabla.columns]
            if len(datos) > 1:
                previa = datos[1]["tabla"].set_index("plazo")
                actual = datos[0]["tabla"].set_index("plazo")
                tabla[f"cotización ({etiqueta(datos[1]['fecha'])})"] = previa["cotización, %"]
                tabla["cambio cotización, pb"] = 100 * (actual["cotización, %"] - previa["cotización, %"])
                tabla["cambio cero, pb"] = 100 * (actual["tasa cero anual, %"] - previa["tasa cero anual, %"])
        formato = {c: (lambda x: num(x, 5)) if "factor" in c else (lambda x: num(x, 1)) if "pb" in c else (lambda x: num(x, 3))
                   for c in tabla.columns}
        return ui.div(ui.HTML(tabla.style.format(formato).to_html()), class_="tabla-simple")

    @render.download_button(filename=lambda: f"curva_{input.fecha_curva():%Y%m%d}.csv")
    def descargar_curva():
        filas = []
        for d in datos_curvas():
            if "compensacion" in d:
                tabla = d["compensacion"].assign(fecha=etiqueta(d["fecha"]))
            else:
                plazos = np.round(np.arange(0.25, d["curva"].tiempos[-1] + 1e-9, 0.25), 2)
                tabla = pd.DataFrame({"fecha": etiqueta(d["fecha"]), "plazo_anios": plazos,
                                      "tasa_cero_anual_pct": 100 * np.expm1(d["curva"].cero(plazos)),
                                      "factor_descuento": d["curva"].factor(plazos),
                                      "forward_instantanea_pct": 100 * d["curva"].forward_instantaneo(plazos)})
            filas.append(tabla)
        yield pd.concat(filas).to_csv(index=False, sep=";", decimal=",")

    # Calculadora: bono ----------------------------------------------------------------

    @reactive.calc
    def bono() -> dict:
        req(input.bono_fecha(), input.bono_vencimiento(), input.bono_cupon() is not None)
        moneda = input.bono_moneda()
        curva_swap = "Swap cámara en pesos" if moneda == "CLP" else "Swap cámara en UF"
        fecha = MERCADO.fecha_completa(curva_swap, pd.Timestamp(input.bono_fecha())).date()
        vencimiento = input.bono_vencimiento()
        if vencimiento <= fecha:
            return {"error": "El vencimiento debe ser posterior a la fecha de valorización."}
        flujos = calc.flujos_bono(fecha, vencimiento, input.bono_cupon() / 100)
        plazo = (vencimiento - fecha).days / 365
        prefijo = "bcp" if moneda == "CLP" else "btu"
        tasas = {}
        for col in [c for c in PANEL.columns if c.startswith(prefijo + "_")]:
            serie = PANEL[col].loc[: pd.Timestamp(fecha)].dropna()
            if len(serie) and (pd.Timestamp(fecha) - serie.index[-1]).days <= 15:
                tasas[float(col.split("_")[1][:-1])] = serie.iloc[-1] / 100
        tasa_mercado = float(np.interp(plazo, sorted(tasas), [tasas[k] for k in sorted(tasas)])) if tasas else None
        if input.bono_tasa_mercado() and tasa_mercado is not None:
            tir = tasa_mercado
        else:
            req(input.bono_tir() is not None)
            tir = input.bono_tir() / 100
        metricas = calc.metricas_bono(flujos, tir)
        curva = MERCADO.curva(curva_swap, fecha)
        spread = calc.spread_sobre_curva(flujos, fecha, curva, tir)
        return {"fecha": fecha, "flujos": flujos, "tir": tir, "tasa_mercado": tasa_mercado, "metricas": metricas,
                "spread": spread, "moneda": moneda}

    @render.ui
    def bono_indicadores():
        b = bono()
        if "error" in b:
            return mensaje(b["error"])
        m, nominal = b["metricas"], input.bono_nominal() or 0
        unidad = "millones de pesos" if b["moneda"] == "CLP" else "millones de UF"
        origen = "de mercado, interpolada" if input.bono_tasa_mercado() and b["tasa_mercado"] is not None else "ingresada"
        return ui.TagList(
            ui.layout_columns(
                ui.value_box("Precio por 100 de nominal", num(m["valor"], 4), ui.span(f"tasa {origen}: {num(100 * b['tir'], 3)}%", class_="leyenda")),
                ui.value_box("Duración modificada", f"{num(m['duración modificada'], 2)} años", ui.span(f"Macaulay: {num(m['duración de Macaulay'], 2)}", class_="leyenda")),
                ui.value_box("Convexidad", num(m["convexidad"], 2)),
                ui.value_box("DV01", num(m["DV01"] * nominal / 100, 3), ui.span(f"{unidad} por punto base", class_="leyenda")),
                ui.value_box("Spread sobre swap", f"{num(1e4 * b['spread'], 1)} pb", ui.span("z-spread continuo", class_="leyenda")),
                col_widths=[2, 3, 2, 3, 2]),
            mensaje(f"Valorizado al {b['fecha']:%d-%m-%Y}, con tasa anual compuesta en base 365."),
        )

    @render.ui
    def bono_grafico():
        b = bono()
        if "error" in b:
            return mensaje(b["error"])
        m = b["metricas"]
        cambios = np.linspace(-300, 300, 121)
        exacto = [calc.valor_con_tir(b["flujos"], b["tir"] + c / 1e4) for c in cambios]
        dy = cambios / 1e4
        duracion = m["valor"] * (1 - m["duración modificada"] * dy)
        convexidad = duracion + m["valor"] * 0.5 * m["convexidad"] * dy ** 2
        fig = figura("precio por 100")
        fig.add_trace(go.Scatter(x=100 * b["tir"] + cambios / 100, y=exacto, name="exacto", line=dict(width=2.6)))
        fig.add_trace(go.Scatter(x=100 * b["tir"] + cambios / 100, y=duracion, name="con duración", line=dict(dash="dash")))
        fig.add_trace(go.Scatter(x=100 * b["tir"] + cambios / 100, y=convexidad, name="con duración y convexidad",
                                 line=dict(dash="dot")))
        fig.update_xaxes(title="tasa, %")
        return grafico(fig)

    @render.ui
    def bono_flujos():
        b = bono()
        if "error" in b:
            return mensaje(b["error"])
        tabla = b["flujos"].copy()
        tabla["valor presente"] = tabla["flujo"] / (1 + b["tir"]) ** tabla["años"]
        tabla["fecha"] = pd.to_datetime(tabla["fecha"]).dt.strftime("%d-%m-%Y")
        estilo = tabla.style.hide(axis="index").format({"años": lambda x: num(x, 3), "flujo": lambda x: num(x, 3),
                                                        "valor presente": lambda x: num(x, 3)})
        return ui.div(ui.HTML(estilo.to_html()), class_="tabla-simple", style="max-height: 360px; overflow-y: auto;")

    # Calculadora: swap ----------------------------------------------------------------

    @reactive.effect
    @reactive.event(input.swap_curva)
    def _plazos_swap():
        plazos = PLAZOS_SWAP[input.swap_curva()]
        ui.update_select("swap_plazo", choices=plazos, selected="5a" if "5a" in plazos else plazos[0])
        ui.update_numeric("swap_nocional", value=10_000 if input.swap_curva() == "Swap cámara en pesos" else 250)

    @reactive.calc
    def swap() -> dict:
        req(input.swap_fecha(), input.swap_plazo(), input.swap_nocional())
        nombre = input.swap_curva()
        fecha = MERCADO.fecha_completa(nombre, pd.Timestamp(input.swap_fecha()))
        curva = MERCADO.curva(nombre, fecha, input.swap_metodo())
        conversion = 1.0 if nombre == "Swap cámara en pesos" else MERCADO.valor("uf", fecha)[1] / 1_000
        tasa = None if input.swap_a_la_par() else (input.swap_tasa() or 0) / 100
        resultado = calc.swap_camara(fecha.date(), input.swap_plazo(), tasa, input.swap_nocional(), curva,
                                     paga_fija=input.swap_direccion() == "paga", conversion=conversion)
        resultado["por nodo"].index = MERCADO.cotizaciones(nombre, fecha)[1].index
        return {**resultado, "fecha": fecha, "curva": curva}

    @render.ui
    def swap_indicadores():
        s = swap()
        return ui.TagList(
            ui.layout_columns(
                ui.value_box("Tasa par", f"{num(100 * s['tasa par'], 4)}%", ui.span(f"al {s['fecha']:%d-%m-%Y}", class_="leyenda")),
                ui.value_box("Tasa pactada", f"{num(100 * s['tasa pactada'], 4)}%",
                             ui.span(f"{con_signo(1e4 * (s['tasa pactada'] - s['tasa par']), 1, ' pb')} sobre la par", class_="leyenda")),
                ui.value_box("Valor de la posición", num(s["valor"], 1), ui.span("millones de pesos", class_="leyenda")),
                ui.value_box("DV01", num(s["DV01"], 2), ui.span("millones de pesos por punto base paralelo", class_="leyenda")),
                col_widths=[3, 3, 3, 3]),
        )

    @render.ui
    def swap_grafico():
        s = swap()
        sens = s["por nodo"]
        fig = figura("millones por pb", alto=320)
        fig.add_trace(go.Bar(x=list(sens.index), y=sens.to_numpy(), marker_color=[COLORES[0] if v >= 0 else CRITICO for v in sens],
                             hovertemplate="%{y:,.3f}", name="sensibilidad"))
        fig.update_layout(showlegend=False, hovermode="closest")
        fig.update_xaxes(title="nodo de la curva", type="category")
        return grafico(fig)

    @render.ui
    def swap_flujos():
        tabla = swap()["flujos"].copy()
        tabla["fecha de pago"] = pd.to_datetime(tabla["fecha de pago"]).dt.strftime("%d-%m-%Y")
        estilo = tabla.style.hide(axis="index").format({"devengo act/360": lambda x: num(x, 4),
                                                        "interés fijo": lambda x: num(x, 2),
                                                        "factor de descuento": lambda x: num(x, 5)})
        return ui.div(ui.HTML(estilo.to_html()), class_="tabla-simple", style="max-height: 360px; overflow-y: auto;")

    # Calculadora: forward -------------------------------------------------------------

    @reactive.calc
    def mercado_forward() -> dict:
        req(input.fwd_fecha())
        fecha = max(MERCADO.fecha_completa("Swap cámara en pesos", pd.Timestamp(input.fwd_fecha())),
                    MERCADO.fecha_completa("Tesoro de EE.UU.", pd.Timestamp(input.fwd_fecha())))
        return {"fecha": fecha, "pesos": MERCADO.curva("Swap cámara en pesos", fecha),
                "dolar": MERCADO.curva("Tesoro de EE.UU.", fecha), "spot": MERCADO.valor("dolar", fecha)[1]}

    @reactive.calc
    def forward() -> dict:
        m = mercado_forward()
        req(input.fwd_meses(), input.fwd_nocional())
        precio = None if input.fwd_a_mercado() else input.fwd_precio()
        return calc.forward_dolar(m["fecha"].date(), input.fwd_meses(), m["pesos"], m["dolar"], m["spot"],
                                  input.fwd_nocional(), precio, vende=input.fwd_direccion() == "vende")

    @render.ui
    def fwd_indicadores():
        f, m = forward(), mercado_forward()
        return ui.layout_columns(
            ui.value_box("Dólar spot", num(m["spot"], 2), ui.span(f"observado al {m['fecha']:%d-%m-%Y}", class_="leyenda")),
            ui.value_box("Precio forward", num(f["precio forward"], 2), ui.span(f"vence el {f['vencimiento']:%d-%m-%Y}", class_="leyenda")),
            ui.value_box("Puntos forward", con_signo(f["puntos forward"], 2, ""),
                         ui.span(f"pesos {num(f['tasa en pesos, base 360, %'], 2)}%, dólares {num(f['tasa en dólares, base 360, %'], 2)}%", class_="leyenda")),
            ui.value_box("Valor del contrato", num(f["valor"], 1), ui.span("millones de pesos", class_="leyenda")),
            ui.value_box("Delta", num(f["delta por peso de dólar"], 2),
                         ui.span(f"millones por peso; DV01 pesos {num(f['DV01 pesos'], 3)}", class_="leyenda")),
            col_widths=[2, 2, 3, 2, 3])

    @render.ui
    def fwd_grafico():
        m = mercado_forward()
        meses = list(range(1, 25))
        precios = [calc.forward_dolar(m["fecha"].date(), k, m["pesos"], m["dolar"], m["spot"], 1)["precio forward"] for k in meses]
        fig = figura("pesos por dólar", alto=320)
        fig.add_trace(go.Scatter(x=meses, y=precios, mode="lines+markers", name="forward", line=dict(width=2),
                                 hovertemplate="%{y:,.2f}"))
        fig.add_hline(y=m["spot"], line=dict(color="#898781", dash="dot"), annotation_text="spot")
        fig.update_layout(showlegend=False)
        fig.update_xaxes(title="plazo, meses")
        return grafico(fig)


app = App(app_ui, server, static_assets={"/plotly": Path(plotly.__file__).parent / "package_data"})
