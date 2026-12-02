"""Indicadores tecnicos. Todos causales: el valor en t usa solo datos hasta t."""
import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """RSI de Wilder."""
    d = close.diff()
    up = d.clip(lower=0)
    dn = -d.clip(upper=0)
    au = up.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    ad = dn.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = au / ad
    return 100 - 100 / (1 + rs)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1))


def realized_vol(close: pd.Series, n: int = 60) -> pd.Series:
    """Desvio diario de los retornos logaritmicos."""
    return log_returns(close).rolling(n).std()


def ewma_vol(close: pd.Series, lam: float = 0.94) -> pd.Series:
    r = log_returns(close)
    return (r**2).ewm(alpha=1 - lam, adjust=False).mean() ** 0.5


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    c = out["close"]
    for n in (20, 50, 200):
        out[f"sma{n}"] = sma(c, n)
    out["ema20"] = ema(c, 20)
    out["rsi14"] = rsi(c, 14)
    out["macd"], out["macd_signal"], out["macd_hist"] = macd(c)
    out["atr14"] = atr(out, 14)
    out["vol20"] = realized_vol(c, 20)
    out["vol60"] = realized_vol(c, 60)
    out["vol_ewma"] = ewma_vol(c)
    return out


def seasonality(df: pd.DataFrame) -> list[dict]:
    """Retorno semanal promedio y dispersion por semana del anio (sobre toda la historia)."""
    s = df.set_index("date")["close"].resample("W-FRI").last().dropna()
    wr = np.log(s / s.shift(1)).dropna()
    g = wr.groupby(wr.index.isocalendar().week.astype(int))
    res = pd.DataFrame({"mean": g.mean(), "std": g.std(), "n": g.count()})
    return [
        {"week": int(w), "mean": float(r["mean"]), "std": float(r["std"]), "n": int(r["n"])}
        for w, r in res.iterrows()
        if w <= 52
    ]
