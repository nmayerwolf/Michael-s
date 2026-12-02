import json
from pathlib import Path

import pandas as pd
import pytest

from pipeline import forecast as fc
from pipeline import ledger, prices
from pipeline.config import ROOT


def _fc(h="1W", last="2024-01-05", target="2024-01-12", price=100.0):
    return {
        "model_version": "t", "horizon": h, "horizon_days": 5, "as_of": last + "T00:00:00",
        "last_data_date": last, "target_date": target, "last_close": price,
        "direction": "bullish", "p_up": 0.6, "p_down": 0.4, "exp_log_return": 0.01,
        "exp_return": 0.01, "exp_price": 101.0, "sigma_h": 0.02,
        "quantiles": {"50": {"return": 0.01, "price": 101.0}}, "range80": [98.0, 104.0],
        "scenarios": {}, "touch": {"level": 103.0, "prob": 0.2}, "status": "Experimental",
        "data_hash": "x", "inputs": {"cot": False, "cot_observed_at": None, "cot_known_at": None},
    }


@pytest.fixture
def lg(tmp_path):
    p = tmp_path / "ledger" / "forecasts.jsonl"
    for d in ("2024-01-05", "2024-01-08", "2024-01-09"):
        ledger.add_forecast(p, "soybeans", _fc(last=d))
    return p


def test_cadena_integra(lg):
    e = ledger.read(lg)
    assert e[0]["prev_hash"] == ledger.GENESIS
    assert e[1]["prev_hash"] == e[0]["content_hash"]
    assert ledger.verify(lg) == []


def _lines(p):
    return p.read_text().splitlines()


def test_manipular_una_linea_vieja_rompe_la_cadena(lg):
    ls = _lines(lg)
    e = json.loads(ls[0])
    e["forecast"]["p_up"] = 0.99
    ls[0] = json.dumps(e, sort_keys=True, separators=(",", ":"))
    lg.write_text("\n".join(ls) + "\n")
    errs = ledger.verify(lg)
    assert errs and any("alterado" in x for x in errs)


def test_manipular_y_recalcular_el_hash_rompe_el_encadenado(lg):
    ls = _lines(lg)
    e = json.loads(ls[0])
    e["forecast"]["p_up"] = 0.99
    e["content_hash"] = ledger._hash(e)  # el tramposo recalcula su propio hash
    ls[0] = json.dumps(e, sort_keys=True, separators=(",", ":"))
    lg.write_text("\n".join(ls) + "\n")
    assert any("prev_hash" in x for x in ledger.verify(lg))


def test_borrar_o_reordenar_lineas_se_detecta(lg):
    ls = _lines(lg)
    lg.write_text("\n".join([ls[0], ls[2]]) + "\n")
    assert ledger.verify(lg)
    lg.write_text("\n".join([ls[1], ls[0], ls[2]]) + "\n")
    assert ledger.verify(lg)


def test_id_duplicado_y_idempotencia(lg):
    assert ledger.add_forecast(lg, "soybeans", _fc(last="2024-01-05")) is None
    with pytest.raises(ValueError):
        ledger.append(lg, {"id": "soybeans:1W:2024-01-05"})
    assert len(ledger.read(lg)) == 3


def test_correccion_es_linea_nueva(lg):
    antes = lg.read_text()
    new = ledger.supersede(lg, "soybeans:1W:2024-01-05", "soybeans", _fc(last="2024-01-05"))
    assert new["supersedes_id"] == "soybeans:1W:2024-01-05"
    assert lg.read_text().startswith(antes)  # lo anterior queda byte a byte igual
    assert ledger.verify(lg) == []
    with pytest.raises(ValueError):
        ledger.supersede(lg, "no-existe", "soybeans", _fc())


def _px(closes, start="2024-01-05"):
    d = pd.bdate_range(start, periods=len(closes))
    c = pd.Series(closes, dtype=float)
    return pd.DataFrame({"date": d, "open": c, "high": c + 1, "low": c - 1, "close": c})


def test_resultados_al_vencimiento(tmp_path):
    f, o = tmp_path / "f.jsonl", tmp_path / "o.jsonl"
    ledger.add_forecast(f, "soybeans", _fc(last="2024-01-05", target="2024-01-12"))
    # antes de vencer: sin resultado
    assert ledger.resolve_outcomes(f, o, {"soybeans": _px([100, 101, 102])}) == []
    px = _px([100, 101, 102, 103, 104, 105, 106])  # 2024-01-12 = cierre 105
    out = ledger.resolve_outcomes(f, o, {"soybeans": px})
    assert len(out) == 1
    r = out[0]
    assert r["realized_close"] == 105.0 and r["resolved_on"] == "2024-01-12"
    assert r["realized_log_return"] == pytest.approx(0.04879016)
    assert r["realized_direction"] == "bullish" and r["direction_hit"] is True
    assert r["in_range80"] is False and r["touched_level"] is True  # high 106 >= 103
    # idempotente y con cadena propia
    assert ledger.resolve_outcomes(f, o, {"soybeans": px}) == []
    assert ledger.verify(o) == []


def test_pronostico_corregido_no_se_resuelve_dos_veces(tmp_path):
    f, o = tmp_path / "f.jsonl", tmp_path / "o.jsonl"
    ledger.add_forecast(f, "soybeans", _fc())
    ledger.supersede(f, "soybeans:1W:2024-01-05", "soybeans", _fc())
    out = ledger.resolve_outcomes(f, o, {"soybeans": _px(range(100, 110))})
    assert [x["forecast_id"] for x in out] == ["soybeans:1W:2024-01-05~2"]


def test_solo_modelos_en_el_registro():
    d, _ = prices.validate(prices.synthetic("soybeans"))
    s = ledger.slim(fc.make_forecast(d.iloc[:1200], "1W"))
    assert set(s) == set(ledger.SLIM_KEYS)
    json.dumps(s, allow_nan=False)


def test_registros_versionados_en_el_repo_estan_integros():
    """Falla si alguien altera una linea vieja de cualquier registro commiteado."""
    for p in Path(ROOT / "data").rglob("ledger/*.jsonl"):
        assert ledger.verify(p) == [], p


def test_correccion_automatica_si_la_fuente_reescribe_el_ultimo_cierre(tmp_path):
    lg = tmp_path / "f.jsonl"
    a = _fc(last="2024-01-05")
    assert ledger.add_or_correct(lg, "corn", a)[0] == "new"
    assert ledger.add_or_correct(lg, "corn", a)[0] == "same"  # idempotente
    ruido = {**a, "last_close": a["last_close"] * 1.0005}
    assert ledger.add_or_correct(lg, "corn", ruido)[0] == "same"  # < 0.1%: redondeo
    antes = lg.read_text()
    rev = {**a, "last_close": a["last_close"] * 0.97}  # reescrito -3%
    estado, linea = ledger.add_or_correct(lg, "corn", rev)
    assert estado == "corrected" and linea["supersedes_id"] == "corn:1W:2024-01-05"
    assert lg.read_text().startswith(antes) and ledger.verify(lg) == []  # lo anterior intacto
    assert ledger.add_or_correct(lg, "corn", rev)[0] == "same"  # ya corregido: no se repite
    rev2 = {**a, "last_close": a["last_close"] * 0.9}
    assert ledger.add_or_correct(lg, "corn", rev2)[1]["supersedes_id"] == "corn:1W:2024-01-05~2"
    assert ledger.verify(lg) == []
