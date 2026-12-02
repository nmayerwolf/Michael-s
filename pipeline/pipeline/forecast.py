"""Pronostico base (v1.0). Todo es causal: el pronostico en la fila i solo usa filas <= i.

Modelos de la media del retorno logaritmico a h dias habiles:
  - caminata aleatoria (media 0, benchmark)
  - deriva historica (retorno diario medio * h)
  - Ridge sobre features tecnicas
Conjunto: pesos iguales de los tres. La tasa base (fraccion historica de subidas) es solo un
benchmark de probabilidad. sigma_h = promedio(vol realizada 60d, vol EWMA) * sqrt(h).
Los numeros salen de modelos; los textos para la web se generan aparte con plantillas.
"""
import hashlib
import math
from statistics import NormalDist

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from pipeline import cot as cotmod
from pipeline import eia as eiamod
from pipeline import indicators as ind
from pipeline import usda as usdamod
from pipeline.config import DEAD_BAND, HORIZONS, MIN_TRAIN_ROWS, MODEL_VERSION, QUANTILES, WARMUP

N = NormalDist()
RIDGE_ALPHA = 1000.0  # regularizacion fuerte: los retornos son casi ruido

# nombre interno -> etiqueta legible para la web
FEATURES = {
    "mom5": "5-day momentum",
    "mom21": "21-day momentum",
    "mom60": "60-day momentum",
    "dist50": "distance to 50-day average",
    "dist200": "distance to 200-day average",
    "rsi": "RSI (14)",
    "macd": "MACD histogram",
    "vol20": "20-day volatility",
    "atr": "ATR (14)",
}


LABELS = {**FEATURES, **cotmod.COT_FEATURES, **eiamod.EIA_FEATURES, **usdamod.USDA_FEATURES}


def build_features(
    df: pd.DataFrame, cot_feats: pd.DataFrame | None = None, eia_feats: pd.DataFrame | None = None,
    usda_feats: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Indicadores + features del modelo. Todas causales (ver tests).

    cot_feats: features semanales de COT (cot.weekly_features). Se alinean por known_at: cada fila
    de precios solo ve reportes cuya publicacion (conservadora) ya habia ocurrido.
    """
    out = ind.add_indicators(df)
    c = out["close"]
    out["mom5"] = np.log(c / c.shift(5))
    out["mom21"] = np.log(c / c.shift(21))
    out["mom60"] = np.log(c / c.shift(60))
    out["dist50"] = c / out["sma50"] - 1
    out["dist200"] = c / out["sma200"] - 1
    out["rsi"] = out["rsi14"] / 100
    out["macd"] = out["macd_hist"] / c
    out["atr"] = out["atr14"] / c
    if cot_feats is not None:
        out = pd.concat([out, cotmod.align(out, cot_feats)], axis=1)
    if eia_feats is not None:
        out = pd.concat([out, eiamod.align(out, eia_feats)], axis=1)
    if usda_feats is not None:
        out = pd.concat([out, usdamod.align(out, usda_feats)], axis=1)
    return out


def _iso(x) -> str | None:
    return None if x is None or pd.isna(x) else pd.Timestamp(x).date().isoformat()


def _round_level(price: float, min_level: float) -> float:
    """Primer nivel 'redondo' (multiplo de 1/20 de la magnitud del precio) >= min_level."""
    step = 10 ** math.floor(math.log10(price)) / 20
    return math.ceil(min_level / step) * step


def _data_hash(df: pd.DataFrame, i: int, use_cot: bool = False, use_eia: bool = False,
               use_usda: bool = False) -> str:
    """Hash de la instantanea de datos usada: precios y, si el modelo los usa, los reportes COT."""
    h = hashlib.sha256()
    for d, c in zip(df["date"].iloc[: i + 1], df["close"].iloc[: i + 1], strict=True):
        h.update(f"{pd.Timestamp(d).date()}:{c:.6f}\n".encode())
    if use_cot:
        cols = ["cot_observed_at", *cotmod.COT_FEATURES]
        for row in df[cols].iloc[: i + 1].drop_duplicates().itertuples(index=False):
            h.update(("cot:" + ":".join(f"{v}" for v in row) + "\n").encode())
    if use_eia:
        cols = ["eia_observed_at", "eia_value", *eiamod.EIA_FEATURES]
        for row in df[cols].iloc[: i + 1].drop_duplicates().itertuples(index=False):
            h.update(("eia:" + ":".join(f"{v}" for v in row) + "\n").encode())
    if use_usda:
        cols = ["usda_observed_at", *usdamod.USDA_FEATURES]
        for row in df[cols].iloc[: i + 1].drop_duplicates().itertuples(index=False):
            h.update(("usda:" + ":".join(f"{v}" for v in row) + "\n").encode())
    return h.hexdigest()


def _pct_ints(*probs: float) -> list[int]:
    """Redondea a enteros que suman exactamente 100 (metodo del resto mayor)."""
    raw = [p * 100 for p in probs]
    base = [math.floor(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda k: raw[k] - base[k], reverse=True)
    for k in order[: 100 - sum(base)]:
        base[k] += 1
    return base


def _confidence(
    feat: pd.DataFrame,
    i: int,
    means: list[float],
    sigma_h: float,
    stale_days: int,
    skill: float,
    gate_passed: bool,
) -> dict:
    freshness = float(np.clip(1 - (stale_days - 4) / 10, 0, 1))
    agreement = float(np.clip(1 - np.std(means) / (DEAD_BAND * sigma_h), 0, 1))
    v60 = feat["vol60"]
    med = v60.iloc[max(0, i - 756) : i + 1].median()
    regime = float(np.clip(1 - abs(math.log(v60.iloc[i] / med)) / math.log(2), 0, 1))
    comps = {
        "data_freshness": freshness,
        "model_agreement": agreement,
        "oos_skill": float(np.clip(skill, 0, 1)),
        "volatility_regime": regime,
    }
    raw = round(100 * sum(comps.values()) / len(comps))
    # Sin compuerta de habilidad superada la confianza no pasa de Baja (puntaje < 40).
    score = raw if gate_passed else min(raw, 39)
    level = "Low" if score < 40 else "Medium" if score < 70 else "High"
    return {
        "score": score,
        "raw_score": raw,
        "level": level,
        "components": {k: round(v, 3) for k, v in comps.items()},
        "capped_by_skill_gate": not gate_passed,
    }


def forecast_at(
    feat: pd.DataFrame,
    i: int,
    horizon: str,
    as_of: pd.Timestamp | None = None,
    skill: float = 0.0,
    gate_passed: bool = False,
    embargo: int = 0,
    with_hash: bool = True,
    use_cot: bool = False,
    use_eia: bool = False,
    use_usda: bool = False,
) -> dict:
    """Pronostico emitido con los datos de las filas 0..i de `feat` (build_features).

    embargo: dias extra que se dejan sin entrenar antes de i (lo usa el backtest = horizonte).
    use_cot: el Ridge tambien usa las features de posicionamiento (requiere build_features con COT).
    use_eia: idem con inventarios EIA (requiere build_features con eia_feats).
    """
    h = HORIZONS[horizon]
    if i + 1 < MIN_TRAIN_ROWS:
        raise ValueError(f"muy pocos datos para pronosticar: {i + 1} filas")
    row = feat.iloc[i]
    last_date = pd.Timestamp(row["date"])
    as_of = pd.Timestamp(row["known_at"]) if as_of is None else pd.Timestamp(as_of)
    price = float(row["close"])

    close = feat["close"].to_numpy()
    # Objetivo con retorno ya observado al momento i: j + h <= i
    last_train = i - h - embargo
    fwd = np.log(close[h : last_train + h + 1] / close[: last_train + 1])
    cols = list(FEATURES) + (list(cotmod.COT_FEATURES) if use_cot else [])
    cols += list(eiamod.EIA_FEATURES) if use_eia else []
    cols += list(usdamod.USDA_FEATURES) if use_usda else []
    if use_cot and "mm_net_oi" not in feat.columns:
        raise ValueError("use_cot=True pero feat no tiene features de COT")
    if use_eia and "eia_dev" not in feat.columns:
        raise ValueError("use_eia=True pero feat no tiene features de EIA")
    if use_usda and "usda_ge" not in feat.columns:
        raise ValueError("use_usda=True pero feat no tiene features de USDA")
    if use_usda and np.isnan(feat[list(usdamod.USDA_FEATURES)].iloc[i].to_numpy(dtype=float)).any():
        raise ValueError("use_usda=True pero no hay datos de USDA frescos en este momento")
    X_all = feat[cols].to_numpy()
    X = X_all[: last_train + 1]
    ok = ~np.isnan(X).any(axis=1)
    ok[:WARMUP] = False
    # tasa base: siempre sobre las filas validas de solo precios (misma referencia con o sin COT)
    okp = ~np.isnan(feat[list(FEATURES)].to_numpy()[: last_train + 1]).any(axis=1)
    okp[:WARMUP] = False
    base_rate = float((fwd[okp] > 0).mean())
    X, y = X[ok], fwd[ok]
    if len(y) < 250:
        raise ValueError("muy pocas observaciones de entrenamiento")

    # --- medias por modelo ---
    daily = np.diff(np.log(close[: i + 1]))
    mu = {
        "random_walk": 0.0,
        "drift": float(daily.mean() * h),
    }
    scaler = StandardScaler().fit(X)
    ridge = Ridge(alpha=RIDGE_ALPHA).fit(scaler.transform(X), y)
    x_now = X_all[i : i + 1]
    if np.isnan(x_now).any():
        raise ValueError("features incompletas en la fecha del pronostico")
    mu["ridge"] = float(ridge.predict(scaler.transform(x_now))[0])
    means = list(mu.values())
    mu_e = float(np.mean(means))

    sigma_h = float(0.5 * (row["vol60"] + row["vol_ewma"]) * math.sqrt(h))
    d = DEAD_BAND
    z = mu_e / sigma_h
    p_up = N.cdf(z)

    direction = "bullish" if mu_e > d * sigma_h else "bearish" if mu_e < -d * sigma_h else "neutral"

    dist = NormalDist(mu_e, sigma_h)
    quant = {}
    for q in QUANTILES:
        r = dist.inv_cdf(q)
        quant[f"{round(q * 100)}"] = {"return": math.exp(r) - 1, "price": price * math.exp(r)}

    # escenarios: cortes en +-banda muerta; suman 100
    p_bear = N.cdf(-d - z)
    p_bull = 1 - N.cdf(d - z)
    bear, base, bull = _pct_ints(p_bear, 1 - p_bear - p_bull, p_bull)
    lo, hi = price * math.exp(-d * sigma_h), price * math.exp(d * sigma_h)
    scenarios = {
        "bull": {"prob_pct": bull, "price_from": hi, "price_to": None},
        "base": {"prob_pct": base, "price_from": lo, "price_to": hi},
        "bear": {"prob_pct": bear, "price_from": None, "price_to": lo},
    }

    # probabilidad de TOCAR un nivel (distinta de la de direccion): reflexion, sin deriva
    level = _round_level(price, price * math.exp(0.5 * sigma_h))
    p_touch = min(1.0, 2 * (1 - N.cdf(math.log(level / price) / sigma_h)))

    # factores principales del Ridge (coeficientes sobre features estandarizadas)
    contrib = ridge.coef_ * scaler.transform(x_now)[0]
    top = np.argsort(-np.abs(contrib))[:3]
    names = cols
    drivers = [
        {"feature": names[k], "label": LABELS[names[k]], "sign": "+" if contrib[k] > 0 else "-"}
        for k in top
    ]

    # reglas de invalidacion (el pronostico se da por roto si ocurre cualquiera)
    q5, q95 = quant["5"]["price"], quant["95"]["price"]
    invalidation = [
        {"id": "range_break", "low": q5, "high": q95,
         "text": f"Close outside the 90% range ({q5:,.2f} to {q95:,.2f}) before expiry"},
        {"id": "vol_spike", "threshold": 2.0,
         "text": "20-day volatility rises above twice the 60-day level"},
        {"id": "stale_data", "max_days": 5, "text": "Price data more than 5 days old"},
    ]

    stale = (as_of.normalize() - last_date).days
    conf = _confidence(feat, i, means, sigma_h, stale, skill, gate_passed)

    models = [
        {"id": "random_walk", "name": "Random walk (benchmark)", "exp_return": 0.0,
         "p_up": 0.5, "weight": "1/3"},
        {"id": "drift", "name": "Historical drift", "exp_return": mu["drift"],
         "p_up": N.cdf(mu["drift"] / sigma_h), "weight": "1/3"},
        {"id": "ridge", "name": "Ridge on technical features", "exp_return": mu["ridge"],
         "p_up": N.cdf(mu["ridge"] / sigma_h), "weight": "1/3"},
        {"id": "ensemble", "name": "Ensemble", "exp_return": mu_e, "p_up": p_up, "weight": None},
    ]

    out = {
        "model_version": MODEL_VERSION,
        "horizon": horizon,
        "horizon_days": h,
        "as_of": as_of.isoformat(),
        "last_data_date": last_date.date().isoformat(),
        "target_date": (last_date + pd.offsets.BDay(h)).date().isoformat(),
        "last_close": price,
        "direction": direction,
        "dead_band_pct": d * sigma_h * 100,
        "p_up": p_up,
        "p_down": 1 - p_up,
        "exp_log_return": mu_e,
        "exp_return": math.exp(mu_e) - 1,
        "exp_price": price * math.exp(mu_e),
        "sigma_h": sigma_h,
        "quantiles": quant,
        "range50": [quant["25"]["price"], quant["75"]["price"]],
        "range80": [quant["10"]["price"], quant["90"]["price"]],
        "scenarios": scenarios,
        "touch": {"level": level, "prob": p_touch},
        "base_rate_up": base_rate,
        "models": models,
        "ridge_drivers": drivers,
        "confidence": conf,
        "status": "Validated" if gate_passed else "Experimental",
        "invalidation": invalidation,
        "data_hash": _data_hash(feat, i, use_cot, use_eia, use_usda) if with_hash else None,
        "inputs": {
            "cot": use_cot,
            "cot_observed_at": _iso(row.get("cot_observed_at")) if use_cot else None,
            "cot_known_at": _iso(row.get("cot_known_at")) if use_cot else None,
            "eia": use_eia,
            "eia_observed_at": _iso(row.get("eia_observed_at")) if use_eia else None,
            "eia_known_at": _iso(row.get("eia_known_at")) if use_eia else None,
            "usda": use_usda,
            "usda_observed_at": _iso(row.get("usda_observed_at")) if use_usda else None,
            "usda_known_at": _iso(row.get("usda_known_at")) if use_usda else None,
        },
    }
    return out


def make_forecast(df: pd.DataFrame, horizon: str, **kw) -> dict:
    """Pronostico con TODOS los datos de df (el llamador ya filtro por known_at)."""
    feat = build_features(df)
    return forecast_at(feat, len(feat) - 1, horizon, **kw)
