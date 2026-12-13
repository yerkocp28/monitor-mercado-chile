"""Catálogo de series del monitor: fuente, código, nombre, grupo y unidad.

Las tasas están en porcentaje y sus cambios se muestran en puntos base. Los
precios están en su unidad y sus cambios se muestran en porcentaje. Los códigos
de swaps, bonos y Tesoro se toman de ``cuantbanca.datos`` para no repetirlos.
"""

from __future__ import annotations

from dataclasses import dataclass

from cuantbanca import datos as cd

NOMBRES_PLAZO = {
    "1m": "1 mes", "3m": "3 meses", "6m": "6 meses", "90d": "90 días", "180d": "180 días", "360d": "360 días",
    "1a": "1 año", "2a": "2 años", "3a": "3 años", "4a": "4 años", "5a": "5 años", "7a": "7 años", "10a": "10 años",
    "20a": "20 años", "30a": "30 años",
}


@dataclass(frozen=True)
class Serie:
    columna: str
    nombre: str
    grupo: str
    unidad: str  # "tasa" o "precio"
    fuente: str  # "BCCh" o "FRED"
    codigo: str
    plazo: str | None = None


def _por_plazo(codigos: dict[str, str], prefijo: str, nombre: str, grupo: str, fuente: str = "BCCh") -> list[Serie]:
    return [Serie(f"{prefijo}_{plazo}", f"{nombre} {NOMBRES_PLAZO[plazo]}", grupo, "tasa", fuente, codigo, plazo)
            for codigo, plazo in codigos.items()]


SERIES: list[Serie] = [
    Serie("tpm", "TPM", "Política monetaria", "tasa", "BCCh", "F022.TPM.TIN.D001.NO.Z.D"),
    Serie("tib", "Tasa interbancaria", "Política monetaria", "tasa", "BCCh", "F022.TIB.TIP.D001.NO.Z.D"),
    *_por_plazo(cd.SWAP_PESOS, "spc", "Swap cámara", "Swap cámara en pesos"),
    *_por_plazo(cd.SWAP_UF, "spcuf", "Swap cámara UF", "Swap cámara en UF"),
    *_por_plazo(cd.BONOS_PESOS, "bcp", "Bono en pesos", "Bonos del BCCh y la Tesorería en pesos"),
    *_por_plazo(cd.BONOS_UF, "btu", "Bono en UF", "Bonos del BCCh y la Tesorería en UF"),
    Serie("uf", "UF", "Monedas", "precio", "BCCh", "F073.UFF.PRE.Z.D"),
    Serie("dolar", "Dólar observado", "Monedas", "precio", "BCCh", "F073.TCO.PRE.Z.D"),
    Serie("euro", "Euro", "Monedas", "precio", "BCCh", "F072.CLP.EUR.N.O.D"),
    Serie("cobre", "Cobre, US$ por libra", "Materias primas", "precio", "BCCh", "F019.PPB.PRE.100.D"),
    Serie("wti", "Petróleo WTI, US$ por barril", "Materias primas", "precio", "BCCh", "F019.PPB.PRE.41B.D"),
    *_por_plazo(cd.TESORO_EEUU, "ust", "Tesoro EE.UU.", "Tesoro de EE.UU.", fuente="FRED"),
    Serie("eof_tpm_proxima", "TPM esperada en la próxima reunión", "Encuesta de Operadores Financieros", "tasa", "BCCh",
          "F089.EOF.TPM.MA.D"),
    Serie("eof_tpm_12m", "TPM esperada en 12 meses", "Encuesta de Operadores Financieros", "tasa", "BCCh", "F089.EOF.TPM.12MS.D"),
    Serie("eof_tpm_24m", "TPM esperada en 24 meses", "Encuesta de Operadores Financieros", "tasa", "BCCh", "F089.EOF.TPM.24MS.D"),
]

POR_COLUMNA = {s.columna: s for s in SERIES}
GRUPOS = list(dict.fromkeys(s.grupo for s in SERIES))

# Series que se arrastran hasta su siguiente publicación, y cuántos días como máximo. Solo las encuestas:
# arrastrar precios de mercado inventaría cambios de cero en los días sin dato.
ARRASTRE = {"Encuesta de Operadores Financieros": 45}


def de_grupo(grupo: str) -> list[Serie]:
    return [s for s in SERIES if s.grupo == grupo]


def tasas() -> list[Serie]:
    return [s for s in SERIES if s.unidad == "tasa"]


def precios() -> list[Serie]:
    return [s for s in SERIES if s.unidad == "precio"]
