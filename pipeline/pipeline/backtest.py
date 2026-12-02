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
from statistics import NormalDist

import numpy as np
import pandas as pd

from pipeline import forecast as fc
from pipeline.config import COMMODITIES, HORIZONS, MIN_TRAIN_ROWS

MIN_TESTS = 30
T_MIN = 2.0
ALPHA = 0.05  # nivel de significancia (una cola: la fuente extra MEJORA) antes de corregir


def n_tests() -> int:
    """Comparaciones con/sin fuente extra por corrida completa: COT en todos, EIA y USDA donde aplican."""
    return sum(len(HORIZONS) * (1 + bool(c.get("eia")) + bool(c.get("usda"))) for c in COMMODITIES.values())


def t_needed(n: int) -> float:
    """Umbral de t con correccion de Bonferroni (alpha / n_tests, cantidad fija: no depende de --only).

    Cuantil normal con la correccion de Cornish-Fisher por grados de libertad (n - 1); es la regla que
    reemplaza al t >= 3 fijo: con pocas muestras el umbral sube solo.
    """
    z = NormalDist().inv_cdf(1 - ALPHA / n_tests())
    return z + (z**3 + z) / (4 * max(n - 1, 1))
SKILL_FULL = 0.05  # skill de Brier que da componente de confianza = 1
BINS = [0.0, 0.4, 0.5, 0.6, 1.0001]


def _rows(feat: pd.DataFrame, horizon: str, t0: int, use_cot: bool, use_eia: bool = False,
          use_usda: bool = False, fresh: bool = False) -> pd.DataFrame:
    """Un pronostico cada h dias desde t0 (ventanas de objetivo sin solape), con embargo = h."""
    h = HORIZONS[horizon]
    close = feat["close"].to_numpy()
    rows = []
    ok = feat["usda_ge_chg2w"].notna().to_numpy() if fresh else None
    for t in range(t0, len(feat) - h, h):
        if ok is not None and not ok[t]:
            continue  # fuera de campaña: el modelo con USDA no pronostica (ambos lados de la ablacion saltan igual)
        f = fc.forecast_at(feat, t, horizon, embargo=h, with_hash=False, use_cot=use_cot, use_eia=use_eia,
                           use_usda=use_usda)
        rows.append(
            {
                "t": t,
                "date": pd.Timestamp(feat["date"].iloc[t]),
                "mu": f["exp_log_return"],
                "p_up": f["p_up"],
                "p_base": f["base_rate_up"],
                "real": math.log(close[t + h] / close[t]),
                "lo": f["range80"][0],
                "hi": f["range80"][1],
                "price_real": close[t + h],
            }
        )
    return pd.DataFrame(rows)


def _start(feat: pd.DataFrame, horizon: str, col: str) -> int | None:
    """Primer t en que un modelo con features extra puede entrenarse (features + 250 filas)."""
    if col not in feat.columns or feat[col].notna().sum() == 0:
        return None
    first = int(np.argmax(feat[col].notna().to_numpy()))
    return max(MIN_TRAIN_ROWS, first + fc.WARMUP + 250 + 2 * HORIZONS[horizon] + 5)


def cot_start(feat: pd.DataFrame, horizon: str) -> int | None:
    return _start(feat, horizon, "mm_rank3y")


def eia_start(feat: pd.DataFrame, horizon: str) -> int | None:
    return _start(feat, horizon, "eia_dev_chg4w")


def usda_start(feat: pd.DataFrame, horizon: str) -> int | None:
    """Los datos de USDA solo existen en campaña: hay que juntar 250 filas validas de entrenamiento."""
    col = "usda_ge_chg2w"
    if col not in feat.columns or feat[col].notna().sum() < 400:
        return None
    valid = feat[[col, *fc.FEATURES]].notna().all(axis=1).to_numpy().copy()
    valid[: fc.WARMUP] = False
    cum = valid.cumsum()
    first = int(np.argmax(cum >= 255))
    return max(MIN_TRAIN_ROWS, first + 2 * HORIZONS[horizon] + 5)


def run_backtest(
    df: pd.DataFrame, horizon: str, feat: pd.DataFrame | None = None,
    use_cot: bool = False, use_eia: bool = False, use_usda: bool = False,
) -> dict:
    feat = fc.build_features(df) if feat is None else feat
    t0 = MIN_TRAIN_ROWS
    if use_cot:
        t0 = max(t0, cot_start(feat, horizon) or 0)
    if use_eia:
        t0 = max(t0, eia_start(feat, horizon) or 0)
    if use_usda:
        t0 = max(t0, usda_start(feat, horizon) or 0)
    return summarize(_rows(feat, horizon, t0, use_cot, use_eia, use_usda, fresh=use_usda))


def compare_extra(feat: pd.DataFrame, horizon: str, source: str = "cot") -> dict:
    """Ablacion pareada: el mismo Ridge SIN y CON una fuente extra (cot | eia), en las mismas fechas.

    Se adopta solo si mejora de forma convincente (Brier, t >= t_needed(n): Bonferroni sobre todas las
    comparaciones de la corrida) y sin empeorar RMSE.
    """
    t0 = {"cot": cot_start, "eia": eia_start, "usda": usda_start}[source](feat, horizon)
    if t0 is None:
        return {"available": False, "adopt": False, "reasons": [f"no {source.upper()} data"]}
    fresh = source == "usda"
    a = _rows(feat, horizon, t0, False, fresh=fresh)
    b = _rows(feat, horizon, t0, source == "cot", source == "eia", source == "usda", fresh=fresh)
    n = len(a)
    up = (a["real"] > 0).astype(float)
    diff = (a["p_up"] - up) ** 2 - (b["p_up"] - up) ** 2  # > 0: con COT es mejor
    se = diff.std(ddof=1) / math.sqrt(n) if n > 1 else float("nan")
    t_stat = float(diff.mean() / se) if se and se > 0 else 0.0
    rmse_a = float(np.sqrt((a["mu"] - a["real"]).pow(2).mean()))
    rmse_b = float(np.sqrt((b["mu"] - b["real"]).pow(2).mean()))
    brier_a, brier_b = float(((a["p_up"] - up) ** 2).mean()), float(((b["p_up"] - up) ** 2).mean())
    reasons = []
    if n < MIN_TESTS:
        reasons.append(f"only {n} forecasts tested (minimum {MIN_TESTS})")
    need = t_needed(n)
    if t_stat < need:
        reasons.append(
            f"improvement is not convincing after correcting for {n_tests()} comparisons "
            f"(t = {t_stat:.1f}, needs {need:.1f})"
        )
    if rmse_b > rmse_a:
        reasons.append(f"RMSE gets worse with {source.upper()} data")
    return {
        "available": True,
        "n": n,
        "first_date": a["date"].iloc[0].date().isoformat(),
        "brier_without": brier_a,
        "brier_with": brier_b,
        "brier_change": (brier_a - brier_b) / brier_a,  # > 0: mejora relativa con COT
        "t_stat": t_stat,
        "t_needed": need,
        "rmse_without": rmse_a,
        "rmse_with": rmse_b,
        "hit_without": float(((a["mu"] > 0) == (a["real"] > 0)).mean()),
        "hit_with": float(((b["mu"] > 0) == (b["real"] > 0)).mean()),
        "adopt": not reasons,
        "reasons": reasons,
    }




def compare_cot(feat: pd.DataFrame, horizon: str) -> dict:
    return compare_extra(feat, horizon, "cot")


def compare_eia(feat: pd.DataFrame, horizon: str) -> dict:
    return compare_extra(feat, horizon, "eia")


def compare_usda(feat: pd.DataFrame, horizon: str) -> dict:
    return compare_extra(feat, horizon, "usda")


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
