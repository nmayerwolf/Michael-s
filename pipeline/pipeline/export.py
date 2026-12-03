"""Export de JSON para la web (leidos en build time). Todo determinista: sin hora de reloj.

  meta.json               fecha de datos, modo sample, version del modelo
  index.json              grupos -> mercados (tarjetas) + titulares del Overview
  commodity/<id>.json     detalle de un mercado (vistas Simple y Profesional)
  track_record.json       conteos, integridad del registro, tabla, calibracion, recientes
"""
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from pipeline import indicators as ind
from pipeline import ledger, texts, trend, trend_ledger
from pipeline.backtest import MIN_TESTS
from pipeline.config import GROUPS, HORIZONS, MODEL_VERSION
from pipeline.usda import STALE_DAYS

RANK_WEEKS = 156
SERIES_ROWS = 504  # ~2 anios de dias habiles para los graficos
SPARK_ROWS = 60
GROUP_NAMES = {"agriculture": "Agriculture", "energy": "Energy", "metals": "Metals"}
GROUP_BLURB = {
    "agriculture": "Grains and oilseeds. Pick a market to see the story, the outlook and how reliable it is.",
    "energy": "Oil and natural gas. Pick a market to see the story, the outlook and how reliable it is.",
    "metals": "Precious and industrial metals. Pick a market to see the story, the outlook and how reliable it is.",
}


def clean(o):
    """A tipos JSON puros: numpy -> python, floats redondeados, NaN/inf -> None."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return round(v, 6) if math.isfinite(v) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return o.date().isoformat()
    return o


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(obj), allow_nan=False, separators=(",", ":")), encoding="utf-8")


def fan(f: dict) -> list[dict]:
    """Cono de incertidumbre dia a dia: media y desvio escalan con t/h y sqrt(t/h)."""
    h, p0 = f["horizon_days"], f["last_close"]
    mu, sg = f["exp_log_return"], f["sigma_h"]
    z = {k: NormalDist().inv_cdf(q) for k, q in (("lo80", 0.10), ("hi80", 0.90),
                                                 ("lo50", 0.25), ("hi50", 0.75))}
    out = []
    for t in range(h + 1):
        m, s = mu * t / h, sg * math.sqrt(t / h)
        out.append({"t": t, "median": p0 * math.exp(m),
                    **{k: p0 * math.exp(m + v * s) for k, v in z.items()}})
    return out


def scenario_paths(f: dict) -> dict:
    """Precio representativo de cada camino: la mediana dentro de su region de probabilidad."""
    d = NormalDist(f["exp_log_return"], f["sigma_h"])
    sc = f["scenarios"]
    bear, base, bull = (sc[k]["prob_pct"] / 100 for k in ("bear", "base", "bull"))
    qs = {"higher": 1 - bull / 2, "flat": bear + base / 2, "lower": bear / 2}
    pct = {"higher": sc["bull"]["prob_pct"], "flat": sc["base"]["prob_pct"],
           "lower": sc["bear"]["prob_pct"]}
    res = {}
    for k, q in qs.items():
        price = f["last_close"] * math.exp(d.inv_cdf(min(max(q, 0.001), 0.999)))
        res[k] = {"prob_pct": pct[k], "price": price, "change": price / f["last_close"] - 1}
    return res


def market_stats(feat: pd.DataFrame) -> dict:
    c, r = feat["close"], feat.iloc[-1]
    return {
        "ret42": float(np.log(c.iloc[-1] / c.iloc[-43])),
        "dist50": float(r["dist50"]), "dist200": float(r["dist200"]),
        "mom21": float(r["mom21"]), "vol60": float(r["vol60"]),
    }


def cot_block(cot: pd.DataFrame | None, cf: pd.DataFrame | None, cmps: dict, used: dict) -> dict:
    """Contexto de posicionamiento (CFTC) + resultado de la prueba con/sin COT por horizonte."""
    if cot is None or cf is None:
        return {"cot": {"status": "unavailable"}}
    last = cf.iloc[-1]
    hist = cf.iloc[-RANK_WEEKS:]
    rank = None if pd.isna(last["mm_rank3y"]) else float(last["mm_rank3y"])
    return {"cot": {
        "status": "ok",
        "observed_at": pd.Timestamp(last["cot_observed_at"]).date().isoformat(),
        "known_at": pd.Timestamp(last["cot_known_at"]).date().isoformat(),
        "mm_net_oi": float(last["mm_net_oi"]), "mm_rank3y": rank,
        "mm_chg4w": None if pd.isna(last["mm_chg4w"]) else float(last["mm_chg4w"]),
        "pm_net_oi": float(last["pm_net_oi"]),
        "sentence": texts.positioning(rank),
        "history": {"date": [d.date().isoformat() for d in hist["cot_observed_at"]],
                    "mm_net_oi": hist["mm_net_oi"].tolist()},
        "used_in_model": used, "ablation": cmps,
    }}


def eia_block(kind: str, eia: pd.DataFrame | None, ef: pd.DataFrame | None, cmps: dict, used: dict) -> dict:
    """Contexto de inventarios (EIA) + resultado de la prueba con/sin EIA por horizonte."""
    if eia is None or ef is None:
        return {"status": "unavailable", "kind": kind}
    last = ef.iloc[-1]
    hist = ef.iloc[-RANK_WEEKS:]
    dev = None if pd.isna(last["eia_dev"]) else float(last["eia_dev"])
    ok = hist["eia_dev"].notna()
    return {
        "status": "ok", "kind": kind,
        "observed_at": pd.Timestamp(last["eia_observed_at"]).date().isoformat(),
        "known_at": pd.Timestamp(last["eia_known_at"]).date().isoformat(),
        "value": float(last["eia_value"]), "dev": dev,
        "sentence": texts.inventories(kind, dev),
        "history": {"date": [d.date().isoformat() for d in hist.loc[ok, "eia_observed_at"]],
                    "dev": hist.loc[ok, "eia_dev"].tolist()},
        "used_in_model": used, "ablation": cmps,
    }


def usda_block(commodity: str, usda: pd.DataFrame | None, uf: pd.DataFrame | None, as_of: pd.Timestamp,
               cmps: dict, used: dict) -> dict:
    """Contexto de condicion de cultivos (USDA) + resultado de la prueba con/sin USDA por horizonte."""
    if usda is None or uf is None:
        return {"status": "unavailable", "commodity": commodity}
    last = uf.iloc[-1]
    fresh = (pd.Timestamp(as_of) - pd.Timestamp(last["usda_known_at"])).days <= STALE_DAYS
    season = uf.iloc[-60:]
    return {
        "status": "ok", "commodity": commodity, "fresh": bool(fresh),
        "observed_at": pd.Timestamp(last["usda_observed_at"]).date().isoformat(),
        "known_at": pd.Timestamp(last["usda_known_at"]).date().isoformat(),
        "ge": float(last["usda_ge"]),
        "sentence": texts.crop_condition(commodity, float(last["usda_ge"]), fresh),
        "history": {"date": [d.date().isoformat() for d in season["usda_observed_at"]],
                    "ge": season["usda_ge"].tolist()},
        "used_in_model": used, "ablation": cmps,
    }


def build_market(key: str, cfg: dict, df: pd.DataFrame, feat: pd.DataFrame,
                 fcs: dict, bts: dict, fundamentals: dict | None = None,
                 price_adjustment: dict | None = None,
                 context_items: list[dict] | None = None) -> tuple[dict, dict]:
    """Devuelve (detalle JSON, resumen interno para indice/titulares)."""
    c = df["close"]
    last, prev = float(c.iloc[-1]), float(c.iloc[-2])
    if "close_raw" in df.columns:  # variacion del dia tal como cotiza (incluye el salto de contrato, si lo hay)
        prev = float(df["close_raw"].iloc[-2])
    stats = market_stats(feat)
    cot = (fundamentals or {}).get("cot", {})
    eia = (fundamentals or {}).get("eia", {})
    story = texts.story(cfg["name"], cfg["group"], stats, cot.get("mm_rank3y"),
                        eia.get("sentence"), (fundamentals or {}).get("usda", {}).get("sentence"))
    tr = trend.trend_now(feat, cfg)
    for h in trend.TERMS:  # textos de la tendencia (plantillas) pegados a cada lectura; 4 plazos
        tr[h]["text"] = texts.trend_texts(cfg["name"], tr[h])
        for d in tr[h]["drivers"]:
            d["text"] = texts.driver_text(d)
    per_h = {}
    for h in HORIZONS:
        f = fcs[h]
        per_h[h] = {"forecast": f, "fan": fan(f), "backtest": bts[h],
                    "simple": texts.horizon_texts(f, bts[h], cfg["group"], scenario_paths(f))}
    tail = feat.iloc[-SERIES_ROWS:]
    series = {
        "date": [d.date().isoformat() for d in tail["date"]],
        **{k: tail[k].tolist() for k in ("close", "sma50", "sma200", "rsi14", "macd_hist")},
    }
    head = {
        "id": key, "name": cfg["name"], "group": cfg["group"], "unit": cfg["unit"],
        "last_close": last, "change_pct": last / prev - 1,
        "last_date": pd.Timestamp(df["date"].iloc[-1]).date().isoformat(),
    }
    detail = {**head, "story": story, "horizons": per_h, "trend": tr, "series": series,
              "seasonality": ind.seasonality(df), "fundamentals": fundamentals or {"cot": {"status": "unavailable"}}}
    # clima y macro: contexto con fecha propia; no suma a la tendencia ni al modelo
    detail["context"] = [{**c, "text": texts.context_text(c)} for c in context_items or []]
    if price_adjustment:  # serie historica ajustada por cambios de contrato (ver rolls.py)
        detail["price_adjustment"] = price_adjustment
    summary = {
        **head, "spark": [float(x) for x in c.iloc[-SPARK_ROWS:]],
        "pro": {h: {"exp_return": fcs[h]["exp_return"], "range80": fcs[h]["range80"], "sigma_h": fcs[h]["sigma_h"],
                    "status": fcs[h]["status"], "n_tested": bts[h]["n"], "brier_skill": bts[h].get("brier_skill"),
                    "hit_rate": bts[h].get("hit_rate"), "gate_passed": bool(bts[h]["gate"]["passed"])}
                for h in HORIZONS},
        "trend": {h: {**{k: tr[h][k] for k in ("state", "strong", "label", "score", "tech_lean", "fund_lean", "disagree")},
                      "verdict": tr[h]["text"]["verdict"], "conviction": tr[h]["conviction"]["level"],
                      "solidity": tr[h]["conviction"].get("solidity")}
                  for h in trend.TERMS},
        "outlook": {h: {"direction": fcs[h]["direction"],
                        "confidence": fcs[h]["confidence"]["level"],
                        "p_up": fcs[h]["p_up"]} for h in HORIZONS},
        "trend_full": tr, "dist50": stats["dist50"], "forecast3m": fcs["3M"], "backtest": bts,
    }
    return detail, summary


def build_index(summaries: list[dict]) -> dict:
    groups = []
    for g in GROUPS:
        ms = [s for s in summaries if s["group"] == g]
        if not ms:
            continue
        cards = [{k: v for k, v in s.items() if k not in ("forecast3m", "backtest", "dist50", "trend_full")}
                 for s in ms]
        groups.append({"id": g, "name": GROUP_NAMES[g], "blurb": GROUP_BLURB[g], "markets": cards})
    return {"groups": groups, "headlines": texts.overview(summaries)}


def _status(bt: dict) -> str:
    if bt["gate"]["passed"]:
        return "Edge shown in testing"
    return "Too early to tell" if bt["n"] < MIN_TESTS else "No proven edge"


def _result_label(o: dict | None) -> str:
    if o is None:
        return "Pending"
    if o["direction_hit"]:
        return "Flat, as expected" if o["realized_direction"] == "neutral" else "Right direction"
    return "Wrong direction"


def build_track_record(summaries: list[dict], fc_path: Path, out_path: Path, as_of: str) -> dict:
    fcs, outs = ledger.read(fc_path), ledger.read(out_path)
    superseded = {e["supersedes_id"] for e in fcs if e.get("supersedes_id")}
    live = [e for e in fcs if e["id"] not in superseded]
    by_fid = {o["forecast_id"]: o for o in outs}
    errors = ledger.verify(fc_path) + ledger.verify(out_path)
    last_hash = fcs[-1]["content_hash"] if fcs else ""
    rows = []
    for s in summaries:
        for h in HORIZONS:
            bt = s["backtest"][h]
            rows.append({
                "market": s["name"], "market_id": s["id"], "horizon": h,
                "tested": bt["n"], "hit_rate": bt.get("hit_rate"),
                "hit_rate_base": bt.get("hit_rate_base"), "brier_skill": bt.get("brier_skill"),
                "status": _status(bt),
            })
    calib = {}
    for h in HORIZONS:
        agg: dict[str, dict] = {}
        for s in summaries:
            for b in s["backtest"][h].get("calibration", []):
                a = agg.setdefault(b["bin"], {"n": 0, "pred": 0.0, "obs": 0.0})
                a["n"] += b["n"]
                a["pred"] += b["n"] * b["mean_pred"]
                a["obs"] += b["n"] * b["observed"]
        calib[h] = [{"bin": k, "n": a["n"], "mean_pred": a["pred"] / a["n"],
                     "observed": a["obs"] / a["n"]} for k, a in sorted(agg.items()) if a["n"]]
    names = {s["id"]: s["name"] for s in summaries}
    recent = []
    for e in sorted(live, key=lambda e: (e["forecast"]["last_data_date"], e["id"]), reverse=True)[:15]:
        f = e["forecast"]
        recent.append({
            "issued": f["last_data_date"], "market": names.get(e["market"], e["market"]),
            "horizon": e["horizon"], "outlook": f["direction"], "p_up": f["p_up"],
            "result": _result_label(by_fid.get(e["id"])),
        })
    n_pairs = len(rows)
    return {
        "issued": len(live), "resolved": len(outs),
        "beating": sum(1 for r in rows if r["status"] == "Edge shown in testing"),
        "pairs": n_pairs,
        "integrity": {"ok": not errors, "errors": errors[:5], "lines": len(fcs),
                      "fingerprint": (last_hash[:4] + "…" + last_hash[-4:]) if last_hash else "",
                      "checked_on": as_of},
        "table": rows, "calibration": calib, "recent": recent,
        "trends": trend_ledger.summary(fc_path.parent, names),
    }


def write_all(out_dir: Path, markets: list[tuple[dict, dict]], fc_path: Path, out_path: Path,
              sample: bool, news: list[dict] | None = None) -> None:
    details = [m[0] for m in markets]
    summaries = [m[1] for m in markets]
    as_of = max(d["last_date"] for d in details)
    generated = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")  # cuando corrio el pipeline (se muestra en la web)
    write_json(out_dir / "meta.json", {"sample": sample, "as_of": as_of, "generated_at": generated,
                                       "model_version": MODEL_VERSION, "markets": len(details)})
    # titulares: contexto externo, fuera del modelo y del registro (ver news.py)
    write_json(out_dir / "news.json", {"status": "ok", "generated_at": generated, "items": news}
               if news else {"status": "unavailable", "generated_at": generated, "items": []})
    write_json(out_dir / "index.json", build_index(summaries))
    for d in details:
        write_json(out_dir / "commodity" / f"{d['id']}.json", d)
    write_json(out_dir / "track_record.json", build_track_record(summaries, fc_path, out_path, as_of))
