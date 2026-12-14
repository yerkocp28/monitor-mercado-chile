"""Textos didácticos: glosario y lecturas automáticas de los datos.

El glosario alimenta las ayudas en línea (versión corta) y la guía (versión
larga). Las lecturas convierten los números del día en frases: qué se movió,
cuánto y qué significa.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from monitor.formato import cambio, con_signo, fecha_corta, fecha_larga, num, vacio


@dataclass(frozen=True)
class Termino:
    nombre: str
    categoria: str
    corto: str
    largo: str


CATEGORIAS = ["Política monetaria", "Curvas de tasas", "Inflación y UF", "Instrumentos y riesgo",
              "Monedas y mercados externos"]

GLOSARIO: dict[str, Termino] = {
    "tpm": Termino(
        "TPM", "Política monetaria",
        "Tasa de política monetaria: la tasa a un día que fija el Banco Central de Chile.",
        "Es la meta del Banco Central para la tasa interbancaria a un día. El Consejo la revisa en sus ocho "
        "Reuniones de Política Monetaria del año, y desde ella se ordenan todas las tasas cortas en pesos."),
    "tib": Termino(
        "Tasa interbancaria", "Política monetaria",
        "Tasa a la que los bancos se prestan pesos a un día. Se mantiene muy cerca de la TPM.",
        "Su acumulación diaria forma el índice cámara promedio (ICP), que define cuánto paga la pata variable de "
        "un swap cámara."),
    "tpm_implicita": Termino(
        "TPM implícita", "Política monetaria",
        "TPM que descuentan los swaps cámara para cada mes futuro.",
        "Es la tasa forward a un mes de la curva swap en pesos, en base act/360, comparable con la TPM. Incluye "
        "un premio por plazo, así que suele quedar algo sobre la expectativa pura, y más a mayor plazo."),
    "eof": Termino(
        "Encuesta de Operadores Financieros", "Política monetaria",
        "Encuesta del Banco Central a operadores de mesas de dinero sobre la TPM, la inflación y el dólar esperados.",
        "Se publica dos veces al mes. Sirve para contrastar las expectativas que declaran los operadores con las "
        "que descuentan los precios de mercado."),
    "pb": Termino(
        "Punto base", "Curvas de tasas",
        "Una centésima de punto porcentual: 0,01%.",
        "Si una tasa pasa de 5,00% a 5,25%, subió 25 puntos base. Los cambios de tasas se miden así para evitar la "
        "confusión entre «subió 5%» y «subió 5 puntos porcentuales»."),
    "spc": Termino(
        "Swap promedio cámara", "Curvas de tasas",
        "Intercambio de una tasa fija por la tasa interbancaria acumulada. Su tasa fija es la referencia en pesos.",
        "Una parte paga una tasa fija y la otra el promedio de la tasa interbancaria durante el plazo. Se cotiza "
        "de 90 días a 20 años, con un solo pago hasta 18 meses y pagos semestrales después, en base act/360."),
    "spc_uf": Termino(
        "Swap cámara en UF", "Curvas de tasas",
        "Swap cámara cuya pata fija está en UF: su tasa es una tasa real, por sobre la inflación.",
        "Intercambia una tasa fija en UF por la tasa interbancaria en pesos. Como la pata fija se reajusta con la "
        "UF, su tasa mide el rendimiento real y, junto con la curva en pesos, la inflación que descuenta el mercado."),
    "tasa_cero": Termino(
        "Tasa cero", "Curvas de tasas",
        "Tasa de un solo pago a un plazo, sin cupones intermedios. Es la que sirve para descontar flujos.",
        "Se obtiene de las tasas swap con bootstrapping. La tasa swap promedia las tasas cero de todos sus pagos, "
        "por eso ambas difieren cuando la curva tiene pendiente."),
    "factor": Termino(
        "Factor de descuento", "Curvas de tasas",
        "Valor hoy de 1 peso que se paga en una fecha futura.",
        "Con una tasa cero anual r a t años, el factor es 1/(1 + r)^t. Multiplicar cada flujo por su factor da su "
        "valor presente; sumarlos da el precio del instrumento."),
    "forward": Termino(
        "Tasa forward", "Curvas de tasas",
        "Tasa que se puede asegurar hoy para un período futuro. Está implícita en la curva.",
        "Entre t1 y t2 sale de los factores de descuento: (DF(t1)/DF(t2) − 1)/(t2 − t1). La forward instantánea es "
        "el límite para un período muy corto y muestra cómo el mercado reparte las tasas en el tiempo."),
    "bootstrapping": Termino(
        "Bootstrapping", "Curvas de tasas",
        "Método que construye la curva cero nodo por nodo, para que reproduzca exactamente cada cotización.",
        "Se parte por el plazo más corto y, con los nodos ya conocidos, se despeja el factor de descuento del "
        "siguiente. Este monitor usa las convenciones del swap cámara y coincide con QuantLib."),
    "interpolacion": Termino(
        "Interpolación", "Curvas de tasas",
        "Cómo se completa la curva entre los nodos con cotización.",
        "Lineal en tasas cero es la más simple. Log-lineal en factores deja la forward constante entre nodos y es "
        "la más usada en mesas. La spline cúbica es más suave, pero puede oscilar entre nodos lejanos."),
    "pendiente": Termino(
        "Pendiente de la curva", "Curvas de tasas",
        "Diferencia entre una tasa larga y una corta, por ejemplo 10 años menos 2 años.",
        "Positiva es lo normal: se exige más tasa por prestar a más plazo. Negativa, o curva invertida, suele "
        "anticipar tasas cortas más bajas en el futuro, por ejemplo recortes de la TPM."),
    "uf": Termino(
        "UF", "Inflación y UF",
        "Unidad de Fomento: unidad de cuenta que se reajusta cada día con la inflación del mes anterior.",
        "Entre el día 10 de un mes y el 9 del siguiente, la UF avanza día a día hasta acumular la variación del IPC "
        "del mes anterior. Por eso su valor se conoce con hasta un mes de anticipación."),
    "compensacion": Termino(
        "Compensación inflacionaria", "Inflación y UF",
        "Inflación anual que iguala invertir en pesos y en UF a un mismo plazo.",
        "Se calcula como (1 + tasa en pesos)/(1 + tasa en UF) − 1. Mezcla la inflación esperada con premios por "
        "riesgo inflacionario y liquidez, así que es una referencia y no una expectativa pura."),
    "meta": Termino(
        "Meta de inflación", "Inflación y UF",
        "El Banco Central busca una inflación de 3% anual, con un rango de tolerancia de 2% a 4%.",
        "La meta se mide en un horizonte de dos años. Una compensación lejos de 3% indica que el mercado duda de "
        "que la inflación vuelva a la meta, o que cambiaron los premios por riesgo."),
    "uf_forward": Termino(
        "UF proyectada", "Inflación y UF",
        "UF que se puede pactar hoy para una fecha futura, según los swaps.",
        "Es la UF de hoy por el factor de descuento en UF dividido por el factor en pesos: equivale a reajustar la "
        "UF con la compensación inflacionaria de cada plazo."),
    "bonos": Termino(
        "BCP, BTP, BCU y BTU", "Instrumentos y riesgo",
        "Bonos del Banco Central (BC) y de la Tesorería (BT), en pesos (P) o en UF (U).",
        "Son la referencia de deuda soberana local. El monitor muestra sus tasas de mercado secundario a 2, 5, "
        "10, 20 y 30 años, según el plazo disponible."),
    "duracion": Termino(
        "Duración", "Instrumentos y riesgo",
        "Cuánto cae, en porcentaje, el precio de un bono si su tasa sube un punto porcentual.",
        "La de Macaulay es el plazo promedio de los flujos, ponderado por su valor presente. La modificada es la de "
        "Macaulay dividida por (1 + tasa) y da el cambio porcentual del precio por cada punto de tasa."),
    "convexidad": Termino(
        "Convexidad", "Instrumentos y riesgo",
        "Curvatura de la relación entre precio y tasa. Corrige la aproximación de la duración.",
        "La duración aproxima el precio con una recta. En un bono sin opciones el precio sube más de lo que predice "
        "la duración cuando la tasa baja, y cae menos cuando sube: esa diferencia es la convexidad."),
    "dv01": Termino(
        "DV01", "Instrumentos y riesgo",
        "Cambio de valor, en dinero, si las tasas suben un punto base.",
        "Es la medida de riesgo de tasa más usada en mesas. En un bono es precio × duración modificada × 0,0001 × "
        "nominal, y se informa en positivo como la pérdida ante un alza."),
    "zspread": Termino(
        "Spread sobre swap", "Instrumentos y riesgo",
        "Diferencia constante sobre la curva swap que reproduce el precio de un bono.",
        "Si es positivo, el bono rinde más que la curva swap del mismo plazo. Aquí se calcula como un z-spread "
        "continuo sobre la curva cero."),
    "tasa_par": Termino(
        "Tasa par", "Instrumentos y riesgo",
        "Tasa fija con la que un swap nuevo vale cero. Es la que se cotiza en el mercado.",
        "Un swap pactado sobre la par favorece a quien recibe la tasa fija; uno pactado bajo la par favorece a "
        "quien la paga."),
    "kr01": Termino(
        "Sensibilidad por nodo", "Instrumentos y riesgo",
        "DV01 separado por nodo de la curva: muestra en qué plazos está el riesgo de tasa.",
        "Se mueve un nodo a la vez en un punto base y se revaloriza. La suma de los nodos es aproximadamente el "
        "DV01 paralelo."),
    "dolar_obs": Termino(
        "Dólar observado", "Monedas y mercados externos",
        "Tipo de cambio que publica el Banco Central cada día hábil, con las operaciones del día anterior.",
        "Es la referencia para contratos y estados financieros en Chile. Se calcula con las compras y ventas del "
        "día hábil anterior en el mercado cambiario formal."),
    "forward_usd": Termino(
        "Forward de dólar", "Monedas y mercados externos",
        "Contrato para comprar o vender dólares en una fecha futura, a un precio fijado hoy.",
        "Su precio justo sale de la paridad cubierta de tasas: spot × factor en dólares / factor en pesos. Los "
        "puntos forward son la diferencia con el spot y son positivos cuando la tasa en pesos supera la de dólares."),
    "paridad": Termino(
        "Paridad cubierta de tasas", "Monedas y mercados externos",
        "Relación de no arbitraje entre el dólar spot, el forward y las tasas de ambas monedas.",
        "Si no se cumpliera, se podría ganar sin riesgo endeudándose en una moneda, invirtiendo en la otra y "
        "cerrando el tipo de cambio con un forward. En la práctica hay una base entre monedas que aquí no se incluye."),
    "tesoro": Termino(
        "Bonos del Tesoro de EE.UU.", "Monedas y mercados externos",
        "Rendimientos de los bonos del gobierno de EE.UU. a plazo constante, de 1 mes a 30 años.",
        "Son la tasa libre de riesgo en dólares y mueven las tasas de todo el mundo. Vienen de la Reserva Federal "
        "a través de FRED."),
    "cobre": Termino(
        "Cobre", "Monedas y mercados externos",
        "Precio internacional del cobre en dólares por libra.",
        "Es la principal exportación de Chile: cuando sube, el peso tiende a apreciarse, es decir, el dólar tiende "
        "a bajar."),
}


# --- Lecturas automáticas ----------------------------------------------------------------

FRASE_HORIZONTE = {"1 día": "en el día", "1 semana": "en la semana", "1 mes": "en el mes",
                   "En el año": "en lo que va del año", "12 meses": "en 12 meses"}


def _verbo(x, umbral: float, plural: bool = False) -> str:
    if vacio(x) or abs(x) < umbral:
        return "se mantuvieron" if plural else "se mantuvo"
    if x > 0:
        return "subieron" if plural else "subió"
    return "bajaron" if plural else "bajó"


def _forma(cambio_corto: float, cambio_largo: float) -> str:
    diferencia = cambio_largo - cambio_corto
    if vacio(diferencia):
        return ""
    if diferencia > 1:
        return "la curva se empinó"
    if diferencia < -1:
        return "la curva se aplanó"
    return "la pendiente casi no cambió"


def lectura_resumen(tabla: pd.DataFrame, horizonte: str, cambio_tpm: tuple | None = None) -> list[tuple[str, str]]:
    """Frases con lo más relevante del período: TPM, curvas, monedas, EE.UU. y el mayor movimiento."""
    t = tabla.set_index("columna")
    t = t[~t["desactualizado"]]
    h = FRASE_HORIZONTE[horizonte]

    def dato(columna):
        return t.loc[columna] if columna in t.index else None

    frases = []
    tpm = dato("tpm")
    if tpm is not None:
        texto = f"La TPM está en <b>{num(tpm['último'])}%</b>"
        if cambio_tpm:
            fecha, pb = cambio_tpm
            tipo = "un alza" if pb > 0 else "un recorte"
            texto += f". Su último movimiento fue {tipo} de {num(abs(pb), 0)} pb, el {fecha_larga(fecha, con_dia=False)}"
        frases.append(("Política monetaria", texto + "."))

    dos, diez = dato("spc_2a"), dato("spc_10a")
    if dos is not None and diez is not None:
        nodos = [c for c in t.index if c.startswith("spc_")]
        promedio = t.loc[nodos, horizonte].mean()
        texto = f"Las tasas swap en pesos {_verbo(promedio, 0.5, plural=True)}"
        if not vacio(promedio) and abs(promedio) >= 0.5:
            texto += f" {num(abs(promedio), 1)} pb en promedio"
        texto += (f" {h}. El swap a 2 años quedó en <b>{num(dos['último'])}%</b> ({cambio(dos[horizonte], 'tasa')}) "
                  f"y el de 10 años en <b>{num(diez['último'])}%</b> ({cambio(diez[horizonte], 'tasa')})")
        forma = _forma(dos[horizonte], diez[horizonte])
        pendiente = 100 * (diez["último"] - dos["último"])
        if pendiente < 0:
            texto += f"; la curva está invertida en {num(abs(pendiente), 0)} pb"
        elif forma:
            texto += f": {forma} y la pendiente es de {num(pendiente, 0)} pb"
        frases.append(("Tasas en pesos", texto + "."))

    real = dato("spcuf_10a")
    if real is not None:
        frases.append(("Tasas en UF", f"La tasa real del swap a 10 años en UF quedó en <b>{num(real['último'])}%</b> "
                                      f"({cambio(real[horizonte], 'tasa')} {h})."))

    dolar, cobre = dato("dolar"), dato("cobre")
    if dolar is not None:
        def movimiento(fila) -> str:
            x = fila[horizonte]
            magnitud = "" if vacio(x) or abs(x) < 0.005 else f" {num(abs(x), 2)}%"
            return f"{_verbo(x, 0.005)}{magnitud} {h}"

        texto = f"El dólar observado {movimiento(dolar)} y quedó en <b>${num(dolar['último'])}</b>"
        if cobre is not None:
            texto += f". El cobre {movimiento(cobre)}, a <b>US${num(cobre['último'])}</b> la libra"
        frases.append(("Monedas y cobre", texto + "."))

    tesoro = dato("ust_10a")
    if tesoro is not None:
        frases.append(("EE.UU.", f"El bono del Tesoro a 10 años quedó en <b>{num(tesoro['último'])}%</b> "
                                 f"({cambio(tesoro[horizonte], 'tasa')} {h})."))

    tasas = t[(t["unidad"] == "tasa") & (t["grupo"] != "Encuesta de Operadores Financieros")][horizonte].dropna()
    if len(tasas):
        mayor = tasas.abs().idxmax()
        frases.append(("Mayor movimiento", f"Entre las tasas, el mayor cambio {h} fue el de <b>{t.loc[mayor, 'serie']}"
                                           f"</b>: {cambio(tasas[mayor], 'tasa')}."))
    return frases


def lectura_curva(nombre: str, actual: pd.Series, previa: pd.Series | None, fecha_previa,
                  forwards: np.ndarray) -> list[tuple[str, str]]:
    """Cómo leer la curva del día: forma, cambio frente a la fecha de comparación y forwards."""
    frases = []
    if {"2a", "10a"} <= set(actual.index):
        pendiente = 100 * (actual["10a"] - actual["2a"])
        if pendiente > 10:
            texto = (f"La curva tiene pendiente positiva: el plazo de 10 años rinde <b>{num(pendiente, 0)} pb</b> más "
                     "que el de 2 años. Es lo habitual, porque se exige más tasa por prestar a más plazo.")
        elif pendiente < -10:
            texto = (f"La curva está invertida: el plazo de 10 años rinde <b>{num(abs(pendiente), 0)} pb</b> menos "
                     "que el de 2 años. Suele anticipar tasas cortas más bajas en el futuro.")
        else:
            texto = f"La curva está casi plana entre 2 y 10 años: la diferencia es de <b>{num(pendiente, 0)} pb</b>."
        frases.append(("Forma", texto))
        if previa is not None and {"2a", "10a"} <= set(previa.index):
            d2, d10 = 100 * (actual["2a"] - previa["2a"]), 100 * (actual["10a"] - previa["10a"])
            if abs(d10 - d2) <= 3 and np.sign(d2) == np.sign(d10) and abs(d2) >= 1:
                forma = "un desplazamiento casi paralelo"
            else:
                forma = _forma(d2, d10) or "sin cambios relevantes"
            def mov(d):
                return _verbo(d, 0.05) + ("" if abs(d) < 0.05 else f" <b>{num(abs(d), 1)} pb</b>")

            frases.append(("Cambio", f"Desde el {fecha_corta(fecha_previa)}, el plazo de 2 años {mov(d2)} y el de "
                                     f"10 años {mov(d10)}: {forma}."))
    if len(forwards):
        frases.append(("Forwards", f"Las tasas forward van de <b>{num(np.min(forwards))}%</b> a "
                                   f"<b>{num(np.max(forwards))}%</b>. Cada punto es la tasa de un tramo futuro muy corto: "
                                   "si cae bajo la tasa de hoy, el mercado descuenta tasas más bajas en ese período."))
    frases.append(("Cero y swap", "Los puntos son las cotizaciones de mercado y la línea, la tasa cero. Con pendiente "
                                  "positiva la tasa cero queda algo sobre la swap: el swap promedia todos sus pagos y los "
                                  "primeros se descuentan a tasas más bajas."))
    return frases


def _movimientos_tpm(diferencia_pb: float) -> str:
    if abs(diferencia_pb) < 5:
        return "prácticamente igual a la actual"
    cantidad = abs(diferencia_pb) / 25
    sube = diferencia_pb > 0
    if round(cantidad, 1) == 1:
        equivale = "un alza" if sube else "un recorte"
    else:
        equivale = f"unas {num(cantidad, 1)} alzas" if sube else f"unos {num(cantidad, 1)} recortes"
    return f"{num(abs(diferencia_pb), 0)} pb {'sobre' if sube else 'bajo'} la actual, lo que equivale a {equivale} de 25 pb"


def lectura_tpm(tpm: float, implicita_12: float, implicita_24: float, eof_12: float | None,
                eof_24: float | None) -> list[tuple[str, str]]:
    """Qué TPM descuenta el mercado, cómo se compara con la encuesta y qué cuidar al leerla."""
    frases = [
        ("En 12 meses", f"Los swaps cámara descuentan una TPM de <b>{num(implicita_12)}%</b> dentro de un año, "
                        f"{_movimientos_tpm(100 * (implicita_12 - tpm))}."),
        ("En 24 meses", f"A dos años, la TPM implícita es <b>{num(implicita_24)}%</b>, "
                        f"{_movimientos_tpm(100 * (implicita_24 - tpm))}."),
    ]
    if not vacio(eof_12):
        texto = f"Los operadores encuestados por el Banco Central esperan <b>{num(eof_12)}%</b> en 12 meses"
        if not vacio(eof_24):
            texto += f" y <b>{num(eof_24)}%</b> en 24 meses"
        diferencia = 100 * (implicita_12 - eof_12)
        texto += f". A un año, los swaps quedan {num(abs(diferencia), 0)} pb {'sobre' if diferencia >= 0 else 'bajo'} la encuesta."
        frases.append(("Encuesta", texto))
    frases.append(("Ojo", "Los swaps incluyen un premio por plazo, así que suelen quedar algo sobre la expectativa "
                          "pura, y más a mayor plazo. La trayectoria es escalonada porque entre dos cotizaciones la "
                          "curva supone una forward constante."))
    return frases


def lectura_inflacion(compensacion: pd.DataFrame, uf_hoy: float, uf_12: float) -> list[tuple[str, str]]:
    """Inflación que descuenta el mercado, su anclaje a la meta y la UF proyectada."""
    spot = compensacion.set_index("plazo")["spot, %"]
    forward = compensacion.set_index("plazo")["forward del año, %"]
    frases = [("Promedio", f"El mercado descuenta una inflación promedio de <b>{num(spot.get(2))}%</b> anual a 2 años, "
                           f"<b>{num(spot.get(5))}%</b> a 5 años y <b>{num(spot.get(10))}%</b> a 10 años, frente a la "
                           "meta de 3%.")]
    largas = forward.loc[6:10].mean()
    anclaje = ("cerca de la meta: el mercado cree que la inflación volverá a 3%" if abs(largas - 3) <= 0.3
               else "sobre la meta: el mercado exige compensación por más inflación o más riesgo" if largas > 3
               else "bajo la meta")
    frases.append(("Anclaje", f"La compensación forward de los años 6 a 10 promedia <b>{num(largas)}%</b>, {anclaje}."))
    frases.append(("UF", f"Con estas curvas, la UF se puede pactar hoy en <b>${num(uf_12)}</b> a 12 meses, "
                         f"{con_signo(100 * (uf_12 / uf_hoy - 1), 2, '%')} sobre la UF de hoy."))
    frases.append(("Ojo", "La compensación mezcla la inflación esperada con premios por riesgo inflacionario y "
                          "liquidez: es una referencia, no una expectativa pura."))
    return frases
