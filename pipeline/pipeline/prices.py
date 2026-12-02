"""Precios diarios: descarga (Yahoo via yfinance), validacion y datos de ejemplo."""
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

MAX_NONPOSITIVE = 5
COLS = ["date", "open", "high", "low", "close", "volume"]


class YahooConnector:
    """Conector de precios: fetch -> validate (interfaz comun para cualquier fuente)."""

    name = "yahoo"

    def fetch(self, ticker: str) -> pd.DataFrame:
        return fetch_yahoo(ticker)

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)


class SampleConnector:
    """Series sinteticas reproducibles para desarrollo sin red."""

    name = "sample"

    def fetch(self, ticker: str, last_price: float | None = None) -> pd.DataFrame:
        return synthetic(ticker, last_price=last_price)

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)


YAHOO_TIMEOUT = 30  # segundos por intento
YAHOO_RETRIES = 3


def fetch_yahoo(ticker: str) -> pd.DataFrame:
    """Descarga con timeout y reintentos acotados: si Yahoo no responde, falla (no se inventa)."""
    import time

    import yfinance as yf

    last: Exception | None = None
    for attempt in range(1, YAHOO_RETRIES + 1):
        try:
            df = yf.download(ticker, period="max", interval="1d", auto_adjust=False,
                             progress=False, timeout=YAHOO_TIMEOUT, threads=False)
            if df is not None and not df.empty:
                break
            last = RuntimeError("respuesta vacia")
        except Exception as e:  # noqa: BLE001 - red/limite de tasa: reintentar y luego fallar
            last = e
        if attempt < YAHOO_RETRIES:
            time.sleep(5 * attempt)
    else:
        raise RuntimeError(f"Yahoo no devolvio datos para {ticker} tras {YAHOO_RETRIES} intentos: {last}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.reset_index()
    df.columns = [str(c).lower() for c in df.columns]
    return df[COLS]


def validate(df: pd.DataFrame, min_rows: int = 500) -> tuple[pd.DataFrame, list[str]]:
    """Limpia y devuelve (df, advertencias). Falla si los datos no sirven."""
    warnings: list[str] = []
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    n0 = len(df)
    df = df.dropna(subset=["close"]).drop_duplicates("date", keep="last").sort_values("date")
    if len(df) < n0:
        warnings.append(f"se descartaron {n0 - len(df)} filas (NaN o fechas duplicadas)")
    # Precios <= 0 (p. ej. WTI = -37.63 el 2020-04-20) no admiten retornos logaritmicos: se
    # descartan con aviso explicito. Si son muchos, la fuente esta mal y se aborta.
    bad = df["close"] <= 0
    if bad.sum() > MAX_NONPOSITIVE:
        raise ValueError(f"hay {int(bad.sum())} precios de cierre <= 0 (maximo tolerado {MAX_NONPOSITIVE})")
    if bad.any():
        dias = ", ".join(d.date().isoformat() for d in df.loc[bad, "date"])
        warnings.append(f"se descartaron {int(bad.sum())} cierres <= 0 ({dias})")
        df = df[~bad]
    if len(df) < min_rows:
        raise ValueError(f"muy pocos datos: {len(df)} filas (minimo {min_rows})")
    gaps = df["date"].diff().dt.days
    if (gaps > 10).any():
        warnings.append(f"{int((gaps > 10).sum())} huecos de mas de 10 dias")
    jumps = df["close"].pct_change().abs()
    if (jumps > 0.2).any():
        warnings.append(f"{int((jumps > 0.2).sum())} saltos diarios > 20%")
    df = df.reset_index(drop=True)
    # observed_at: dia al que corresponde el dato. known_at: cuando pudimos conocerlo
    # (el cierre se publica al terminar el dia, asi que lo tratamos como conocido al siguiente).
    df["observed_at"] = df["date"]
    df["known_at"] = df["date"] + pd.Timedelta(days=1)
    return df, warnings


# Una barra diaria solo se acepta cuando Yahoo ya la consolido: a las 00:45 UTC del dia siguiente el cierre del
# 2026-12-01 de maiz, trigo y Brent estaba en OTRO contrato (hasta 4.5% de diferencia) y a las 03:01 ya estaba
# reescrito. Se exige que pasen 32 horas desde el inicio de la fecha de la barra (08:00 UTC del dia siguiente).
SETTLE_DELAY = pd.Timedelta(days=1, hours=8)


def drop_incomplete(df: pd.DataFrame, now: pd.Timestamp | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Descarta barras aun no consolidadas: su 'cierre' puede ser un precio en vivo o de otro contrato."""
    now = pd.Timestamp.now("UTC").tz_localize(None) if now is None else pd.Timestamp(now)
    done = df["date"] + SETTLE_DELAY <= now
    n = int((~done).sum())
    warns = [f"se descartaron {n} barras que aun no se consolidaron (Yahoo las reescribe tras el cierre)"] if n else []
    return df[done].reset_index(drop=True), warns


def synthetic(name: str, end: str = "2026-12-01", last_price: float | None = None) -> pd.DataFrame:
    """Serie sintetica reproducible. SOLO para probar el sistema, no son precios reales."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    dates = pd.bdate_range("2000-01-03", end)
    n = len(dates)
    doy = dates.day_of_year.to_numpy()
    seasonal = 0.0002 * np.sin(2 * np.pi * doy / 365.25)
    ret = rng.normal(0.0, 0.014, n) + seasonal
    close = 500.0 * np.exp(np.cumsum(ret))
    noise = rng.normal(0, 0.004, (n, 2))
    high = close * (1 + np.abs(noise[:, 0]))
    low = close * (1 - np.abs(noise[:, 1]))
    open_ = np.r_[close[0], close[:-1]]
    vol = rng.integers(50_000, 200_000, n)
    k = 1.0 if last_price is None else last_price / close[-1]  # reescala: ultimo cierre = last_price
    return pd.DataFrame(
        {"date": dates, "open": open_ * k, "high": high * k, "low": low * k, "close": close * k,
         "volume": vol}
    )


def save(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)


def load(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path)
