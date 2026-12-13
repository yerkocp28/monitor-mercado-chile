"""Actualiza los datos del monitor y arma el panel diario que lee la aplicación.

Uso:

    python -m monitor.actualizar              # agrega los últimos 45 días al panel existente
    python -m monitor.actualizar --completo   # descarga todo desde 2008

El token del Banco Central se lee desde la variable de entorno BCCH_TOKEN o
desde un archivo .env en la raíz. La aplicación nunca descarga datos: solo lee
``datos/panel.csv``, así que no necesita claves para funcionar.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from dsaplicado import bcch
from dsaplicado.datos import cargar_fred

from monitor.series import ARRASTRE, SERIES, Serie

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "datos"
PANEL = CARPETA / "panel.csv"
METADATOS = CARPETA / "actualizacion.json"
INICIO = date(2008, 1, 1)
DIAS_SUPERPUESTOS = 45


def descargar_bcch(series: list[Serie], inicio: date, fin: date, cliente: bcch.ClienteBCCh) -> pd.DataFrame:
    columnas = {}
    for serie in series:
        try:
            columnas[serie.columna] = cliente.serie(serie.codigo, inicio, fin)
        except bcch.ErrorBCCh as error:
            warnings.warn(f"Se omite {serie.columna} ({serie.codigo}): {error}", stacklevel=2)
    return pd.DataFrame(columnas)


def descargar_fred(series: list[Serie], inicio: date) -> pd.DataFrame:
    with tempfile.TemporaryDirectory() as carpeta:
        columnas = {s.columna: cargar_fred(s.codigo, carpeta, actualizar=True) for s in series}
    return pd.DataFrame(columnas).loc[str(inicio):]


def armar_panel(crudo: pd.DataFrame, hasta: date) -> pd.DataFrame:
    """Panel en días hábiles chilenos: los días con dólar observado o swaps.

    Las series que se publican en otros calendarios, como el Tesoro de EE.UU. o
    las encuestas, se arrastran hasta su siguiente publicación con un máximo de días.
    """
    crudo = crudo.sort_index()
    mercado_chileno = crudo[["dolar", "spc_2a"]].dropna(how="all").index
    dias = mercado_chileno[mercado_chileno <= pd.Timestamp(hasta)]
    panel = pd.DataFrame(index=dias)
    for serie in SERIES:
        if serie.columna not in crudo:
            continue
        datos = crudo[serie.columna].dropna()
        limite = ARRASTRE.get(serie.grupo)
        if limite:
            datos = datos.reindex(datos.index.union(dias)).ffill(limit=limite)
        panel[serie.columna] = datos.reindex(dias)
    panel.index.name = "fecha"
    return panel


def actualizar(completo: bool = False, token: str | None = None) -> pd.DataFrame:
    existente = None if completo or not PANEL.exists() else pd.read_csv(PANEL, index_col="fecha", parse_dates=True)
    inicio = INICIO if existente is None else (existente.index[-1] - timedelta(days=DIAS_SUPERPUESTOS)).date()
    # Las encuestas y el Tesoro necesitan algo de historia previa para arrastrarse.
    inicio_descarga = max(INICIO, inicio - timedelta(days=60))
    hoy = date.today()
    cliente = bcch.ClienteBCCh(token or bcch.leer_token(RAIZ))
    crudo = pd.concat([
        descargar_bcch([s for s in SERIES if s.fuente == "BCCh"], inicio_descarga, hoy, cliente),
        descargar_fred([s for s in SERIES if s.fuente == "FRED"], inicio_descarga),
    ], axis=1, sort=True)
    nuevo = armar_panel(crudo, hoy).loc[str(inicio):]
    if existente is not None:
        nuevo = pd.concat([existente.loc[: pd.Timestamp(inicio) - timedelta(days=1)], nuevo], sort=True)
    nuevo = nuevo[[s.columna for s in SERIES if s.columna in nuevo]]
    CARPETA.mkdir(exist_ok=True)
    nuevo.to_csv(PANEL, float_format="%.10g")
    METADATOS.write_text(json.dumps({
        "actualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ultima_fecha": f"{nuevo.index[-1]:%Y-%m-%d}",
        "dias": len(nuevo),
        "ultimo_dato": {c: f"{nuevo[c].last_valid_index():%Y-%m-%d}" for c in nuevo if nuevo[c].notna().any()},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return nuevo


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    argumentos.add_argument("--completo", action="store_true", help="descarga toda la historia desde 2008")
    panel = actualizar(completo=argumentos.parse_args().completo)
    print(f"Panel con {len(panel):,} días hábiles hasta {panel.index[-1]:%d-%m-%Y} y {panel.shape[1]} series.")
