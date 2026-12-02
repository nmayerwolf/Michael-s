"""Inventarios semanales de la EIA (crudo de EE.UU. y gas natural almacenado).

Fuente: API v2 de la EIA (necesita clave gratuita en la variable EIA_API_KEY). Conector con
interfaz fetch -> validate. La clave nunca se imprime ni se guarda.

Tiempos (regla de no-fuga): cada dato describe la semana que termina el viernes (`observed_at`).
La EIA publica el miercoles (petroleo) o el jueves (gas) siguiente; con feriados puede correrse un
dia. Se considera conocido (`known_at`) 7 dias despues del viernes: nunca antes de su publicacion.
"""
import json
import os
import zlib
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

BASE = "https://api.eia.gov/v2/"
LAG_DAYS = 7
MIN_ROWS = 300
PAGE = 5000
# años previos para el promedio estacional: desfases en semanas (52.18 semanas por año)
SEASON_LAGS = [52, 104, 157, 209, 261]

# kind -> (ruta de la API, serie). Crudo sin reserva estrategica (miles de barriles) y gas
# almacenado en los 48 estados contiguos (Bcf).
SERIES = {
    "crude": ("petroleum/stoc/wstk/data/", "WCESTUS1"),
    "gas": ("natural-gas/stor/wkly/data/", "NW2_EPG0_SWO_R48_BCF"),
}

EIA_FEATURES = {
    "eia_dev": "inventories vs the 5-year seasonal average",
    "eia_dev_chg4w": "4-week change in inventories vs normal",
}


def fetch_eia(kind: str, api_key: str | None = None) -> pd.DataFrame:
    """Descarga el historial semanal de inventarios (pagina de a 5000 filas)."""
    key = api_key or os.environ.get("EIA_API_KEY")
    if not key:
        raise RuntimeError("falta la variable de entorno EIA_API_KEY")
    route, series = SERIES[kind]
    rows: list[dict] = []
    offset = 0
    while True:
        qs = urlencode([
            ("api_key", key), ("frequency", "weekly"), ("data[0]", "value"),
            ("facets[series][]", series), ("sort[0][column]", "period"),
            ("sort[0][direction]", "asc"), ("offset", offset), ("length", PAGE),
        ])
        req = Request(f"{BASE}{route}?{qs}", headers={"User-Agent": "commodity-intelligence/1.0"})
        with urlopen(req, timeout=60) as r:
            resp = json.load(r)["response"]
        page = resp.get("data", [])
        rows += page
        offset += PAGE
        if len(page) < PAGE or offset >= int(resp.get("total", 0)):
            break
    if not rows:
        raise RuntimeError(f"la EIA no devolvio datos para {series}")
    return pd.DataFrame(rows)[["period", "value"]]


def validate(df: pd.DataFrame, min_rows: int = MIN_ROWS) -> tuple[pd.DataFrame, list[str]]:
    """Limpia y agrega observed_at / known_at. Falla si los datos no sirven."""
    warnings: list[str] = []
    df = df.rename(columns={"period": "observed_at"})[["observed_at", "value"]].copy()
    df["observed_at"] = pd.to_datetime(df["observed_at"]).dt.tz_localize(None).dt.normalize()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    n0 = len(df)
    df = df.dropna().drop_duplicates("observed_at", keep="last").sort_values("observed_at")
    if len(df) < n0:
        warnings.append(f"se descartaron {n0 - len(df)} filas (NaN o fechas duplicadas)")
    if (df["value"] <= 0).any():
        raise ValueError("hay inventarios <= 0")
    if len(df) < min_rows:
        raise ValueError(f"muy pocos datos de inventarios: {len(df)} (minimo {min_rows})")
    gaps = df["observed_at"].diff().dt.days
    if (gaps > 21).any():
        warnings.append(f"{int((gaps > 21).sum())} huecos de mas de 3 semanas")
    df = df.reset_index(drop=True)
    df["known_at"] = df["observed_at"] + pd.Timedelta(days=LAG_DAYS)
    return df, warnings


def weekly_features(eia: pd.DataFrame) -> pd.DataFrame:
    """Features semanales causales: solo usan la semana actual y semanas anteriores."""
    s = eia["value"]
    seasonal = pd.concat([s.shift(k) for k in SEASON_LAGS], axis=1).mean(axis=1, skipna=False)
    dev = s / seasonal - 1  # NaN hasta tener 5 años previos
    return pd.DataFrame({
        "eia_observed_at": eia["observed_at"], "eia_known_at": eia["known_at"],
        "eia_value": s, "eia_dev": dev, "eia_dev_chg4w": dev - dev.shift(4),
    })


def align(prices: pd.DataFrame, feats: pd.DataFrame) -> pd.DataFrame:
    """Une a cada fila de precios el ultimo dato YA CONOCIDO (eia_known_at <= known_at)."""
    left = prices[["known_at"]].reset_index().sort_values("known_at")
    right = feats.sort_values("eia_known_at")
    m = pd.merge_asof(left, right, left_on="known_at", right_on="eia_known_at", direction="backward")
    return m.set_index("index").sort_index().drop(columns="known_at")


def synthetic_eia(kind: str, end: str = "2026-11-20") -> pd.DataFrame:
    """Inventarios sinteticos reproducibles con estacionalidad (sin relacion con precios). SOLO pruebas."""
    rng = np.random.default_rng(zlib.crc32(("eia:" + kind).encode()))
    dates = pd.date_range(end=end, periods=900, freq="7D")
    base, amp = (440_000.0, 25_000.0) if kind == "crude" else (3_000.0, 900.0)
    wk = np.asarray(dates.isocalendar().week, dtype=float)
    noise = np.zeros(len(dates))
    for i in range(1, len(dates)):
        noise[i] = 0.95 * noise[i - 1] + rng.normal(0, amp * 0.05)
    val = base + amp * np.sin(2 * np.pi * wk / 52) + noise
    return pd.DataFrame({"period": dates.strftime("%Y-%m-%d"), "value": val})


class EiaConnector:
    """Conector EIA: fetch -> validate."""

    name = "eia"

    def fetch(self, kind: str) -> pd.DataFrame:
        return fetch_eia(kind)

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)


class SampleEiaConnector:
    name = "eia-sample"

    def fetch(self, kind: str) -> pd.DataFrame:
        return synthetic_eia(kind)

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)
