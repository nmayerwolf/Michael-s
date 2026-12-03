"""Tendencia: donde esta el mercado HOY (actual, 3M, 6M, 12M), con argumentos. No es un pronostico.

Reglas fijas y transparentes (sin ajuste de parametros, sin IA). Cada lectura vale entre -1 y +1:
  tecnica actual (~1 mes):  distancia a la media de 50d, momentum 21d, signo del MACD
  tecnica 3 meses:          distancia a la media de 200d, momentum 60d, cruce 50d/200d
  tecnica 6 meses:          distancia a la media de 200d, momentum 126d, cruce 50d/200d
  tecnica 12 meses:         distancia a la media de 200d, momentum 252d, cruce 50d/200d
El PUNTAJE y el estado salen solo de la tecnica. Los fundamentals (COT, EIA, USDA) se leen en la misma escala
pero son argumentos descriptivos: no suman al puntaje porque ninguno paso la prueba estadistica (Bonferroni)
para entrar. Si un dia la pasan, se incorporan al puntaje sin cambiar el resto. Todo causal: la fila i solo usa
datos conocidos en i. Las lecturas continuas se normalizan por la volatilidad (vol60) del propio mercado.

La frecuencia historica (`follow_through`) cuenta cuantas veces EL PROPIO mercado siguio la direccion de la
tendencia en el horizonte de la pestana, en muestras no solapadas, contra su tasa base. No se mezclan mercados.
De ahi sale la CONVICCION (`conviction`): "Highly likely" solo con muestra suficiente, frecuencia >= 70% y superando la correccion de
Bonferroni; "Leaning" si supera z = 2; si no, "No clear edge". Se muestra tal cual, incluso cuando no hay ventaja.
"""
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from pipeline.config import COMMODITIES, WARMUP

TERMS = {"1W": "short", "3M": "medium", "6M": "long", "12M": "year"}  # pestana de la web -> plazo de la tendencia
DAYS = {"1W": 5, "3M": 63, "6M": 126, "12M": 252}  # horizonte de validacion (dias habiles); no son los de los pronosticos
TECH = {"short": ["dist50", "mom21", "macd"], "medium": ["dist200", "mom60", "cross"],
        "long": ["dist200", "mom126", "cross"], "year": ["dist200", "mom252", "cross"]}
FUND = ["cot", "eia", "usda"]
SIDEWAYS = 0.25  # |puntaje| < 0.25 -> lateral
STRONG = 0.6  # |puntaje| >= 0.6 -> fuerte
MIN_TESTS = 30
Z_MIN = 2.0
ALPHA = 0.05
N_TESTS = len(COMMODITIES) * len(TERMS) * 2  # mercados x plazos x lado (alcista/bajista)
Z_BONFERRONI = NormalDist().inv_cdf(1 - ALPHA / N_TESTS)  # una cola
HIGH_FREQ = 0.70  # "altamente probable" exige que al menos 7 de cada 10 casos hayan seguido la tendencia


def _clip(x):
    return np.clip(x, -1.0, 1.0)


def components(feat: pd.DataFrame) -> pd.DataFrame:
    """Lecturas de -1 a +1 por fila (NaN si el dato no existe o esta vencido)."""
    v = feat["vol60"]
    out = pd.DataFrame(index=feat.index)
    out["dist50"] = _clip(feat["dist50"] / (v * math.sqrt(25)))
    out["mom21"] = _clip(feat["mom21"] / (v * math.sqrt(21)))
    out["macd"] = np.sign(feat["macd"])
    out["dist200"] = _clip(feat["dist200"] / (v * math.sqrt(100)))
    out["mom60"] = _clip(feat["mom60"] / (v * math.sqrt(60)))
    lc = np.log(feat["close"])
    out["mom126"] = _clip((lc - lc.shift(126)) / (v * math.sqrt(126)))
    out["mom252"] = _clip((lc - lc.shift(252)) / (v * math.sqrt(252)))
    out["cross"] = np.sign(feat["sma50"] - feat["sma200"])
    if "mm_rank3y" in feat.columns:  # fondos mas largos que lo usual = apoyo alcista
        out["cot"] = _clip((feat["mm_rank3y"] - 0.5) * 2)
    if "eia_dev" in feat.columns:  # inventarios por debajo de lo normal = apoyo alcista
        out["eia"] = _clip(-feat["eia_dev"] / 0.10)
    if "usda_ge" in feat.columns:  # cultivo mejor que lo usual = mas oferta = presion bajista
        ge = feat["usda_ge"]
        out["usda"] = _clip(-(ge - ge.expanding(min_periods=250).mean()) / 0.10)
    return out


def scores(comp: pd.DataFrame, term: str) -> pd.DataFrame:
    """tech, fund y score por fila para un plazo. El puntaje es solo tecnica; fund es descriptivo."""
    tech = comp[TECH[term]].mean(axis=1, skipna=False)
    cols = [c for c in FUND if c in comp.columns]
    fund = comp[cols].mean(axis=1, skipna=True) if cols else pd.Series(np.nan, index=comp.index)
    return pd.DataFrame({"tech": tech, "fund": fund, "score": tech})


def state(score: float) -> tuple[str, bool]:
    """('up' | 'down' | 'sideways', fuerte)."""
    a = abs(score)
    if not a >= SIDEWAYS:  # tambien cubre NaN (historia insuficiente): sin lectura = lateral
        return "sideways", False
    return ("up" if score > 0 else "down"), a >= STRONG


def label(st: str, strong: bool) -> str:
    return {"up": "Uptrend", "down": "Downtrend", "sideways": "Sideways"}[st] if not strong else (
        "Strong uptrend" if st == "up" else "Strong downtrend")


def _lean(x: float | None) -> str | None:
    if x is None or pd.isna(x):
        return None
    return "up" if x >= SIDEWAYS else "down" if x <= -SIDEWAYS else "flat"


def _samples(feat: pd.DataFrame, score: pd.Series, h: int) -> tuple[list[int], np.ndarray, np.ndarray]:
    """Muestras no solapadas (una cada h dias desde WARMUP): indices, puntaje y retorno logaritmico siguiente."""
    close, sc = feat["close"].to_numpy(), score.to_numpy()
    ts = [t for t in range(WARMUP, len(feat) - h, h) if not np.isnan(sc[t])]
    return ts, sc[ts], np.array([math.log(close[t + h] / close[t]) for t in ts])


def _level(z: float, freq: float) -> str:
    return "high" if (z >= Z_BONFERRONI and freq >= HIGH_FREQ) else "lean" if z >= Z_MIN else "none"


def follow_through(feat: pd.DataFrame, score: pd.Series, h: int) -> dict:
    """Backtest de la tendencia: un dato cada h dias (sin solape) desde WARMUP.

    Acierto = tendencia alcista seguida de retorno > 0, o bajista seguida de retorno < 0 (lateral no cuenta).
    Benchmark = siempre apostar a la direccion mas comun de la muestra.
    """
    ts, s, fwd = _samples(feat, score, h)
    up, down = s >= SIDEWAYS, s <= -SIDEWAYS
    n_up, n_down = int(up.sum()), int(down.sum())
    n = n_up + n_down
    res: dict = {"n": len(ts), "n_up": n_up, "n_down": n_down, "n_sideways": len(ts) - n}
    if ts and "date" in feat.columns:
        res["since"] = int(pd.Timestamp(feat["date"].iloc[ts[0]]).year)
    if len(ts) == 0 or n == 0:
        return {**res, "passed": False, "reason": "Not enough history"}
    base_up = float((fwd > 0).mean())
    base_hit = max(base_up, 1 - base_up)
    hits = int((fwd[up] > 0).sum() + (fwd[down] < 0).sum())
    hit = hits / n
    z = (hit - base_hit) / math.sqrt(max(base_hit * (1 - base_hit), 0.01) / n)  # piso: benchmark casi perfecto
    passed = n >= MIN_TESTS and z >= Z_MIN
    return {
        **res, "hit_rate": hit, "base_hit": base_hit, "base_up": base_up, "z": z,
        "up_then_higher": float((fwd[up] > 0).mean()) if n_up else None,
        "down_then_lower": float((fwd[down] < 0).mean()) if n_down else None,
        "passed": passed,
        "reason": None if passed else ("Too few trend calls" if n < MIN_TESTS else "No better than the benchmark"),
    }


def conviction(st: str, ft: dict) -> dict:
    """Cuanto respalda la historia DE ESTE mercado a su tendencia actual: level = high | lean | none | untested.

    Compara la frecuencia con que el mercado siguio ESTE estado (sube tras alcista, baja tras bajista) con la tasa
    base de ese mismo resultado. Con menos de MIN_TESTS casos es "untested", pero la frecuencia observada y la
    cantidad de casos se informan igual. Lateral no tiene conviccion. La misma regla vale para ambos lados.
    `solidity` (Low | Medium | High) resume cuanto pesa ese numero.
    """
    if st == "sideways":
        return {"level": "none", "side": None, "solidity": None}
    up = st == "up"
    n = ft.get("n_up" if up else "n_down", 0)
    p = ft.get("up_then_higher" if up else "down_then_lower")
    if p is None or not n or "base_up" not in ft:
        return {"level": "untested", "side": st, "n": 0, "solidity": "Low"}
    b = ft["base_up"] if up else 1 - ft["base_up"]
    z = (p - b) / math.sqrt(max(b * (1 - b), 0.01) / n)
    level = "untested" if n < MIN_TESTS else _level(z, p)
    return {"level": level, "side": st, "n": n, "freq": p, "base": b, "z": z, "since": ft.get("since"),
            "solidity": {"high": "High", "lean": "Medium"}.get(level, "Low")}


def drivers(feat: pd.DataFrame, comp: pd.DataFrame, term: str, kinds: dict) -> list[dict]:
    """Lecturas de la ultima fila, con el dato crudo para que la web las explique. kinds: {'eia': 'crude'|'gas'}."""
    r, c = feat.iloc[-1], comp.iloc[-1]
    lc = np.log(feat["close"])
    raw = {
        "dist50": r["dist50"], "mom21": r["mom21"], "macd": r["macd"],
        "dist200": r["dist200"], "mom60": r["mom60"], "cross": r["sma50"] / r["sma200"] - 1,
        "mom126": lc.iloc[-1] - lc.shift(126).iloc[-1], "mom252": lc.iloc[-1] - lc.shift(252).iloc[-1],
    }
    if "cot" in c.index:
        raw["cot"] = r["mm_rank3y"]
    if "eia" in c.index:
        raw["eia"] = r["eia_dev"]
    if "usda" in c.index:
        raw["usda"] = r["usda_ge"]
    out = []
    for k in [*TECH[term], *[f for f in FUND if f in c.index]]:
        if pd.isna(c[k]):
            continue
        out.append({"id": k, "kind": "fundamental" if k in FUND else "technical",
                    "vote": float(c[k]), "raw": float(raw[k]), **({"detail": kinds[k]} if k in kinds else {})})
    return out


def trend_now(feat: pd.DataFrame, cfg: dict) -> dict:
    """Tendencia por pestana ('1W' actual, '3M', '6M', '12M') con sus argumentos, su frecuencia historica y su conviccion."""
    comp = components(feat)
    kinds = {}
    if cfg.get("eia"):
        kinds["eia"] = cfg["eia"]
    if cfg.get("usda"):
        kinds["usda"] = cfg["usda"]["commodity"]
    out = {}
    for hz, term in TERMS.items():
        sc = scores(comp, term)
        last = sc.iloc[-1]
        ft = follow_through(feat, sc["score"], DAYS[hz])
        st, strong = state(float(last["score"]))
        tech, fund = float(last["tech"]), None if pd.isna(last["fund"]) else float(last["fund"])
        out[hz] = {
            "term": term, "horizon": hz, "state": st, "strong": strong, "label": label(st, strong),
            "score": float(last["score"]), "tech": tech, "fund": fund,
            "tech_lean": _lean(tech), "fund_lean": _lean(fund),
            "disagree": bool(fund is not None and _lean(tech) in ("up", "down") and _lean(fund) in ("up", "down")
                             and _lean(tech) != _lean(fund)),
            "drivers": drivers(feat, comp, term, kinds),
            "follow_through": ft,
            "conviction": conviction(st, ft),
        }
    return out
