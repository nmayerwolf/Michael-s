"""Backtest walk-forward por mercado y horizonte.

- El pronostico en t se entrena solo con retornos ya observados en t (purga: la ventana del
  objetivo de entrenamiento termina antes de t) y ademas se deja un embargo igual al horizonte.
- Se evalua en muestras NO solapadas: un pronostico cada h dias habiles.
- Referencias: caminata aleatoria (error) y tasa base historica (direccion y probabilidad).

Compuerta de habilidad ("convincente"): al menos MIN_TESTS pronosticos, mejora media del
Brier vs tasa base con estadistico t >= 2, RMSE no peor que la caminata aleatoria y acierto
direccional no peor que la tasa base. Si falla, el pronostico queda "Experimental" y la
confianza limitada a "Baja".
"""
import math
from itertools import pairwise

import numpy as np
import pandas as pd

from pipeline import forecast as fc
from pipeline.config import HORIZONS, MIN_TRAIN_ROWS

MIN_TESTS = 30
T_MIN = 2.0
SKILL_FULL = 0.05  # skill de Brier que da componente de confianza = 1
BINS = [0.0, 0.4, 0.5, 0.6, 1.0001]


def run_backtest(df: pd.DataFrame, horizon: str, feat: pd.DataFrame | None = None) -> dict:
    h = HORIZONS[horizon]
    feat = fc.build_features(df) if feat is None else feat
    close = feat["close"].to_numpy()
    n = len(feat)
    rows = []
    for t in range(MIN_TRAIN_ROWS, n - h, h):  # pasos de h: ventanas de objetivo sin solape
        f = fc.forecast_at(feat, t, horizon, embargo=h, with_hash=False)
        real = math.log(close[t + h] / close[t])
        rows.append(
            {
                "date": pd.Timestamp(feat["date"].iloc[t]),
                "mu": f["exp_log_return"],
                "p_up": f["p_up"],
                "p_base": f["base_rate_up"],
                "real": real,
                "lo": f["range80"][0],
                "hi": f["range80"][1],
                "price_real": close[t + h],
            }
        )
    return summarize(pd.DataFrame(rows))


def summarize(r: pd.DataFrame) -> dict:
    n = len(r)
    if n == 0:
        return {"n": 0, "gate": {"passed": False, "reasons": ["sin pronosticos evaluables"]},
                "skill_component": 0.0}
    up = (r["real"] > 0).astype(float)
    hit = float(((r["mu"] > 0) == (r["real"] > 0)).mean())
    hit_base = float(((r["p_base"] > 0.5) == (r["real"] > 0)).mean())
    b_ens = (r["p_up"] - up) ** 2
    b_base = (r["p_base"] - up) ** 2
    diff = b_base - b_ens  # > 0: el conjunto es mejor que la tasa base
    se = diff.std(ddof=1) / math.sqrt(n) if n > 1 else float("nan")
    t_stat = float(diff.mean() / se) if se and se > 0 else 0.0
    skill = float(1 - b_ens.mean() / b_base.mean())
    rmse = float(np.sqrt((r["mu"] - r["real"]).pow(2).mean()))
    rmse_rw = float(np.sqrt(r["real"].pow(2).mean()))
    cal = []
    for lo, hi in pairwise(BINS):
        m = (r["p_up"] >= lo) & (r["p_up"] < hi)
        if m.any():
            cal.append({"bin": f"{lo:.1f}-{min(hi, 1.0):.1f}", "n": int(m.sum()),
                        "mean_pred": float(r.loc[m, "p_up"].mean()),
                        "observed": float(up[m].mean())})
    reasons = []
    if n < MIN_TESTS:
        reasons.append(f"only {n} forecasts tested (minimum {MIN_TESTS})")
    if t_stat < T_MIN:
        reasons.append("Brier improvement over base rate is not statistically convincing")
    if rmse > rmse_rw:
        reasons.append("RMSE worse than random walk")
    if hit < hit_base:
        reasons.append("direction hit rate below base rate")
    return {
        "n": n,
        "first_date": r["date"].iloc[0].date().isoformat(),
        "last_date": r["date"].iloc[-1].date().isoformat(),
        "hit_rate": hit,
        "hit_rate_base": hit_base,
        "mae": float((r["mu"] - r["real"]).abs().mean()),
        "mae_rw": float(r["real"].abs().mean()),
        "rmse": rmse,
        "rmse_rw": rmse_rw,
        "brier": float(b_ens.mean()),
        "brier_base": float(b_base.mean()),
        "brier_skill": skill,
        "t_stat": t_stat,
        "coverage80": float(((r["price_real"] >= r["lo"]) & (r["price_real"] <= r["hi"])).mean()),
        "calibration": cal,
        "gate": {"passed": not reasons, "reasons": reasons},
        "skill_component": float(np.clip(skill / SKILL_FULL, 0, 1)),
    }
