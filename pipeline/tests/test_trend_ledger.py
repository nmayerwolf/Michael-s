import json

import numpy as np
import pandas as pd

from pipeline import ledger, trend_ledger


def _trends(state="up"):
    return {hz: {"horizon": hz, "state": state, "strong": False, "score": 0.4, "fund": None,
                 "conviction": {"level": "none", "freq": 0.55, "base": 0.52, "n": 40}} for hz in ("1W", "3M")}


def _prices(n=100, step=0.01):
    return pd.DataFrame({"date": pd.bdate_range("2026-01-05", periods=n), "close": 100 * np.exp(step * np.arange(n))})


def test_anota_una_vez_y_corrige_si_la_fuente_reescribe(tmp_path):
    p = tmp_path / "trends.jsonl"
    assert trend_ledger.record(p, "corn", _trends(), "2026-01-05", 100.0) == 2
    assert trend_ledger.record(p, "corn", _trends("down"), "2026-01-05", 100.0) == 0  # no se reescribe lo dicho
    assert trend_ledger.record(p, "corn", _trends(), "2026-01-05", 103.0) == 2        # cierre reescrito
    lines = ledger.read(p)
    assert len(lines) == 4 and lines[2]["supersedes_id"] == lines[0]["id"] and ledger.verify(p) == []
    assert trend_ledger.record(p, "corn", _trends(), "2026-01-05", 103.0) == 0


def test_resultado_solo_cuando_pasa_el_plazo_y_cadena_detecta_alteraciones(tmp_path):
    p, o = (tmp_path / f for f in trend_ledger.FILES)
    df = _prices(30)
    trend_ledger.record(p, "corn", _trends(), "2026-01-05", 100.0)
    assert trend_ledger.resolve(p, o, {"corn": df}) == 1      # 1W (5 ruedas) si; 3M todavia no
    assert trend_ledger.resolve(p, o, {"corn": df}) == 0
    out = ledger.read(o)[0]
    assert out["followed"] is True and abs(out["realized_log_return"] - 0.05) < 1e-9
    assert trend_ledger.verify(tmp_path) == []
    lines = p.read_text().splitlines()
    alt = json.loads(lines[0])
    alt["trend"]["state"] = "down"
    p.write_text("\n".join([json.dumps(alt), *lines[1:]]) + "\n")
    assert trend_ledger.verify(tmp_path)


def test_resumen_cuenta_solo_periodos_que_no_se_pisan(tmp_path):
    p, o = (tmp_path / f for f in trend_ledger.FILES)
    df = _prices(60)
    for d in df["date"].iloc[:20]:
        trend_ledger.record(p, "corn", _trends(), d.date().isoformat(), 100.0)
    trend_ledger.resolve(p, o, {"corn": df})
    s = trend_ledger.summary(tmp_path, {"corn": "Corn"})
    week = s["rows"][0]
    assert week["resolved"] == 20 and week["independent"] == 4 and week["followed"] == 1.0
    assert s["latest"][0]["states"] == {"1W": "up", "3M": "up"} and s["integrity"]["ok"]


def test_resumen_vacio(tmp_path):
    s = trend_ledger.summary(tmp_path, {"corn": "Corn"})
    assert s["recorded"] == 0 and s["since"] is None and s["latest"] == []
