"""Registro de pronosticos SOLO-ANEXAR con hash encadenado (SHA-256).

Cada linea JSON lleva `prev_hash` (content_hash de la linea anterior; la primera usa GENESIS)
y `content_hash` (hash del resto de la linea). Nunca se edita ni se borra una linea: una
correccion es una linea nueva con `supersedes_id`. Los resultados al vencimiento van en un
archivo aparte (outcomes.jsonl) con el mismo formato.
"""
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from pipeline.config import DEAD_BAND

GENESIS = "0" * 64

# Solo numeros producidos por modelos (nada de texto libre ni de IA) y lo necesario para evaluar.
SLIM_KEYS = [
    "model_version", "horizon", "horizon_days", "as_of", "last_data_date", "target_date",
    "last_close", "direction", "p_up", "p_down", "exp_log_return", "exp_return", "exp_price",
    "sigma_h", "quantiles", "range80", "scenarios", "touch", "status", "data_hash", "inputs",
]


def _canon(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "content_hash"}
    return hashlib.sha256(_canon(body).encode("utf-8")).hexdigest()


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def append(path: Path, record: dict) -> dict:
    """Anexa una linea encadenada. Falla si el id ya existe."""
    entries = read(path)
    if any(e["id"] == record["id"] for e in entries):
        raise ValueError(f"id duplicado en el registro: {record['id']}")
    entry = dict(record)
    entry["prev_hash"] = entries[-1]["content_hash"] if entries else GENESIS
    entry["content_hash"] = _hash(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:  # modo "a": nunca se reescribe lo anterior
        fh.write(_canon(entry) + "\n")
    return entry


def verify(path: Path) -> list[str]:
    """Devuelve la lista de errores de la cadena (vacia = integra)."""
    errors: list[str] = []
    prev = GENESIS
    seen: set[str] = set()
    for n, e in enumerate(read(path), start=1):
        if e.get("prev_hash") != prev:
            errors.append(f"linea {n}: prev_hash no coincide (cadena rota o linea alterada/borrada)")
        if e.get("content_hash") != _hash(e):
            errors.append(f"linea {n}: content_hash no coincide (contenido alterado)")
        if e.get("id") in seen:
            errors.append(f"linea {n}: id duplicado {e.get('id')}")
        sup = e.get("supersedes_id")
        if sup and sup not in seen:
            errors.append(f"linea {n}: supersedes_id {sup} no existe antes")
        seen.add(e.get("id"))
        prev = e.get("content_hash", "")
    return errors


def slim(forecast: dict) -> dict:
    return {k: forecast[k] for k in SLIM_KEYS}


def forecast_id(market: str, forecast: dict) -> str:
    return f"{market}:{forecast['horizon']}:{forecast['last_data_date']}"


def add_forecast(path: Path, market: str, forecast: dict) -> dict | None:
    """Registra un pronostico. Idempotente: si ya existe esa fecha para el mercado, no hace nada."""
    fid = forecast_id(market, forecast)
    if any(e["id"] == fid or e["id"].startswith(fid + "~") for e in read(path)):
        return None
    return append(path, {"kind": "forecast", "id": fid, "market": market,
                         "horizon": forecast["horizon"], "supersedes_id": None,
                         "forecast": slim(forecast)})


REVISION_TOL = 0.001  # 0.1%: diferencias menores en el ultimo cierre se consideran ruido de redondeo


def add_or_correct(path: Path, market: str, forecast: dict) -> tuple[str, dict | None]:
    """Registra el pronostico; si la fuente reescribio el ultimo cierre de esa fecha, lo CORRIGE.

    Devuelve (estado, linea): "new" | "same" | "corrected". Una correccion es una linea nueva con
    `supersedes_id` (la anterior queda intacta). Se compara el ultimo cierre, que el ajuste por rolls no toca.
    """
    fid = forecast_id(market, forecast)
    entries = read(path)
    superseded = {e["supersedes_id"] for e in entries if e.get("supersedes_id")}
    current = [e for e in entries if (e["id"] == fid or e["id"].startswith(fid + "~")) and e["id"] not in superseded]
    if not current:
        return "new", add_forecast(path, market, forecast)
    old = current[-1]
    if abs(forecast["last_close"] / old["forecast"]["last_close"] - 1) <= REVISION_TOL:
        return "same", None
    return "corrected", supersede(path, old["id"], market, forecast)


def supersede(path: Path, old_id: str, market: str, forecast: dict) -> dict:
    """Correccion: linea nueva que reemplaza a `old_id` (la vieja queda intacta)."""
    ids = {e["id"] for e in read(path)}
    if old_id not in ids:
        raise ValueError(f"no existe el pronostico a corregir: {old_id}")
    k = 2
    while f"{old_id}~{k}" in ids:
        k += 1
    return append(path, {"kind": "forecast", "id": f"{old_id}~{k}", "market": market,
                         "horizon": forecast["horizon"], "supersedes_id": old_id,
                         "forecast": slim(forecast)})


def resolve_outcomes(fc_path: Path, out_path: Path, prices: dict[str, pd.DataFrame]) -> list[dict]:
    """Anexa el resultado de cada pronostico vencido que aun no lo tiene."""
    entries = read(fc_path)
    superseded = {e["supersedes_id"] for e in entries if e.get("supersedes_id")}
    done = {o["forecast_id"] for o in read(out_path)}
    new = []
    for e in entries:
        if e["id"] in superseded or e["id"] in done or e["market"] not in prices:
            continue
        f = e["forecast"]
        df = prices[e["market"]]
        dates = pd.to_datetime(df["date"])
        after = df[dates >= pd.Timestamp(f["target_date"])]
        if after.empty:
            continue  # aun no vence (o aun no hay dato)
        row = after.iloc[0]
        window = df[(dates > pd.Timestamp(f["last_data_date"])) & (dates <= row["date"])]
        # Retorno con la serie ya ajustada por cambios de contrato (cociente entre dos fechas del mismo df):
        # sin rolls entre medio equivale a close / last_close; con roll, no cuenta el salto del contrato.
        issue = df[dates == pd.Timestamp(f["last_data_date"])]
        scale = f["last_close"] / float(issue["close"].iloc[0]) if len(issue) else 1.0
        real = math.log(row["close"] * scale / f["last_close"])
        realized_close = float(row["close"]) * scale
        band = DEAD_BAND * f["sigma_h"]
        realized_dir = "bullish" if real > band else "bearish" if real < -band else "neutral"
        out = append(out_path, {
            "kind": "outcome", "id": "outcome:" + e["id"], "forecast_id": e["id"],
            "market": e["market"], "horizon": e["horizon"],
            "resolved_on": pd.Timestamp(row["date"]).date().isoformat(),
            "target_date": f["target_date"],
            "realized_close": realized_close, "realized_log_return": real,
            "predicted_direction": f["direction"], "realized_direction": realized_dir,
            "direction_hit": f["direction"] == realized_dir,
            "in_range80": bool(f["range80"][0] <= realized_close <= f["range80"][1]),
            "touched_level": bool(float(window["high"].max()) * scale >= f["touch"]["level"]),
        })
        new.append(out)
    return new

