"""Registro SOLO-ANEXAR de las tendencias publicadas y de lo que paso despues.

Mismo formato encadenado que el registro de pronosticos (ver ledger.py): `data/ledger/trends.jsonl` guarda, por
mercado, plazo y fecha de datos, la tendencia que se mostro ese dia; `trend_outcomes.jsonl` guarda el resultado
cuando pasan las ruedas del plazo. Nunca se edita una linea; si la fuente reescribe el ultimo cierre se anexa una
correccion con `supersedes_id`. Solo numeros y estados de reglas fijas (nada de texto).
"""
import math
from pathlib import Path

import pandas as pd

from pipeline import ledger, trend

RULES_VERSION = "t1"  # subir si cambian las reglas de trend.py, para no mezclar resultados de reglas distintas
FILES = ("trends.jsonl", "trend_outcomes.jsonl")


def _num(x):
    return None if x is None or pd.isna(x) else float(x)


def _slim(t: dict, data_date: str, last_close: float) -> dict:
    c = t["conviction"]
    return {
        "rules": RULES_VERSION, "data_date": data_date, "last_close": float(last_close),
        "days": trend.DAYS[t["horizon"]], "state": t["state"], "strong": bool(t["strong"]),
        "score": _num(t["score"]), "fund": _num(t["fund"]), "level": c["level"],
        "freq": _num(c.get("freq")), "base": _num(c.get("base")), "n": c.get("n"),
    }


def _current(entries: list[dict]) -> list[dict]:
    superseded = {e["supersedes_id"] for e in entries if e.get("supersedes_id")}
    return [e for e in entries if e["id"] not in superseded]


def record(path: Path, market: str, trends: dict, data_date: str, last_close: float) -> int:
    """Anexa las tendencias de un mercado para una fecha. Idempotente; devuelve cuantas lineas agrego."""
    entries = ledger.read(path)
    live = {e["id"].split("~")[0]: e for e in _current(entries)}
    added = 0
    for hz, t in trends.items():
        base_id = f"trend:{market}:{hz}:{data_date}"
        old = live.get(base_id)
        if old and abs(last_close / old["trend"]["last_close"] - 1) <= ledger.REVISION_TOL:
            continue
        line = {"kind": "trend", "id": base_id, "market": market, "horizon": hz, "supersedes_id": None,
                "trend": _slim(t, data_date, last_close)}
        if old:
            k = 2
            ids = {e["id"] for e in entries}
            while f"{base_id}~{k}" in ids:
                k += 1
            line.update(id=f"{base_id}~{k}", supersedes_id=old["id"])
        ledger.append(path, line)
        added += 1
    return added


def resolve(path: Path, out_path: Path, prices: dict[str, pd.DataFrame]) -> int:
    """Anexa el resultado de cada tendencia cuyo plazo ya paso (en ruedas, como en la historia de trend.py)."""
    done = {o["trend_id"] for o in ledger.read(out_path)}
    added = 0
    for e in _current(ledger.read(path)):
        if e["id"] in done or e["market"] not in prices:
            continue
        t, df = e["trend"], prices[e["market"]].reset_index(drop=True)
        at = df.index[pd.to_datetime(df["date"]) == pd.Timestamp(t["data_date"])]
        if len(at) == 0 or at[0] + t["days"] >= len(df):
            continue
        i, j = int(at[0]), int(at[0]) + t["days"]
        # cociente dentro de la misma serie: no cuenta los saltos de contrato ya neutralizados
        ret = math.log(float(df["close"].iloc[j]) / float(df["close"].iloc[i]))
        followed = None if t["state"] == "sideways" else bool(ret > 0 if t["state"] == "up" else ret < 0)
        ledger.append(out_path, {
            "kind": "trend_outcome", "id": "outcome:" + e["id"], "trend_id": e["id"], "market": e["market"],
            "horizon": e["horizon"], "resolved_on": pd.Timestamp(df["date"].iloc[j]).date().isoformat(),
            "state": t["state"], "realized_log_return": ret, "followed": followed,
        })
        added += 1
    return added


def verify(base: Path) -> list[str]:
    return [err for f in FILES for err in ledger.verify(base / f)]


def summary(base: Path, names: dict[str, str]) -> dict:
    """Resumen para Track record. Las tendencias se anotan a diario y se pisan entre si: para medir aciertos se
    cuentan solo llamadas separadas por al menos un plazo entero (por mercado), que no comparten dias."""
    entries = ledger.read(base / FILES[0])
    live = _current(entries)
    outcomes = {o["trend_id"]: o for o in ledger.read(base / FILES[1])}
    rows = []
    for hz in trend.TERMS:
        calls = [e for e in live if e["horizon"] == hz]
        hits = counted = 0
        usual = 0.0
        last_end: dict[str, str] = {}
        for e in sorted(calls, key=lambda e: e["trend"]["data_date"]):
            o = outcomes.get(e["id"])
            t = e["trend"]
            if o is None or o["followed"] is None or t["data_date"] < last_end.get(e["market"], ""):
                continue
            last_end[e["market"]] = o["resolved_on"]
            counted += 1
            hits += o["followed"]
            usual += t["base"] if t["base"] is not None else 0.5
        rows.append({
            "horizon": hz, "recorded": len(calls), "resolved": sum(1 for e in calls if e["id"] in outcomes),
            "independent": counted, "followed": hits / counted if counted else None,
            "usual": usual / counted if counted else None,
        })
    dates = sorted({e["trend"]["data_date"] for e in live})
    latest: dict[str, dict] = {}
    for e in sorted(live, key=lambda e: e["trend"]["data_date"]):
        m = latest.setdefault(e["market"], {"market": names.get(e["market"], e["market"]), "market_id": e["market"],
                                            "date": "", "states": {}})
        if e["trend"]["data_date"] > m["date"]:
            m["date"], m["states"] = e["trend"]["data_date"], {}
        m["states"][e["horizon"]] = e["trend"]["state"]
    errors = verify(base)
    fp = entries[-1]["content_hash"] if entries else ""
    return {
        "recorded": len(live), "since": dates[0] if dates else None, "rows": rows,
        "latest": [latest[k] for k in names if k in latest],
        "integrity": {"ok": not errors, "errors": errors[:5], "lines": len(entries),
                      "fingerprint": (fp[:4] + "…" + fp[-4:]) if fp else ""},
    }
