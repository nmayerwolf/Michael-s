"""Posicionamiento de fondos: CFTC Commitments of Traders (Disaggregated, solo futuros).

Fuente: API publica de la CFTC (Socrata), sin clave. Es un conector con interfaz fetch -> validate.

Tiempos (regla de no-fuga): cada reporte describe la posicion al MARTES (`observed_at`) y la CFTC
lo publica el viernes, o el lunes siguiente si hay feriado. Para no filtrar informacion futura
se considera conocido (`known_at`) 7 dias despues del martes: nunca antes de su publicacion real.
"""
import json
import zlib
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
LAG_DAYS = 7
RANK_WEEKS = 156  # ventana de 3 anios para el percentil de posicionamiento
MIN_ROWS = 200

RAW = {
    "report_date_as_yyyy_mm_dd": "observed_at",
    "open_interest_all": "oi",
    "m_money_positions_long_all": "mm_long",
    "m_money_positions_short_all": "mm_short",
    "prod_merc_positions_long": "pm_long",
    "prod_merc_positions_short": "pm_short",
}

# feature -> etiqueta legible (la web y el modelo las usan)
COT_FEATURES = {
    "mm_net_oi": "fund net position (% of open interest)",
    "mm_rank3y": "fund positioning vs its 3-year range",
    "mm_chg4w": "4-week change in fund positioning",
    "pm_net_oi": "producer/merchant net position",
}


def fetch_cot(code: str) -> pd.DataFrame:
    """Descarga el historial semanal de un contrato (codigo CFTC)."""
    qs = urlencode({
        "$select": ",".join(RAW),
        "$where": f"cftc_contract_market_code='{code}'",
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": 5000,
    })
    req = Request(f"{URL}?{qs}", headers={"User-Agent": "commodity-intelligence/1.0"})
    with urlopen(req, timeout=60) as r:
        rows = json.load(r)
    if not rows:
        raise RuntimeError(f"la CFTC no devolvio datos para el contrato {code}")
    return pd.DataFrame(rows)


def validate(df: pd.DataFrame, min_rows: int = MIN_ROWS) -> tuple[pd.DataFrame, list[str]]:
    """Limpia y agrega observed_at / known_at. Falla si los datos no sirven."""
    warnings: list[str] = []
    df = df.rename(columns=RAW)[list(RAW.values())].copy()
    df["observed_at"] = pd.to_datetime(df["observed_at"]).dt.tz_localize(None).dt.normalize()
    for c in df.columns[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    n0 = len(df)
    df = df.dropna().drop_duplicates("observed_at", keep="last").sort_values("observed_at")
    if len(df) < n0:
        warnings.append(f"se descartaron {n0 - len(df)} filas (NaN o fechas duplicadas)")
    if (df["oi"] <= 0).any():
        raise ValueError("hay interes abierto <= 0")
    if (df[["mm_long", "mm_short", "pm_long", "pm_short"]] < 0).any().any():
        raise ValueError("hay posiciones negativas")
    if len(df) < min_rows:
        raise ValueError(f"muy pocos reportes COT: {len(df)} (minimo {min_rows})")
    gaps = df["observed_at"].diff().dt.days
    if (gaps > 21).any():
        warnings.append(f"{int((gaps > 21).sum())} huecos de mas de 3 semanas")
    df = df.reset_index(drop=True)
    df["known_at"] = df["observed_at"] + pd.Timedelta(days=LAG_DAYS)
    return df, warnings


def weekly_features(cot: pd.DataFrame) -> pd.DataFrame:
    """Features semanales causales (cada fila solo usa reportes anteriores o el propio)."""
    out = pd.DataFrame({"cot_observed_at": cot["observed_at"], "cot_known_at": cot["known_at"]})
    mm = (cot["mm_long"] - cot["mm_short"]) / cot["oi"]
    out["mm_net_oi"] = mm
    # percentil del valor actual dentro de las ultimas 156 semanas (incluida la actual)
    out["mm_rank3y"] = mm.rolling(RANK_WEEKS, min_periods=104).apply(
        lambda w: float((w <= w[-1]).mean()), raw=True
    )
    out["mm_chg4w"] = mm - mm.shift(4)
    out["pm_net_oi"] = (cot["pm_long"] - cot["pm_short"]) / cot["oi"]
    return out


def align(prices: pd.DataFrame, feats: pd.DataFrame) -> pd.DataFrame:
    """Une a cada fila de precios el ultimo reporte YA CONOCIDO (cot_known_at <= known_at)."""
    left = prices[["known_at"]].reset_index().sort_values("known_at")
    right = feats.sort_values("cot_known_at")
    m = pd.merge_asof(left, right, left_on="known_at", right_on="cot_known_at", direction="backward")
    return m.set_index("index").sort_index().drop(columns="known_at")


def synthetic_cot(name: str, end: str = "2026-11-24") -> pd.DataFrame:
    """Posicionamiento sintetico reproducible (sin relacion con los precios). SOLO para pruebas."""
    rng = np.random.default_rng(zlib.crc32(("cot:" + name).encode()))
    dates = pd.date_range("2006-06-13", end, freq="7D")
    n = len(dates)
    oi = rng.integers(200_000, 400_000, n).astype(float)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = 0.97 * x[i - 1] + rng.normal(0, 0.012)
    net = 0.12 * np.tanh(x * 3)
    mm_long = oi * (0.25 + np.clip(net, 0, None))
    mm_short = oi * (0.12 + np.clip(-net, 0, None))
    return pd.DataFrame({
        "report_date_as_yyyy_mm_dd": dates.strftime("%Y-%m-%dT00:00:00.000"),
        "open_interest_all": oi, "m_money_positions_long_all": mm_long,
        "m_money_positions_short_all": mm_short,
        "prod_merc_positions_long": oi * 0.30, "prod_merc_positions_short": oi * 0.45,
    })


class CotConnector:
    """Conector CFTC: fetch -> validate."""

    name = "cftc"

    def fetch(self, code: str) -> pd.DataFrame:
        return fetch_cot(code)

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)


class SampleCotConnector:
    name = "cot-sample"

    def fetch(self, code: str) -> pd.DataFrame:
        return synthetic_cot(code)

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)
