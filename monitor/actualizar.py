"""Actualiza los datos del monitor y arma el panel diario que lee la aplicación.

Uso:

    python -m monitor.actualizar              # agrega los últimos 45 días al panel existente
    python -m monitor.actualizar --completo   # descarga todo desde 2008

El token del Banco Central se lee desde la variable de entorno BCCH_TOKEN o
desde un archivo .env en la raíz, y la clave de FRED desde FRED_API_KEY. Si
FRED falla, se avisa y el Tesoro de EE.UU. conserva sus datos anteriores.
La aplicación nunca descarga datos: solo lee
``datos/panel.csv``, así que no necesita claves para funcionar.
"""

from __future__ import annotations

import argparse
import json
import os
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


def _aviso(texto: str) -> None:
    """Aviso en el registro y, dentro de GitHub Actions, también como anotación visible de la corrida."""
    warnings.warn(texto, stacklevel=2)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{texto}", flush=True)


def descargar_fred(series: list[Serie], inicio: date) -> pd.DataFrame:
    """Series de FRED. Una que falla se omite con un aviso, para no perder los datos del Banco Central."""
    columnas = {}
    with tempfile.TemporaryDirectory() as carpeta:
        for serie in series:
            try:
                columnas[serie.columna] = cargar_fred(serie.codigo, carpeta, actualizar=True)
            except Exception as error:  # noqa: BLE001 - FRED caído no debe frenar la actualización
                _aviso(f"Se omite {serie.columna} ({serie.codigo}) y se conservan sus datos anteriores: {error}")
    if not columnas:
        return pd.DataFrame(index=pd.DatetimeIndex([], name="fecha"))
    tabla = pd.DataFrame(columnas)
    tabla.index = pd.DatetimeIndex(tabla.index, name="fecha")
    return tabla.loc[str(inicio):]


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
    # Una serie de FRED que no se pudo descargar conserva sus datos del panel anterior, en vez de borrarse.
    if existente is not None:
        for serie in SERIES:
            if serie.fuente == "FRED" and serie.columna not in crudo and serie.columna in existente:
                crudo[serie.columna] = existente[serie.columna].reindex(crudo.index)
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
