"""Monitor de mercado Chile: tasas, monedas, inflación y política monetaria, con herramientas cuantitativas.

Ejecutar con:  shiny run app.py
La aplicación solo lee datos/panel.csv; los datos se actualizan con monitor/actualizar.py.
Los gráficos son de Highcharts (www/monitor.js) y el estilo está en www/monitor.css.
"""

from __future__ import annotations

import json
from datetime import timedelta
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
from shiny import App, reactive, render, req, ui

from monitor import analisis, resumen, textos, vistas
from monitor import calculadora as calc
from monitor import graficos as hc
from monitor.formato import cambio, con_signo, fecha_corta, fecha_larga, num, valor, vacio
from monitor.mercado import METODOS, Mercado
from monitor.series import GRUPOS, POR_COLUMNA, SERIES

RAIZ = Path(__file__).parent
PANEL = pd.read_csv(RAIZ / "datos" / "panel.csv", index_col="fecha", parse_dates=True)
METADATOS = json.loads((RAIZ / "datos" / "actualizacion.json").read_text(encoding="utf-8"))
MERCADO = Mercado(PANEL)
ULTIMA, PRIMERA = PANEL.index[-1].date(), PANEL.index[0].date()
REPO_METODOS = "https://github.com/yerkocp28/finanzas-cuantitativas-banca"
HIGHCHARTS = "https://cdn.jsdelivr.net/npm/highcharts@12.6.2"
MODULOS_HIGHCHARTS = ["highstock.js", "modules/exporting.js", "modules/export-data.js", "modules/offline-exporting.js",
                      "modules/accessibility.js"]

HORIZONTES = list(resumen.HORIZONTES)
ESCALONADAS = {"tpm", "eof_tpm_proxima", "eof_tpm_12m", "eof_tpm_24m"}
OPCIONES_TASAS = {g: {s.columna: s.nombre for s in SERIES if s.grupo == g and s.unidad == "tasa"} for g in GRUPOS}
OPCIONES_TASAS = {g: v for g, v in OPCIONES_TASAS.items() if v}
OPCIONES_PRECIOS = {s.columna: s.nombre for s in SERIES if s.unidad == "precio"}
PLAZOS_SWAP = {"Swap cámara en pesos": ["90d", "180d", "360d", "18m", "2a", "3a", "4a", "5a", "7a", "10a"],
               "Swap cámara en UF": ["1a", "2a", "3a", "4a", "5a", "7a", "10a", "15a", "20a"]}
CURVAS = {"Swap cámara en pesos": "Pesos", "Swap cámara en UF": "UF", "Tesoro de EE.UU.": "Tesoro EE.UU."}

# Indicadores destacados del resumen: etiqueta, prefijo del valor y término del glosario.
INDICADORES = {
    "tpm": ("TPM", "", "tpm"),
    "dolar": ("Dólar observado", "$", "dolar_obs"),
    "uf": ("UF", "$", "uf"),
    "spc_2a": ("Swap en pesos a 2 años", "", "spc"),
    "spcuf_10a": ("Swap en UF a 10 años", "", "spc_uf"),
    "cobre": ("Cobre, por libra", "US$", "cobre"),
}

FILTROS_TABLA = {"todos": "Todo", "locales": "Tasas locales", "bonos": "Bonos", "monedas": "Monedas y materias primas",
                 "eeuu": "EE.UU.", "eof": "Encuesta"}
GRUPOS_FILTRO = {
    "todos": None,
    "locales": ["Política monetaria", "Swap cámara en pesos", "Swap cámara en UF"],
    "bonos": ["Bonos del BCCh y la Tesorería en pesos", "Bonos del BCCh y la Tesorería en UF"],
    "monedas": ["Monedas", "Materias primas"],
    "eeuu": ["Tesoro de EE.UU."],
    "eof": ["Encuesta de Operadores Financieros"],
}


# --- Piezas de interfaz ------------------------------------------------------------------


def ayuda(clave: str):
    """Ícono de ayuda con la definición corta del glosario."""
    termino = textos.GLOSARIO[clave]
    icono = ui.span("i", class_="mm-info", tabindex="0", role="img", aria_label=f"Qué es: {termino.nombre}")
    return ui.tooltip(icono, termino.corto, placement="top")


def tarjeta(titulo, *contenido, sub=None, clave: str | None = None, acciones=None, pie=None, clase: str = ""):
    cabecera = ui.card_header(
        ui.div(ui.div(titulo, ayuda(clave) if clave else None, class_="mm-card-titulo"),
               ui.div(sub, class_="mm-card-sub") if sub is not None else None),
        ui.div(*acciones, class_="mm-card-acciones") if acciones else None,
    )
    partes = [cabecera, *contenido]
    if pie is not None:
        partes.append(ui.card_footer(pie))
    return ui.card(*partes, class_=clase or None)


def encabezado(titulo, subtitulo, *controles, extra=None):
    return ui.div(
        ui.div(ui.h1(titulo, class_="mm-h1"), ui.p(subtitulo, class_="mm-sub"), extra),
        ui.div(*controles, class_="mm-controles") if controles else None,
        class_="mm-encabezado",
    )


def segmentado(id_: str, opciones, seleccion: str, etiqueta=None, bloque: bool = False):
    return ui.div(ui.input_radio_buttons(id_, etiqueta, opciones, selected=seleccion, inline=True),
                  class_="mm-seg" + (" mm-seg-bloque" if bloque else ""))


def lista(frases: list[tuple[str, str]]):
    elementos = "".join(f"<li><div><span class='mm-tema'>{escape(tema)}</span>{texto}</div></li>" for tema, texto in frases)
    return ui.HTML(f"<ul class='mm-lectura'>{elementos}</ul>")


def vacio_msg(texto: str):
    return ui.div(texto, class_="mm-vacio")


def kpi(etiqueta: str, valor_texto: str, delta_html: str = "", sub: str = "", clave: str | None = None, grafico=None):
    return ui.div(
        ui.div(ui.span(etiqueta), ayuda(clave) if clave else None, class_="mm-kpi-etiqueta"),
        ui.div(valor_texto, class_="mm-kpi-valor"),
        ui.div(ui.HTML(delta_html), ui.span(sub, class_="mm-kpi-sub"), class_="mm-kpi-pie"),
        grafico,
        class_="mm-kpi",
    )


def delta_pb(x, decimales: int = 0) -> str:
    return vistas.delta(x, texto=con_signo(x, decimales, " pb"))


def escalones(trayectoria: pd.DataFrame) -> list[list]:
    """Trayectoria mensual como escalones: cada tasa desde el inicio de su mes, más el cierre del último."""
    inicios = hc.ms(trayectoria["desde"])
    tasas = trayectoria["tasa, %"].round(4).tolist()
    return [[t, v] for t, v in zip(inicios, tasas)] + [[hc.ms([trayectoria["hasta"].iloc[-1]])[0], tasas[-1]]]


def linea_hoy(fecha) -> dict:
    return {"value": hc.ms([fecha])[0], "color": "@eje", "width": 1, "zIndex": 3,
            "label": {"text": "Hoy", "rotation": 0, "y": 14, "x": 5, "style": {"color": "@tinta-3", "fontSize": "11px"}}}


def ultimo_valor(columna: str, fecha) -> float:
    datos = PANEL[columna].loc[: pd.Timestamp(fecha)].dropna()
    return float(datos.iloc[-1]) if len(datos) else np.nan


def valor_con_prefijo(x, unidad: str, prefijo: str) -> str:
    return f"{prefijo}{valor(x, unidad)}"


LOGO = ui.HTML('<span class="mm-logo" aria-hidden="true"><svg viewBox="0 0 16 16"><path d="M1.5 11.5 L5.5 7 L8.5 9.5 '
               'L14.5 3.5" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>')
MARCA = ui.span(LOGO, ui.span("Monitor de mercado"), ui.span("Chile", class_="mm-marca-pais"), class_="mm-marca")

CABEZA = ui.head_content(
    ui.tags.meta(name="description", content="Tasas, monedas, inflación y política monetaria de Chile, con herramientas "
                                             "cuantitativas y datos públicos."),
    ui.tags.link(rel="preconnect", href="https://fonts.googleapis.com"),
    ui.tags.link(rel="preconnect", href="https://fonts.gstatic.com", crossorigin=""),
    ui.tags.link(rel="stylesheet", href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"),
    *[ui.tags.script(src=f"{HIGHCHARTS}/{modulo}") for modulo in MODULOS_HIGHCHARTS],
    ui.tags.link(rel="stylesheet", href="estatico/monitor.css"),
    ui.tags.script(src="estatico/monitor.js"),
)


# --- Resumen --------------------------------------------------------------------------------

pestaña_resumen = ui.nav_panel(
    "Resumen",
    encabezado(ui.output_text("titulo_resumen", inline=True),
               "Tasas, monedas y materias primas al cierre, con sus cambios y una lectura automática de lo más relevante.",
               segmentado("horizonte", HORIZONTES, "1 día", etiqueta="Horizonte de los cambios"),
               extra=ui.output_ui("aviso_fecha")),
    ui.output_ui("kpis_resumen"),
    ui.layout_columns(
        tarjeta("Lectura del día", ui.output_ui("lectura_resumen"), sub="Lo más relevante del período, en palabras"),
        tarjeta("Mayores movimientos de tasas", ui.output_ui("grafico_movimientos"),
                sub=ui.output_text("sub_movimientos", inline=True), clave="pb"),
        col_widths=(5, 7),
    ),
    ui.layout_columns(
        tarjeta("Historia de tasas",
                ui.div(ui.input_selectize("series_tasas", None, OPCIONES_TASAS, multiple=True, width="100%",
                                          selected=["tpm", "spc_2a", "spc_10a", "spcuf_10a"], remove_button=True,
                                          options={"maxItems": 8, "placeholder": "Agrega series"}),
                       class_="mm-card-filtros"),
                ui.output_ui("grafico_tasas"),
                sub="Elige hasta ocho series. Cambia el rango con los botones o con el navegador inferior."),
        tarjeta("Precios",
                ui.div(ui.input_selectize("series_precios", None, OPCIONES_PRECIOS, multiple=True, width="100%",
                                          selected=["dolar"], remove_button=True,
                                          options={"maxItems": 5, "placeholder": "Agrega series"}),
                       class_="mm-card-filtros"),
                ui.output_ui("grafico_precios"),
                sub="Con dos o más series, cada una se muestra como cambio % desde el inicio del rango."),
        col_widths=(7, 5),
    ),
    ui.div(tarjeta(
        "Movimientos del mercado", ui.output_ui("tabla_movimientos"),
        sub="Último dato, tendencia de tres meses y cambio a cada horizonte. Tasas en puntos base y precios en porcentaje.",
        acciones=[segmentado("grupo_tabla", FILTROS_TABLA, "todos"),
                  ui.download_button("descargar_movimientos", "Descargar CSV", class_="btn-mm")],
        pie=ui.span("El color de fondo crece con el tamaño del cambio: azul ▲ sube, rojo ▼ baja. La columna destacada es "
                    "el horizonte elegido arriba. * El último dato tiene más de cinco días; el cursor muestra su fecha.",
                    class_="mm-leyenda")), class_="mm-seccion"),
    value="resumen",
)


# --- Curvas -----------------------------------------------------------------------------------

pestaña_curvas = ui.nav_panel(
    "Curvas",
    encabezado("Curvas de tasas",
               "Curvas cero exactas desde las cotizaciones del día, con las convenciones del swap cámara y validadas "
               "contra QuantLib. Compara dos fechas para ver cómo se movió cada tramo.",
               segmentado("curva", CURVAS, "Swap cámara en pesos", etiqueta="Curva"),
               ui.input_select("comparar", "Comparar con", list(analisis.COMPARACIONES), selected="1 mes", width="170px"),
               ui.input_select("metodo", "Interpolación", METODOS, selected="loglineal_factores", width="220px"),
               ui.download_button("descargar_curva", "Descargar CSV", class_="btn-mm")),
    ui.layout_columns(
        tarjeta(ui.output_text("titulo_curva", inline=True), ui.output_ui("grafico_curva"),
                sub="Línea: tasa cero anual compuesta. Puntos: cotizaciones de mercado; huecos, la fecha de comparación.",
                clave="tasa_cero"),
        tarjeta("Cambio por nodo", ui.output_ui("grafico_cambio_nodos"), sub=ui.output_text("sub_cambio_nodos", inline=True),
                clave="pb"),
        col_widths=(7, 5),
    ),
    ui.layout_columns(
        tarjeta("Tasas forward instantáneas", ui.output_ui("grafico_forward"),
                sub="La tasa de cada instante futuro que está implícita en la curva, en % continuo.", clave="forward"),
        tarjeta("Pendiente: 10 años menos 2 años", ui.output_ui("grafico_pendiente"),
                sub="En puntos base. Bajo cero, la curva está invertida.", clave="pendiente"),
        col_widths=(7, 5),
    ),
    ui.layout_columns(
        tarjeta("Nodos", ui.output_ui("tabla_curva"), sub="Cotización, tasa cero y factor de descuento en cada plazo",
                clave="factor"),
        tarjeta("Cómo leer esta curva", ui.output_ui("lectura_curva"), clave="bootstrapping"),
        col_widths=(7, 5),
    ),
    value="curvas",
)


# --- Política monetaria -----------------------------------------------------------------------

pestaña_tpm = ui.nav_panel(
    "Política monetaria",
    encabezado("¿Qué TPM espera el mercado?",
               "La curva swap en pesos descuenta una trayectoria para la tasa de política monetaria. Aquí se compara con "
               "la TPM vigente y con la Encuesta de Operadores Financieros."),
    ui.output_ui("kpis_tpm"),
    ui.layout_columns(
        tarjeta("Trayectoria de la TPM", ui.output_ui("grafico_trayectoria"),
                sub="TPM de los últimos dos años, TPM implícita en los swaps hoy y hace un mes, y encuesta",
                clave="tpm_implicita"),
        tarjeta("Cómo leerlo", ui.output_ui("lectura_tpm"),
                ui.HTML('<div class="mm-formula">TPM implícita = (DF(t₁) / DF(t₂) − 1) × 360 / días</div>')),
        col_widths=(8, 4),
    ),
    ui.div(tarjeta("TPM, swap a 2 años y encuesta a 12 meses", ui.output_ui("grafico_historia_tpm"),
                   sub="El swap a 2 años suele anticipar los movimientos de la TPM; la encuesta muestra lo que esperan "
                       "los operadores.", clave="eof"), class_="mm-seccion"),
    value="tpm",
)


# --- Inflación y UF -----------------------------------------------------------------------------

pestaña_inflacion = ui.nav_panel(
    "Inflación y UF",
    encabezado("Inflación que descuenta el mercado",
               "La diferencia entre las tasas en pesos y en UF revela la inflación que espera el mercado y, con ella, "
               "el valor futuro de la UF."),
    ui.output_ui("kpis_inflacion"),
    ui.layout_columns(
        tarjeta("Compensación inflacionaria por plazo", ui.output_ui("grafico_compensacion"),
                sub="Promedio anual hasta cada plazo (puntos) e inflación de cada año (escalones), con el rango meta",
                clave="compensacion"),
        tarjeta("UF: historia y proyección", ui.output_ui("grafico_uf"),
                sub="UF diaria del último año y UF que se puede pactar hoy a cada plazo", clave="uf_forward"),
        col_widths=(7, 5),
    ),
    ui.layout_columns(
        tarjeta("Compensación inflacionaria en el tiempo", ui.output_ui("grafico_compensacion_historia"),
                sub="Aproximación con tasas swap par: (1 + tasa en pesos) / (1 + tasa en UF) − 1", clave="meta"),
        tarjeta("Cómo leerlo", ui.output_ui("lectura_inflacion"),
                ui.HTML('<div class="mm-formula">UF(t) = UF hoy × DF<sub>UF</sub>(t) / DF<sub>CLP</sub>(t)</div>')),
        col_widths=(8, 4),
    ),
    value="inflacion",
)


# --- Calculadora --------------------------------------------------------------------------------

calc_bono = ui.nav_panel(
    "Bono",
    ui.layout_columns(
        tarjeta("Supuestos",
                segmentado("bono_moneda", {"CLP": "Pesos", "UF": "UF"}, "CLP", etiqueta="Moneda", bloque=True),
                ui.input_date("bono_vencimiento", "Vencimiento", value=ULTIMA + timedelta(days=5 * 365),
                              format="dd-mm-yyyy", language="es", weekstart=1),
                ui.input_numeric("bono_cupon", "Cupón anual, %", 5.0, step=0.05),
                ui.input_switch("bono_tasa_mercado", "Usar la tasa de mercado de su plazo", True),
                ui.panel_conditional("!input.bono_tasa_mercado",
                                     ui.input_numeric("bono_tir", "Tasa de valorización, %", 5.5, step=0.01)),
                ui.input_numeric("bono_nominal", "Nominal, millones", 1_000, step=100),
                ui.input_slider("bono_shock", "Escenario: cambio de tasa, pb", -300, 300, 100, step=5),
                clase="mm-supuestos"),
        ui.div(
            ui.output_ui("bono_kpis"),
            ui.layout_columns(
                tarjeta("Precio y tasa", ui.output_ui("bono_grafico"),
                        sub="Precio exacto frente a las aproximaciones por duración y por duración y convexidad",
                        clave="convexidad"),
                tarjeta("Escenario", ui.output_ui("bono_escenario"),
                        ui.HTML('<div class="mm-formula">ΔP/P ≈ −D·Δy + ½·C·Δy²</div>'), clave="duracion"),
                col_widths=(7, 5)),
            tarjeta("Flujos pendientes", ui.output_ui("bono_flujos"),
                    sub="Cupones semestrales y amortización al vencimiento, por 100 de nominal"),
        ),
        col_widths=(3, 9),
    ),
)

calc_swap = ui.nav_panel(
    "Swap cámara",
    ui.layout_columns(
        tarjeta("Supuestos",
                segmentado("swap_curva", {"Swap cámara en pesos": "Pesos", "Swap cámara en UF": "UF"},
                           "Swap cámara en pesos", etiqueta="Moneda", bloque=True),
                ui.input_select("swap_plazo", "Plazo", PLAZOS_SWAP["Swap cámara en pesos"], selected="5a"),
                ui.input_numeric("swap_nocional", "Nocional: millones de pesos o miles de UF", 10_000, step=1_000),
                segmentado("swap_direccion", {"paga": "Paga fija", "recibe": "Recibe fija"}, "paga",
                           etiqueta="Posición", bloque=True),
                ui.input_switch("swap_a_la_par", "Pactado a la tasa par de hoy", False),
                ui.panel_conditional("!input.swap_a_la_par",
                                     ui.input_numeric("swap_tasa", "Tasa pactada, %", 5.0, step=0.01)),
                ui.input_select("swap_metodo", "Interpolación", METODOS, selected="loglineal_factores"),
                clase="mm-supuestos"),
        ui.div(
            ui.output_ui("swap_kpis"),
            ui.layout_columns(
                tarjeta("Sensibilidad por nodo", ui.output_ui("swap_grafico"),
                        sub="Millones de pesos por un punto base en cada nodo de la curva", clave="kr01"),
                tarjeta("Qué significa", ui.output_ui("swap_explicacion"), clave="tasa_par"),
                col_widths=(7, 5)),
            tarjeta("Flujos de la pata fija", ui.output_ui("swap_flujos"),
                    sub="Intereses fijos en base act/360, con signo desde tu posición"),
        ),
        col_widths=(3, 9),
    ),
)

calc_forward = ui.nav_panel(
    "Forward de dólar",
    ui.layout_columns(
        tarjeta("Supuestos",
                ui.input_slider("fwd_meses", "Plazo, meses", 1, 24, 3),
                ui.input_numeric("fwd_nocional", "Nocional, millones de dólares", 10, step=1),
                segmentado("fwd_direccion", {"vende": "Vende US$", "compra": "Compra US$"}, "vende",
                           etiqueta="Posición", bloque=True),
                ui.input_switch("fwd_a_mercado", "Pactado al precio justo de hoy", True),
                ui.panel_conditional("!input.fwd_a_mercado",
                                     ui.input_numeric("fwd_precio", "Precio pactado, pesos por dólar", 950.0, step=0.5)),
                clase="mm-supuestos"),
        ui.div(
            ui.output_ui("fwd_kpis"),
            ui.layout_columns(
                tarjeta("Precio forward por plazo", ui.output_ui("fwd_grafico"),
                        sub="Paridad cubierta de tasas con la curva swap en pesos y la del Tesoro de EE.UU.",
                        clave="paridad"),
                tarjeta("Qué significa", ui.output_ui("fwd_explicacion"),
                        ui.HTML('<div class="mm-formula">Forward = Spot × DF<sub>USD</sub>(t) / DF<sub>CLP</sub>(t)</div>'),
                        clave="forward_usd"),
                col_widths=(7, 5)),
        ),
        col_widths=(3, 9),
    ),
)

pestaña_calculadora = ui.nav_panel(
    "Calculadora",
    encabezado("Calculadora de instrumentos", ui.output_text("sub_calculadora", inline=True)),
    ui.div(ui.navset_pill(calc_bono, calc_swap, calc_forward, id="calculadora"), class_="mm-navset mm-seccion"),
    value="calculadora",
)


# --- Guía -------------------------------------------------------------------------------------------


def paso(numero: int, titulo: str, texto: str):
    return ui.div(ui.span(str(numero), class_="mm-paso-n"), ui.h3(titulo), ui.p(texto), class_="mm-paso")


def glosario_html() -> str:
    grupos = []
    for categoria in textos.CATEGORIAS:
        terminos = "".join(
            f"<article class='mm-termino'><h4>{escape(t.nombre)}</h4><p class='mm-corto'>{escape(t.corto)}</p>"
            f"<p class='mm-largo'>{escape(t.largo)}</p></article>"
            for t in textos.GLOSARIO.values() if t.categoria == categoria)
        grupos.append(f"<section class='mm-glosario-grupo'><h3>{escape(categoria)}</h3>"
                      f"<div class='mm-glosario'>{terminos}</div></section>")
    return "".join(grupos)


CONSEJOS = [
    ("Fecha", "Arriba a la derecha eliges el día. Todo el monitor se recalcula con los datos de cierre de esa fecha, "
              "desde 2008: sirve para revisar episodios pasados."),
    ("Gráficos", "Pasa el cursor para ver los valores. Arrastra sobre un gráfico para hacer zoom y usa los botones "
                 "1M a Todo para cambiar el rango."),
    ("Descargas", "El menú de cada gráfico muestra la tabla de datos, la descarga en CSV o Excel y la imagen en PNG o "
                  "SVG. Las tablas también se descargan en CSV."),
    ("Términos", "El ícono <b>i</b> junto a cada título explica el concepto. El glosario de abajo tiene la "
                 "definición completa."),
    ("Modo oscuro", "El interruptor de la barra superior cambia entre modo claro y oscuro."),
]

pestaña_guia = ui.nav_panel(
    "Guía",
    encabezado("Guía y glosario", "Cómo usar el monitor y qué significa cada término, con ejemplos del mercado chileno."),
    ui.div(
        paso(1, "Elige la fecha", "Por defecto, el último cierre disponible. Puedes volver a cualquier día desde 2008."),
        paso(2, "Revisa el resumen", "Lectura del día, mayores movimientos y la tabla de cambios a cinco horizontes."),
        paso(3, "Analiza expectativas", "Curvas cero, TPM implícita en los swaps y la inflación que descuenta el mercado."),
        paso(4, "Calcula", "Valoriza bonos, swaps cámara y forwards de dólar con las curvas del día, y prueba escenarios."),
        class_="mm-pasos",
    ),
    ui.layout_columns(
        tarjeta("Consejos de uso", lista(CONSEJOS)),
        tarjeta("Fuentes y métodos", ui.div(ui.markdown(f"""
**Banco Central de Chile, Base de Datos Estadísticos.** TPM, tasa interbancaria, swaps promedio cámara en pesos y en UF,
tasas de bonos del Banco Central y la Tesorería, UF, dólar observado, euro, cobre, petróleo y la Encuesta de Operadores
Financieros.

**FRED, Reserva Federal de St. Louis.** Rendimientos del Tesoro de EE.UU.

**Métodos.** Las curvas, la calculadora, la TPM implícita y la compensación inflacionaria usan el paquete `cuantbanca`,
con pruebas contra QuantLib, el Banco Central y la Reserva Federal. La metodología está en
[finanzas-cuantitativas-banca]({REPO_METODOS}).

**Actualización.** Datos de cierre hasta el {ULTIMA:%d-%m-%Y}, actualizados el {METADATOS['actualizado'][:10]}.
"""), class_="mm-texto")),
        col_widths=(5, 7),
    ),
    ui.div(tarjeta(
        "Glosario",
        ui.HTML('<input type="search" class="mm-buscador" placeholder="Busca un término, por ejemplo DV01 o UF" '
                'oninput="MM.filtrarGlosario(this.value)" aria-label="Buscar en el glosario">'),
        ui.HTML(glosario_html()),
        ui.div("No hay términos que coincidan con la búsqueda.", id="glosario-vacio", class_="mm-vacio", hidden=True),
    ), class_="mm-seccion"),
    ui.div(tarjeta("Aviso y licencias", ui.div(ui.markdown("""
Información con fines educativos y de análisis, con datos de cierre. **No es una recomendación de inversión ni una
cotización.** Los precios forward y la TPM implícita son referencias teóricas: no incluyen la base entre monedas, los
márgenes de compra y venta ni los premios por plazo.

El código es de licencia MIT. Los datos pertenecen a sus fuentes. Los gráficos usan [Highcharts](https://www.highcharts.com),
gratuito para uso personal, educativo y sin fines de lucro; un uso comercial requiere una licencia de Highsoft.
"""), class_="mm-texto")), class_="mm-seccion"),
    value="guia",
)


app_ui = ui.page_navbar(
    pestaña_resumen,
    pestaña_curvas,
    pestaña_tpm,
    pestaña_inflacion,
    pestaña_calculadora,
    pestaña_guia,
    ui.nav_spacer(),
    ui.nav_control(ui.div(ui.span("Datos al", class_="mm-fecha-etiqueta"),
                          ui.input_date("fecha", None, value=ULTIMA, min=PRIMERA, max=ULTIMA, format="dd-mm-yyyy",
                                        language="es", weekstart=1),
                          class_="mm-fecha")),
    ui.nav_control(ui.input_dark_mode(id="modo")),
    id="pagina",
    title=MARCA,
    window_title="Monitor de mercado Chile",
    header=ui.TagList(CABEZA, ui.output_ui("cinta")),
    footer=ui.div(ui.span(f"Datos de cierre hasta el {ULTIMA:%d-%m-%Y}."),
                  ui.span("Fuentes: Banco Central de Chile y FRED."),
                  ui.span("Gráficos: Highcharts."),
                  ui.span("No es asesoría financiera."), class_="mm-pie"),
    lang="es",
    fillable=False,
)


# --- Lógica ---------------------------------------------------------------------------------------------


def server(input, output, session):
    colores = {"tasas": {}, "precios": {}}

    def colores_estables(grupo: str, seleccion: list[str]) -> dict[str, str]:
        """Cada serie conserva su color mientras siga elegida: quitar una no repinta las demás."""
        previos = colores[grupo]
        asignados = {c: k for c, k in previos.items() if c in seleccion}
        for c in seleccion:
            if c not in asignados:
                libres = [k for k in range(8) if k not in asignados.values()]
                asignados[c] = libres[0] if libres else 7
        colores[grupo] = asignados
        return {c: hc.PALETA[k] for c, k in asignados.items()}

    @reactive.calc
    def fecha() -> pd.Timestamp:
        req(input.fecha())
        dias = PANEL.index[PANEL.index <= pd.Timestamp(input.fecha())]
        req(len(dias) > 0)
        return dias[-1]

    @reactive.calc
    def tabla() -> pd.DataFrame:
        return resumen.movimientos(PANEL, fecha())

    @render.ui
    def cinta():
        return ui.HTML(vistas.cinta(tabla()))

    # Resumen ------------------------------------------------------------------------------------------

    @render.text
    def titulo_resumen():
        return f"Mercado al {fecha_larga(fecha())}"

    @render.ui
    def aviso_fecha():
        elegida = pd.Timestamp(input.fecha())
        if elegida.normalize() != fecha():
            return ui.span(f"No hay datos el {fecha_larga(elegida)}: se muestra el día hábil anterior.",
                           class_="mm-aviso-fecha")
        return None

    @render.ui
    def kpis_resumen():
        t = tabla().set_index("columna")
        h = input.horizonte()
        desde = fecha() - pd.DateOffset(months=3)
        tarjetas = []
        for columna, (etiqueta, prefijo, clave) in INDICADORES.items():
            if columna not in t.index:
                continue
            fila = t.loc[columna]
            sufijo = "%" if fila["unidad"] == "tasa" else ""
            spark = hc.grafico(hc.sparkline(PANEL[columna].loc[desde:fecha()], etiqueta, sufijo), alto=46)
            tarjetas.append(kpi(etiqueta, valor_con_prefijo(fila["último"], fila["unidad"], prefijo),
                                vistas.delta(fila[h], fila["unidad"]), textos.FRASE_HORIZONTE[h], clave, spark))
        return ui.div(*tarjetas, class_="mm-kpis")

    @render.ui
    def lectura_resumen():
        return lista(textos.lectura_resumen(tabla(), input.horizonte(), analisis.ultimo_cambio(PANEL["tpm"], fecha())))

    @render.text
    def sub_movimientos():
        return f"Las diez tasas que más cambiaron {textos.FRASE_HORIZONTE[input.horizonte()]}, en puntos base"

    @render.ui
    def grafico_movimientos():
        h = input.horizonte()
        t = tabla()
        tasas = t[(t["unidad"] == "tasa") & ~t["desactualizado"] & (t["grupo"] != "Encuesta de Operadores Financieros")]
        tasas = tasas.dropna(subset=[h])
        if tasas.empty:
            return vacio_msg("No hay cambios para ese horizonte.")
        mayores = tasas.loc[tasas[h].abs().sort_values(ascending=False).index[:10]].sort_values(h, ascending=False)
        opciones = hc.barras_cambio(mayores["serie"].tolist(), mayores[h].tolist())
        return hc.grafico(opciones, alto=40 + 30 * len(mayores))

    @render.ui
    def grafico_tasas():
        columnas = list(input.series_tasas())
        if not columnas:
            return vacio_msg("Elige al menos una serie.")
        paleta = colores_estables("tasas", columnas)
        datos = PANEL.loc[: fecha(), columnas]
        series = []
        for c in columnas:
            serie = {"name": POR_COLUMNA[c].nombre, "data": hc.puntos(datos[c], 3), "color": paleta[c]}
            if c in ESCALONADAS:
                serie["step"] = "left"
            series.append(serie)
        return hc.grafico(hc.historia(series, sufijo="%", decimales=2, rango="1A"), alto=420, tipo="stock")

    @render.ui
    def grafico_precios():
        columnas = list(input.series_precios())
        if not columnas:
            return vacio_msg("Elige al menos una serie.")
        paleta = colores_estables("precios", columnas)
        datos = PANEL.loc[: fecha(), columnas]
        series = [{"name": POR_COLUMNA[c].nombre, "data": hc.puntos(datos[c], 4), "color": paleta[c]} for c in columnas]
        comparar = len(columnas) > 1
        decimales_eje = 2 if datos[columnas[0]].max() < 20 else 0
        eje = None if comparar else {"labels": {"format": "{value:,.%df}" % decimales_eje}}
        return hc.grafico(hc.historia(series, sufijo="", decimales=2, rango="1A", comparar=comparar, eje=eje),
                          alto=420, tipo="stock")

    @render.ui
    def tabla_movimientos():
        return ui.HTML(vistas.tabla_movimientos(tabla(), PANEL, fecha(), input.horizonte(),
                                                GRUPOS_FILTRO[input.grupo_tabla()]))

    @render.download_button(filename=lambda: f"movimientos_{fecha():%Y%m%d}.csv")
    def descargar_movimientos():
        datos = tabla().drop(columns=["columna", "desactualizado"])
        yield datos.to_csv(index=False, sep=";", decimal=",")

    # Curvas -------------------------------------------------------------------------------------------

    @reactive.calc
    def datos_curvas() -> list[dict]:
        nombre, metodo = input.curva(), input.metodo()
        fechas = [fecha()]
        objetivo = analisis.fecha_comparacion(fecha(), input.comparar())
        if objetivo is not None:
            fechas.append(objetivo)
        resultado = []
        for f in fechas:
            try:
                efectiva, cotizaciones = MERCADO.cotizaciones(nombre, f)
            except ValueError:
                continue
            if resultado and efectiva == resultado[0]["fecha"]:
                continue
            resultado.append({"fecha": efectiva, "curva": MERCADO.curva(nombre, efectiva, metodo),
                              "cotizaciones": cotizaciones, "tabla": MERCADO.tabla_curva(nombre, efectiva, metodo)})
        return resultado

    def plazos_curva(datos: list[dict]) -> np.ndarray:
        return np.round(np.linspace(0.02, datos[0]["curva"].tiempos[-1], 240), 4)

    @render.text
    def titulo_curva():
        datos = datos_curvas()
        cuando = f" al {fecha_corta(datos[0]['fecha'])}" if datos else ""
        return f"{input.curva()}{cuando}"

    @render.ui
    def grafico_curva():
        datos = datos_curvas()
        if not datos:
            return vacio_msg("No hay cotizaciones completas para esa fecha.")
        plazos = plazos_curva(datos)
        series = []
        for i, d in enumerate(datos):
            color, etiqueta = hc.PALETA[i], fecha_corta(d["fecha"])
            cero = 100 * np.expm1(d["curva"].cero(plazos))
            series.append({"name": etiqueta, "id": f"c{i}", "color": color, "dashStyle": "Solid" if i == 0 else "ShortDash",
                           "data": np.column_stack([plazos, cero]).round(4).tolist()})
            series.append({
                "type": "scatter", "name": f"Cotizaciones {etiqueta}", "linkedTo": f"c{i}", "color": color,
                "marker": {"radius": 4.5, "lineWidth": 2, "lineColor": color if i else "@superficie",
                           "fillColor": "@superficie" if i else color},
                "data": [{"x": float(t), "y": float(c), "name": n}
                         for t, c, n in zip(d["curva"].tiempos, d["cotizaciones"], d["cotizaciones"].index)],
                "tooltip": {"pointFormat": hc.fila_tooltip("{point.y:.3f}%", "Cotización {point.name}, " + etiqueta)},
            })
        opciones = {
            "chart": {"type": "line", "zooming": {"type": "x"}},
            "xAxis": {"title": {"text": "Plazo, años"}, "min": 0, "crosshair": True},
            "yAxis": {"labels": {"format": "{value:.2f}%"}},
            "tooltip": {"headerFormat": '<div class="mm-tt-titulo">Plazo: {point.key:.2f} años</div>',
                        "valueDecimals": 3, "valueSuffix": "%"},
            "series": series,
        }
        return hc.grafico(opciones, alto=360)

    @render.text
    def sub_cambio_nodos():
        datos = datos_curvas()
        if len(datos) < 2:
            return "Elige una fecha de comparación"
        return f"Cotización del {fecha_corta(datos[0]['fecha'])} menos la del {fecha_corta(datos[1]['fecha'])}, en pb"

    @render.ui
    def grafico_cambio_nodos():
        datos = datos_curvas()
        if len(datos) < 2:
            return vacio_msg("Elige una fecha de comparación para ver cuánto cambió cada nodo.")
        diferencia = 100 * (datos[0]["cotizaciones"] - datos[1]["cotizaciones"])
        opciones = hc.barras_cambio(list(diferencia.index), diferencia.tolist(), horizontal=False)
        return hc.grafico(opciones, alto=360)

    @render.ui
    def grafico_forward():
        datos = datos_curvas()
        if not datos:
            return vacio_msg("No hay cotizaciones completas para esa fecha.")
        plazos = plazos_curva(datos)
        series = [{"name": fecha_corta(d["fecha"]), "color": hc.PALETA[i], "dashStyle": "Solid" if i == 0 else "ShortDash",
                   "data": np.column_stack([plazos, 100 * d["curva"].forward_instantaneo(plazos)]).round(4).tolist()}
                  for i, d in enumerate(datos)]
        opciones = {
            "chart": {"type": "line", "zooming": {"type": "x"}},
            "xAxis": {"title": {"text": "Plazo, años"}, "min": 0, "crosshair": True},
            "yAxis": {"labels": {"format": "{value:.2f}%"}},
            "tooltip": {"headerFormat": '<div class="mm-tt-titulo">Plazo: {point.key:.2f} años</div>',
                        "valueDecimals": 3, "valueSuffix": "%"},
            "series": series,
        }
        return hc.grafico(opciones, alto=340)

    @render.ui
    def grafico_pendiente():
        serie = analisis.pendiente(PANEL.loc[: fecha()], input.curva())
        if serie.empty:
            return vacio_msg("Sin datos para la pendiente.")
        opciones = hc.historia([{"name": "10 años − 2 años", "type": "area", "data": hc.puntos(serie, 1),
                                 "color": "@sube", "negativeColor": "@baja", "fillColor": "@sube/0.12",
                                 "negativeFillColor": "@baja/0.12", "threshold": 0}],
                               sufijo=" pb", decimales=0, rango="5A", navegador=False,
                               eje={"plotLines": [{"value": 0, "color": "@eje", "width": 1, "zIndex": 3}]})
        return hc.grafico(opciones, alto=340, tipo="stock")

    @render.ui
    def tabla_curva():
        datos = datos_curvas()
        if not datos:
            return vacio_msg("No hay cotizaciones completas para esa fecha.")
        actual = datos[0]["tabla"]
        etiqueta = fecha_corta(datos[0]["fecha"])
        df = pd.DataFrame({"Plazo": actual["plazo"], "Años": actual["años"], f"Cotización {etiqueta}": actual["cotización, %"],
                           "Tasa cero": actual["tasa cero anual, %"], "Factor de descuento": actual["factor de descuento"]})
        porcentaje = lambda x: f"{num(x, 3)}%"  # noqa: E731
        formatos = {"Años": vistas.numero(2), f"Cotización {etiqueta}": porcentaje, "Tasa cero": porcentaje,
                    "Factor de descuento": vistas.numero(5)}
        if len(datos) > 1:
            previa = datos[1]["tabla"].set_index("plazo").reindex(actual["plazo"])
            columna_previa = f"Cotización {fecha_corta(datos[1]['fecha'])}"
            df[columna_previa] = previa["cotización, %"].to_numpy()
            df["Cambio"] = 100 * (actual["cotización, %"].to_numpy() - previa["cotización, %"].to_numpy())
            formatos[columna_previa] = porcentaje
            formatos["Cambio"] = lambda x: vistas.delta(x, "tasa")
        return ui.HTML(vistas.tabla(df, formatos))

    @render.ui
    def lectura_curva():
        datos = datos_curvas()
        if not datos:
            return vacio_msg("No hay cotizaciones completas para esa fecha.")
        plazos = plazos_curva(datos)
        previa = datos[1] if len(datos) > 1 else None
        frases = textos.lectura_curva(input.curva(), datos[0]["cotizaciones"],
                                      previa["cotizaciones"] if previa else None, previa["fecha"] if previa else None,
                                      100 * datos[0]["curva"].forward_instantaneo(plazos))
        return lista(frases)

    @render.download_button(filename=lambda: f"curva_{fecha():%Y%m%d}.csv")
    def descargar_curva():
        filas = []
        for d in datos_curvas():
            plazos = np.round(np.arange(0.25, d["curva"].tiempos[-1] + 1e-9, 0.25), 2)
            filas.append(pd.DataFrame({
                "curva": input.curva(), "fecha": fecha_corta(d["fecha"]), "plazo_anios": plazos,
                "tasa_cero_anual_pct": 100 * np.expm1(d["curva"].cero(plazos)),
                "factor_descuento": d["curva"].factor(plazos),
                "forward_instantanea_pct": 100 * d["curva"].forward_instantaneo(plazos)}))
        yield pd.concat(filas).to_csv(index=False, sep=";", decimal=",")

    # Política monetaria ---------------------------------------------------------------------------------

    @reactive.calc
    def politica() -> dict:
        nombre = "Swap cámara en pesos"
        efectiva = MERCADO.fecha_completa(nombre, fecha())
        try:
            antes = MERCADO.fecha_completa(nombre, efectiva - pd.DateOffset(months=1))
            trayectoria_antes = analisis.trayectoria_implicita(MERCADO.curva(nombre, antes), antes)
        except ValueError:
            antes, trayectoria_antes = None, None
        return {
            "fecha": efectiva, "antes": antes, "trayectoria_antes": trayectoria_antes,
            "trayectoria": analisis.trayectoria_implicita(MERCADO.curva(nombre, efectiva), efectiva),
            "tpm": ultimo_valor("tpm", fecha()),
            "cambio": analisis.ultimo_cambio(PANEL["tpm"], fecha()),
            "eof_12": ultimo_valor("eof_tpm_12m", fecha()), "eof_24": ultimo_valor("eof_tpm_24m", fecha()),
        }

    @render.ui
    def kpis_tpm():
        p = politica()
        sub = (f"último cambio {con_signo(p['cambio'][1], 0, ' pb')}, el {fecha_corta(p['cambio'][0])}"
               if p["cambio"] else "")
        tarjetas = [kpi("TPM vigente", f"{num(p['tpm'])}%", "", sub, "tpm")]
        for meses in (3, 12, 24):
            tasa = analisis.tasa_en(p["trayectoria"], meses)
            tarjetas.append(kpi(f"Implícita en {meses} meses", f"{num(tasa)}%", delta_pb(100 * (tasa - p["tpm"])),
                                "frente a la TPM", "tpm_implicita"))
        if not vacio(p["eof_12"]):
            tarjetas.append(kpi("Encuesta: en 12 meses", f"{num(p['eof_12'])}%", delta_pb(100 * (p["eof_12"] - p["tpm"])),
                                "frente a la TPM", "eof"))
        return ui.div(*tarjetas, class_="mm-kpis")

    @render.ui
    def grafico_trayectoria():
        p = politica()
        efectiva = p["fecha"]
        historia = PANEL["tpm"].loc[efectiva - pd.DateOffset(years=2): fecha()].dropna()
        fin = p["trayectoria"]["hasta"].iloc[-1]
        series = [
            {"name": "TPM", "data": hc.puntos(historia, 2), "step": "left", "color": "@s1"},
            {"name": "Implícita en swaps", "data": escalones(p["trayectoria"]), "step": "left", "color": "@s2"},
        ]
        if p["trayectoria_antes"] is not None:
            series.append({"name": f"Implícita al {fecha_corta(p['antes'])}", "data": escalones(p["trayectoria_antes"]),
                           "step": "left", "color": "@tinta-3", "dashStyle": "ShortDash", "lineWidth": 1.5})
        encuesta = [{"x": hc.ms([efectiva + pd.DateOffset(months=m)])[0], "y": v, "name": f"en {m} meses"}
                    for m, v in ((12, p["eof_12"]), (24, p["eof_24"])) if not vacio(v)]
        if encuesta:
            series.append({"name": "Encuesta EOF", "type": "scatter", "color": "@s3", "data": encuesta,
                           "marker": {"symbol": "diamond", "radius": 6.5, "lineWidth": 2, "lineColor": "@superficie"},
                           "tooltip": {"pointFormat": hc.fila_tooltip("{point.y:.2f}%", "Encuesta, {point.name}")}})
        opciones = {
            "chart": {"zooming": {"type": "x"}},
            "xAxis": {"type": "datetime", "plotLines": [linea_hoy(efectiva)],
                      "plotBands": [{"from": hc.ms([efectiva])[0], "to": hc.ms([fin])[0], "color": "@relleno/0.5"}]},
            "yAxis": {"labels": {"format": "{value:.2f}%"}},
            "tooltip": {"shared": False, "valueDecimals": 2, "valueSuffix": "%", "xDateFormat": "%e %b %Y"},
            "series": series,
        }
        return hc.grafico(opciones, alto=400)

    @render.ui
    def lectura_tpm():
        p = politica()
        return lista(textos.lectura_tpm(p["tpm"], analisis.tasa_en(p["trayectoria"], 12),
                                        analisis.tasa_en(p["trayectoria"], 24), p["eof_12"], p["eof_24"]))

    @render.ui
    def grafico_historia_tpm():
        datos = PANEL.loc[: fecha(), ["tpm", "spc_2a", "eof_tpm_12m"]]
        series = [{"name": "TPM", "data": hc.puntos(datos["tpm"], 2), "step": "left", "color": "@s1"},
                  {"name": "Swap cámara 2 años", "data": hc.puntos(datos["spc_2a"], 3), "color": "@s2"},
                  {"name": "Encuesta: TPM en 12 meses", "data": hc.puntos(datos["eof_tpm_12m"], 2), "step": "left",
                   "color": "@s3"}]
        return hc.grafico(hc.historia(series, sufijo="%", decimales=2, rango="5A"), alto=420, tipo="stock")

    # Inflación y UF ----------------------------------------------------------------------------------------

    @reactive.calc
    def inflacion() -> dict:
        efectiva = max(MERCADO.fecha_completa("Swap cámara en pesos", fecha()),
                       MERCADO.fecha_completa("Swap cámara en UF", fecha()))
        pesos, real = MERCADO.curva("Swap cámara en pesos", efectiva), MERCADO.curva("Swap cámara en UF", efectiva)
        antes = efectiva - pd.DateOffset(months=1)
        try:
            compensacion_antes = MERCADO.compensacion(antes)
        except ValueError:
            compensacion_antes = None
        uf_hoy = ultimo_valor("uf", efectiva)
        return {"fecha": efectiva, "antes": antes, "compensacion": MERCADO.compensacion(efectiva),
                "compensacion_antes": compensacion_antes, "uf": uf_hoy,
                "proyeccion": analisis.uf_proyectada(pesos, real, efectiva, uf_hoy)}

    @render.ui
    def kpis_inflacion():
        d = inflacion()
        t = tabla().set_index("columna")
        uf_12 = float(d["proyeccion"]["uf"].iloc[12])
        tarjetas = [
            kpi("UF de hoy", f"${num(d['uf'])}", vistas.delta(t.loc["uf", "12 meses"], "precio") if "uf" in t.index else "",
                "en 12 meses", "uf"),
            kpi("UF en 12 meses", f"${num(uf_12)}", vistas.delta(100 * (uf_12 / d["uf"] - 1), "precio"),
                "según los swaps", "uf_forward"),
        ]
        spot = d["compensacion"].set_index("plazo")["spot, %"]
        previa = d["compensacion_antes"].set_index("plazo")["spot, %"] if d["compensacion_antes"] is not None else None
        for plazo in (2, 5, 10):
            cambio_mes = 100 * (spot[plazo] - previa[plazo]) if previa is not None else np.nan
            tarjetas.append(kpi(f"Compensación {plazo} años", f"{num(spot[plazo])}%", delta_pb(cambio_mes, 1), "en el mes",
                                "compensacion"))
        return ui.div(*tarjetas, class_="mm-kpis")

    @render.ui
    def grafico_compensacion():
        d = inflacion()
        c = d["compensacion"]
        series = [
            {"type": "line", "step": "center", "name": "Inflación de cada año (forward)", "color": "@s2",
             "data": c["forward del año, %"].round(3).tolist()},
            {"type": "line", "name": f"Promedio al {fecha_corta(d['fecha'])}", "color": "@s1",
             "marker": {"enabled": True}, "data": c["spot, %"].round(3).tolist()},
        ]
        if d["compensacion_antes"] is not None:
            series.append({"type": "line", "name": f"Promedio al {fecha_corta(d['antes'])}", "color": "@tinta-3",
                           "dashStyle": "ShortDash", "lineWidth": 1.5,
                           "data": d["compensacion_antes"]["spot, %"].round(3).tolist()})
        etiqueta = {"style": {"color": "@tinta-3", "fontSize": "11px"}, "align": "right", "x": -4}
        opciones = {
            "xAxis": {"categories": [f"{p} año" if p == 1 else f"{p} años" for p in c["plazo"]], "crosshair": True},
            "yAxis": {"labels": {"format": "{value:.1f}%"}, "softMin": 1.5, "softMax": 4.5,
                      "plotBands": [{"from": 2, "to": 4, "color": "@relleno/0.55",
                                     "label": {**etiqueta, "text": "Rango de tolerancia", "verticalAlign": "top", "y": 12}}],
                      "plotLines": [{"value": 3, "color": "@tinta-3", "width": 1, "zIndex": 2,
                                     "label": {**etiqueta, "text": "Meta 3%", "align": "left", "x": 4, "y": -5}}]},
            "tooltip": {"valueDecimals": 2, "valueSuffix": "%"},
            "series": series,
        }
        return hc.grafico(opciones, alto=360)

    @render.ui
    def grafico_uf():
        d = inflacion()
        historia = PANEL["uf"].loc[d["fecha"] - pd.DateOffset(years=1): d["fecha"]]
        proyeccion = d["proyeccion"]
        series = [{"name": "UF diaria", "data": hc.puntos(historia, 2), "color": "@s1"},
                  {"name": "UF proyectada por swaps", "color": "@s2", "dashStyle": "ShortDash",
                   "data": [[t, round(v, 2)] for t, v in zip(hc.ms(proyeccion["fecha"]), proyeccion["uf"])]}]
        opciones = {
            "xAxis": {"type": "datetime", "plotLines": [linea_hoy(d["fecha"])]},
            "yAxis": {"labels": {"format": "{value:,.0f}"}},
            "tooltip": {"shared": False, "valueDecimals": 2, "valuePrefix": "$", "xDateFormat": "%e %b %Y"},
            "series": series,
        }
        return hc.grafico(opciones, alto=360)

    @render.ui
    def grafico_compensacion_historia():
        datos = analisis.compensacion_aproximada(PANEL.loc[: fecha()])
        nombres = {"2a": "2 años", "5a": "5 años", "10a": "10 años"}
        series = [{"name": nombres[p], "data": hc.puntos(datos[p], 3)} for p in datos.columns]
        opciones = hc.historia(series, sufijo="%", decimales=2, rango="5A", eje={
            "plotBands": [{"from": 2, "to": 4, "color": "@relleno/0.55"}],
            "plotLines": [{"value": 3, "color": "@tinta-3", "width": 1, "zIndex": 2,
                           "label": {"text": "Meta 3%", "align": "left", "x": 4, "y": -5,
                                     "style": {"color": "@tinta-3", "fontSize": "11px"}}}]})
        return hc.grafico(opciones, alto=420, tipo="stock")

    @render.ui
    def lectura_inflacion():
        d = inflacion()
        return lista(textos.lectura_inflacion(d["compensacion"], d["uf"], float(d["proyeccion"]["uf"].iloc[12])))

    # Calculadora --------------------------------------------------------------------------------------------

    @render.text
    def sub_calculadora():
        return (f"Valoriza con las curvas al {fecha_larga(fecha())}. Cambia la fecha en la barra superior para valorizar "
                "en otro día.")

    @reactive.calc
    def bono() -> dict:
        req(input.bono_vencimiento(), input.bono_cupon() is not None)
        moneda = input.bono_moneda()
        curva_swap = "Swap cámara en pesos" if moneda == "CLP" else "Swap cámara en UF"
        fecha_valor = MERCADO.fecha_completa(curva_swap, fecha()).date()
        vencimiento = input.bono_vencimiento()
        if vencimiento <= fecha_valor:
            return {"error": "El vencimiento debe ser posterior a la fecha de valorización."}
        flujos = calc.flujos_bono(fecha_valor, vencimiento, input.bono_cupon() / 100)
        plazo = (vencimiento - fecha_valor).days / 365
        prefijo = "bcp" if moneda == "CLP" else "btu"
        tasas = {}
        for col in [c for c in PANEL.columns if c.startswith(prefijo + "_")]:
            serie = PANEL[col].loc[: pd.Timestamp(fecha_valor)].dropna()
            if len(serie) and (pd.Timestamp(fecha_valor) - serie.index[-1]).days <= 15:
                tasas[float(col.split("_")[1][:-1])] = serie.iloc[-1] / 100
        tasa_mercado = float(np.interp(plazo, sorted(tasas), [tasas[k] for k in sorted(tasas)])) if tasas else None
        if input.bono_tasa_mercado() and tasa_mercado is not None:
            tir, origen = tasa_mercado, "de mercado, interpolada"
        else:
            req(input.bono_tir() is not None)
            tir, origen = input.bono_tir() / 100, "ingresada"
        curva = MERCADO.curva(curva_swap, fecha_valor)
        return {"fecha": fecha_valor, "flujos": flujos, "tir": tir, "origen": origen,
                "metricas": calc.metricas_bono(flujos, tir), "spread": calc.spread_sobre_curva(flujos, fecha_valor, curva, tir),
                "moneda": moneda}

    @render.ui
    def bono_kpis():
        b = bono()
        if "error" in b:
            return vacio_msg(b["error"])
        m, nominal = b["metricas"], input.bono_nominal() or 0
        unidad = "millones de pesos" if b["moneda"] == "CLP" else "millones de UF"
        return ui.div(
            kpi("Precio por 100", num(m["valor"], 4), "", f"al {fecha_corta(b['fecha'])}"),
            kpi("Tasa", f"{num(100 * b['tir'], 3)}%", "", b["origen"].split(",")[0]),
            kpi("Duración", f"{num(m['duración modificada'], 2)} años", "",
                f"modificada; Macaulay {num(m['duración de Macaulay'], 2)}", "duracion"),
            kpi("Convexidad", num(m["convexidad"], 2), "", "años²", "convexidad"),
            kpi("DV01", num(m["DV01"] * nominal / 100, 3), "", f"{unidad.replace('millones', 'mill.')} por pb", "dv01"),
            kpi("Spread", f"{num(1e4 * b['spread'], 1)} pb", "", "sobre la curva swap", "zspread"),
            class_="mm-kpis mm-compactas")

    @render.ui
    def bono_grafico():
        b = bono()
        if "error" in b:
            return vacio_msg(b["error"])
        m, tir, choque = b["metricas"], b["tir"], (input.bono_shock() or 0) / 1e4
        cambios = np.linspace(-0.03, 0.03, 121)
        tasas = np.round(100 * (tir + cambios), 4)
        exacto = [calc.valor_con_tir(b["flujos"], tir + dy) for dy in cambios]
        duracion = m["valor"] * (1 - m["duración modificada"] * cambios)
        convexidad = duracion + m["valor"] * 0.5 * m["convexidad"] * cambios ** 2
        precio_escenario = calc.valor_con_tir(b["flujos"], tir + choque)

        def pares(y):
            return np.column_stack([tasas, np.round(y, 4)]).tolist()

        opciones = {
            "xAxis": {"title": {"text": "Tasa, %"}, "crosshair": True,
                      "plotLines": [{"value": 100 * (tir + choque), "color": "@eje", "width": 1, "zIndex": 3,
                                     "label": {"text": "Escenario", "rotation": 0, "x": 5, "y": 14,
                                               "style": {"color": "@tinta-3", "fontSize": "11px"}}}]},
            "yAxis": {"labels": {"format": "{value:.0f}"}},
            "tooltip": {"headerFormat": '<div class="mm-tt-titulo">Tasa {point.key:.2f}%</div>', "valueDecimals": 3},
            "series": [
                {"name": "Precio exacto", "data": pares(exacto), "color": "@s1", "lineWidth": 2.5},
                {"name": "Con duración", "data": pares(duracion), "color": "@s2", "dashStyle": "ShortDash"},
                {"name": "Con duración y convexidad", "data": pares(convexidad), "color": "@s3", "dashStyle": "ShortDot"},
                {"type": "scatter", "name": "Hoy y escenario", "color": "@s1",
                 "data": [{"x": round(100 * tir, 4), "y": round(m["valor"], 4), "name": "Hoy"},
                          {"x": round(100 * (tir + choque), 4), "y": round(precio_escenario, 4), "name": "Escenario"}],
                 "marker": {"radius": 5, "lineWidth": 2, "lineColor": "@superficie"},
                 "tooltip": {"pointFormat": hc.fila_tooltip("{point.y:.3f}", "{point.name}")}},
            ],
        }
        return hc.grafico(opciones, alto=360)

    @render.ui
    def bono_escenario():
        b = bono()
        if "error" in b:
            return vacio_msg(b["error"])
        m, tir, choque_pb = b["metricas"], b["tir"], input.bono_shock() or 0
        dy = choque_pb / 1e4
        exacto = 100 * (calc.valor_con_tir(b["flujos"], tir + dy) / m["valor"] - 1)
        duracion = -100 * m["duración modificada"] * dy
        convexidad = duracion + 100 * 0.5 * m["convexidad"] * dy ** 2
        nominal = input.bono_nominal() or 0
        unidad = "millones de pesos" if b["moneda"] == "CLP" else "millones de UF"
        resultado = nominal * m["valor"] / 100 * exacto / 100
        filas = [
            ("Tasa", f"{num(100 * tir, 2)}% → {num(100 * (tir + dy), 2)}%"),
            ("Cambio exacto del precio", con_signo(exacto, 2, "%")),
            ("Estimado con duración", con_signo(duracion, 2, "%")),
            ("Con duración y convexidad", con_signo(convexidad, 2, "%")),
            ("Error de la duración", f"{num(abs(exacto - duracion), 2)} puntos"),
            (f"Resultado en el nominal, {unidad}", con_signo(resultado, 1)),
        ]
        detalle = "".join(f"<dt>{escape(a)}</dt><dd>{b_}</dd>" for a, b_ in filas)
        verbo = "sube" if choque_pb > 0 else "baja"
        texto = (f"Si la tasa {verbo} {num(abs(choque_pb), 0)} pb, la duración anticipa el cambio con una recta. "
                 "La convexidad corrige la curvatura: por eso la línea verde queda casi sobre el precio exacto."
                 if choque_pb else "Mueve el escenario para ver cómo cambia el precio.")
        return ui.TagList(ui.HTML(f"<dl class='mm-escenario'>{detalle}</dl>"), ui.div(texto, class_="mm-nota"))

    @render.ui
    def bono_flujos():
        b = bono()
        if "error" in b:
            return vacio_msg(b["error"])
        df = b["flujos"].copy()
        df["valor presente"] = df["flujo"] / (1 + b["tir"]) ** df["años"]
        df["fecha"] = pd.to_datetime(df["fecha"]).dt.strftime("%d-%m-%Y")
        df.columns = ["Fecha", "Años", "Flujo", "Valor presente"]
        return ui.div(ui.HTML(vistas.tabla(df, {"Años": vistas.numero(3), "Flujo": vistas.numero(3),
                                                "Valor presente": vistas.numero(3)})), class_="mm-tabla-alta")

    @reactive.effect
    @reactive.event(input.swap_curva)
    def _plazos_swap():
        plazos = PLAZOS_SWAP[input.swap_curva()]
        ui.update_select("swap_plazo", choices=plazos, selected="5a" if "5a" in plazos else plazos[0])
        ui.update_numeric("swap_nocional", value=10_000 if input.swap_curva() == "Swap cámara en pesos" else 250)

    @reactive.calc
    def swap() -> dict:
        req(input.swap_plazo(), input.swap_nocional())
        nombre = input.swap_curva()
        efectiva = MERCADO.fecha_completa(nombre, fecha())
        curva = MERCADO.curva(nombre, efectiva, input.swap_metodo())
        conversion = 1.0 if nombre == "Swap cámara en pesos" else ultimo_valor("uf", efectiva) / 1_000
        tasa = None if input.swap_a_la_par() else (input.swap_tasa() or 0) / 100
        resultado = calc.swap_camara(efectiva.date(), input.swap_plazo(), tasa, input.swap_nocional(), curva,
                                     paga_fija=input.swap_direccion() == "paga", conversion=conversion)
        resultado["por nodo"].index = MERCADO.cotizaciones(nombre, efectiva)[1].index
        return {**resultado, "fecha": efectiva}

    @render.ui
    def swap_kpis():
        s = swap()
        diferencia = 1e4 * (s["tasa pactada"] - s["tasa par"])
        return ui.div(
            kpi("Tasa par", f"{num(100 * s['tasa par'], 4)}%", "", f"al {fecha_corta(s['fecha'])}", "tasa_par"),
            kpi("Tasa pactada", f"{num(100 * s['tasa pactada'], 4)}%", delta_pb(diferencia, 1), "frente a la par"),
            kpi("Valor de la posición", num(s["valor"], 1), "", "millones de pesos"),
            kpi("DV01", num(s["DV01"], 2), "", "millones por pb paralelo", "dv01"),
            class_="mm-kpis")

    @render.ui
    def swap_grafico():
        s = swap()
        sensibilidad = s["por nodo"]
        opciones = hc.barras_cambio(list(sensibilidad.index), sensibilidad.tolist(), horizontal=False, formato="fn:num2",
                                    unidad="", decimales=3, nombre="Millones por pb")
        opciones["yAxis"]["labels"] = {"format": "{value:,.1f}"}
        return hc.grafico(opciones, alto=340)

    @render.ui
    def swap_explicacion():
        s = swap()
        paga = input.swap_direccion() == "paga"
        moneda = "pesos" if input.swap_curva() == "Swap cámara en pesos" else "UF"
        unidad_nocional = "millones de pesos" if moneda == "pesos" else "miles de UF"
        diferencia = 1e4 * (s["tasa pactada"] - s["tasa par"])
        nodo = s["por nodo"].abs().idxmax()
        posicion = ("Pagas la tasa fija y recibes la cámara: ganas si las tasas suben, como quien está corto en un bono."
                    if paga else "Recibes la tasa fija y pagas la cámara: ganas si las tasas bajan, como quien compra un bono.")
        frente_par = ("Pactaste justo a la tasa par, así que la posición vale cero." if abs(diferencia) < 0.05 else
                      f"Pactaste {num(abs(diferencia), 1)} pb {'sobre' if diferencia > 0 else 'bajo'} la par de hoy: "
                      f"la posición vale <b>{con_signo(s['valor'], 1)} millones</b>.")
        frases = [
            ("Posición", f"Swap en {moneda} a {s['flujos'].shape[0]} pagos, sobre {num(input.swap_nocional(), 0)} "
                         f"{unidad_nocional}. {posicion}"),
            ("Valor", frente_par),
            ("Riesgo", f"Si toda la curva sube 1 pb, la posición cambia <b>{con_signo(s['DV01'], 2)} millones</b>. "
                       f"El riesgo se concentra en el nodo <b>{nodo}</b>, donde vence el swap."),
        ]
        return lista(frases)

    @render.ui
    def swap_flujos():
        df = swap()["flujos"].copy()
        df["fecha de pago"] = pd.to_datetime(df["fecha de pago"]).dt.strftime("%d-%m-%Y")
        df.columns = ["Fecha de pago", "Días", "Devengo act/360", "Interés fijo", "Factor de descuento"]
        return ui.div(ui.HTML(vistas.tabla(df, {"Días": vistas.numero(0), "Devengo act/360": vistas.numero(4),
                                                "Interés fijo": vistas.numero(2), "Factor de descuento": vistas.numero(5)})),
                      class_="mm-tabla-alta")

    @reactive.calc
    def mercado_forward() -> dict:
        efectiva = max(MERCADO.fecha_completa("Swap cámara en pesos", fecha()),
                       MERCADO.fecha_completa("Tesoro de EE.UU.", fecha()))
        return {"fecha": efectiva, "pesos": MERCADO.curva("Swap cámara en pesos", efectiva),
                "dolar": MERCADO.curva("Tesoro de EE.UU.", efectiva), "spot": ultimo_valor("dolar", efectiva)}

    @reactive.calc
    def forward() -> dict:
        m = mercado_forward()
        req(input.fwd_meses(), input.fwd_nocional())
        precio = None if input.fwd_a_mercado() else input.fwd_precio()
        return calc.forward_dolar(m["fecha"].date(), input.fwd_meses(), m["pesos"], m["dolar"], m["spot"],
                                  input.fwd_nocional(), precio, vende=input.fwd_direccion() == "vende")

    @render.ui
    def fwd_kpis():
        f, m = forward(), mercado_forward()
        return ui.div(
            kpi("Dólar spot", f"${num(m['spot'])}", "", f"observado al {fecha_corta(m['fecha'])}", "dolar_obs"),
            kpi("Precio forward", f"${num(f['precio forward'])}", "", f"vence el {fecha_corta(f['vencimiento'])}",
                "forward_usd"),
            kpi("Puntos forward", con_signo(f["puntos forward"], 2), "", "pesos sobre el spot"),
            kpi("Valor del contrato", num(f["valor"], 1), "", "millones de pesos"),
            kpi("Delta", num(f["delta por peso de dólar"], 2), "", "millones por $1 de dólar"),
            class_="mm-kpis mm-compactas")

    @render.ui
    def fwd_grafico():
        m = mercado_forward()
        meses = list(range(1, 25))
        precios = [calc.forward_dolar(m["fecha"].date(), k, m["pesos"], m["dolar"], m["spot"], 1)["precio forward"]
                   for k in meses]
        elegido = input.fwd_meses() or 3
        opciones = {
            "xAxis": {"title": {"text": "Plazo, meses"}, "crosshair": True, "tickInterval": 3},
            "yAxis": {"labels": {"format": "{value:,.0f}"},
                      "plotLines": [{"value": m["spot"], "color": "@tinta-3", "width": 1, "zIndex": 2,
                                     "label": {"text": f"Spot ${num(m['spot'])}", "align": "left", "x": 4, "y": -5,
                                               "style": {"color": "@tinta-3", "fontSize": "11px"}}}]},
            "tooltip": {"headerFormat": '<div class="mm-tt-titulo">{point.key} meses</div>', "valueDecimals": 2,
                        "valuePrefix": "$"},
            "legend": {"enabled": False},
            "series": [{"name": "Precio forward", "color": "@s1", "marker": {"enabled": True, "radius": 3},
                        "data": [{"x": k, "y": round(p, 4), **({"marker": {"radius": 6, "fillColor": "@s2"}}
                                                               if k == elegido else {})}
                                 for k, p in zip(meses, precios)]}],
        }
        return hc.grafico(opciones, alto=340)

    @render.ui
    def fwd_explicacion():
        f, m = forward(), mercado_forward()
        vende = input.fwd_direccion() == "vende"
        tasa_pesos, tasa_dolar = f["tasa en pesos, base 360, %"], f["tasa en dólares, base 360, %"]
        frases = [
            ("Precio justo", f"Spot <b>${num(m['spot'])}</b> × factor en dólares / factor en pesos = <b>${num(f['precio forward'])}</b> "
                             f"a {f['días']} días."),
            ("Puntos forward", f"Son <b>{con_signo(f['puntos forward'], 2)} pesos</b> porque la tasa en pesos "
                               f"({num(tasa_pesos)}%) está {'sobre' if tasa_pesos > tasa_dolar else 'bajo'} la de dólares "
                               f"({num(tasa_dolar)}%): el forward compensa ese diferencial."),
            ("Riesgo", f"{'Vendes' if vende else 'Compras'} dólares a plazo: si el dólar sube $1, la posición cambia "
                       f"<b>{con_signo(f['delta por peso de dólar'], 2)} millones</b>. Un alza de 1 pb en la curva en "
                       f"pesos la mueve {con_signo(f['DV01 pesos'], 3)} millones."),
        ]
        return lista(frases)


app = App(app_ui, server, static_assets={"/estatico": RAIZ / "www"})
