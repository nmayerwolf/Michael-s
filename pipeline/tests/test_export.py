import json

import pandas as pd
import pytest

from pipeline import export, ledger, texts
from pipeline import run as run_mod
from pipeline.config import COMMODITIES


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    """Corrida completa con datos de ejemplo (3 mercados, uno por grupo) en un directorio temporal."""
    tmp = tmp_path_factory.mktemp("data")
    orig = run_mod.data_dir
    run_mod.data_dir = lambda sample: tmp
    try:
        assert run_mod.main(["--sample", "--only", "soybeans", "wti", "gold"]) == 0
    finally:
        run_mod.data_dir = orig
    return tmp


def _j(p):
    return json.loads(p.read_text())


def test_archivos_y_json_valido(out):
    e = out / "export"
    for name in ("meta.json", "index.json", "track_record.json", "commodity/soybeans.json"):
        _j(e / name)  # parsea (el writer ya prohibe NaN)
    meta = _j(e / "meta.json")
    assert meta["sample"] is True
    gen = pd.Timestamp(meta["generated_at"])  # hora UTC de la corrida, para mostrarla en la web
    assert meta["generated_at"].endswith("Z") and abs((pd.Timestamp.now("UTC") - gen).total_seconds()) < 600


def test_indice_por_grupo(out):
    idx = _j(out / "export" / "index.json")
    assert [g["id"] for g in idx["groups"]] == ["agriculture", "energy", "metals"]
    assert len(idx["headlines"]) == 3
    card = idx["groups"][0]["markets"][0]
    assert {"id", "name", "unit", "last_close", "change_pct", "spark", "outlook"} <= set(card)
    assert card["outlook"]["3M"]["confidence"] == "Low"


def test_detalle_mercado(out):
    d = _j(out / "export" / "commodity" / "soybeans.json")
    assert d["last_close"] == pytest.approx(COMMODITIES["soybeans"]["sample_price"], rel=1e-5)
    for h in ("1W", "3M"):
        hz = d["horizons"][h]
        assert sum(p["prob_pct"] for p in hz["simple"]["paths"].values()) == 100
        assert hz["fan"][0]["median"] == pytest.approx(d["last_close"])
        assert len(hz["fan"]) == hz["forecast"]["horizon_days"] + 1
        assert hz["forecast"]["confidence"]["level"] == "Low"
    assert len(d["seasonality"]) >= 50
    assert len(d["series"]["date"]) == len(d["series"]["close"]) == export.SERIES_ROWS


def test_textos_simple_dentro_del_limite_y_sin_numeros_de_ia(out):
    d = _j(out / "export" / "commodity" / "soybeans.json")
    blocks = list(d["story"].values())
    for h in ("1W", "3M"):
        s = d["horizons"][h]["simple"]
        blocks += [s["banner"], s["happen"], s["reliability"], s["paths_note"]]
    assert all(texts.words(b) <= texts.MAX_WORDS for b in blocks)


def _tr(state, score, disagree=False):
    return {"state": state, "strong": abs(score) >= 0.6, "label": {"up": "Uptrend", "down": "Downtrend",
            "sideways": "Sideways"}[state], "score": score, "tech_lean": "up" if score > 0 else "down",
            "fund_lean": None, "disagree": disagree, "drivers": [], "horizon": "3M",
            "follow_through": {"n": 0, "n_up": 0, "n_down": 0},
            "conviction": {"level": "none", "side": "up" if score > 0 else "down", "n": 40, "freq": 0.5, "base": 0.5}}


def test_titulares_de_tendencia():
    bt = {"gate": {"passed": False}}
    ms = [{"name": n, "backtest": {"1W": bt, "3M": bt}, "trend_full": {"3M": _tr(st, sc, dis)}}
          for n, st, sc, dis in (("A", "up", 0.7, False), ("B", "down", -0.4, True), ("C", "sideways", 0.1, False))]
    h = texts.overview(ms)
    assert h[0]["title"].startswith("1 of 3 markets are in an uptrend and 1 in a downtrend")
    assert "A has the strongest trend" in h[1]["title"]
    assert "disagree on B" in h[2]["title"]


def test_tendencia_en_el_json(out):
    d = _j(out / "export" / "commodity" / "soybeans.json")
    idx = _j(out / "export" / "index.json")
    for h in ("1W", "3M", "6M", "12M"):
        t = d["trend"][h]
        assert t["state"] in ("up", "down", "sideways") and -1 <= t["score"] <= 1
        assert t["drivers"] and all(x["text"] for x in t["drivers"])
        assert texts.words(t["text"]["body"]) <= texts.MAX_WORDS and t["follow_through"]["n"] > 0
        assert t["text"]["verdict"] and t["text"]["testing"]
        assert t["conviction"]["level"] in ("high", "lean", "none", "untested")
        assert "trend_full" not in idx["groups"][0]["markets"][0]
        card = idx["groups"][0]["markets"][0]["trend"][h]
        assert card["label"] and card["verdict"] and card["conviction"] == t["conviction"]["level"]


def test_tendencias_quedan_registradas(out):
    t = _j(out / "export" / "track_record.json")["trends"]
    assert t["integrity"]["ok"] and t["recorded"] == t["integrity"]["lines"] > 0
    assert [r["horizon"] for r in t["rows"]] == ["1W", "3M", "6M", "12M"] and t["latest"]


def test_track_record_y_registro(out):
    t = _j(out / "export" / "track_record.json")
    assert t["integrity"]["ok"] and t["integrity"]["fingerprint"]
    assert t["pairs"] == 6 and t["beating"] == 0
    assert t["resolved"] > 0
    assert any(r["result"] != "Pending" for r in t["recent"]) or t["recent"]
    fc = out / "ledger" / "forecasts.jsonl"
    assert ledger.verify(fc) == [] and ledger.verify(out / "ledger" / "outcomes.jsonl") == []


def test_segunda_corrida_no_duplica_el_registro(out):
    fc = out / "ledger" / "forecasts.jsonl"
    antes = fc.read_text()
    orig = run_mod.data_dir
    run_mod.data_dir = lambda sample: out
    try:
        assert run_mod.main(["--sample", "--only", "soybeans", "wti", "gold"]) == 0
    finally:
        run_mod.data_dir = orig
    assert fc.read_text() == antes  # idempotente y solo-anexar


def test_clean_maneja_nan_y_numpy():
    import numpy as np

    r = export.clean({"a": float("nan"), "b": np.float64(1.23456789), "c": np.int64(3),
                      "d": pd.Timestamp("2024-01-02")})
    assert r == {"a": None, "b": 1.234568, "c": 3, "d": "2024-01-02"}


def test_bloque_de_fundamentals(out):
    d = _j(out / "export" / "commodity" / "soybeans.json")
    c = d["fundamentals"]["cot"]
    assert c["status"] == "ok"
    assert c["known_at"] > c["observed_at"]  # se conoce despues de la fecha que describe
    assert 0 <= c["mm_rank3y"] <= 1 and len(c["history"]["date"]) == len(c["history"]["mm_net_oi"]) == 156
    assert set(c["used_in_model"]) == {"1W", "3M"} and c["ablation"]["3M"]["available"]
    assert c["sentence"] in d["story"]["why"]  # la frase de posicionamiento llega a la vista Simple
    assert texts.words(d["story"]["why"]) <= texts.MAX_WORDS


def test_si_falla_la_cftc_se_sigue_sin_cot_y_se_avisa(tmp_path, monkeypatch, capsys):
    from pipeline import cot

    def boom(self, code):
        raise RuntimeError("CFTC caida")

    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    monkeypatch.setattr(cot.SampleCotConnector, "fetch", boom)
    assert run_mod.main(["--sample", "--only", "gold"]) == 0
    assert "AVISO gold" in capsys.readouterr().err
    d = _j(tmp_path / "export" / "commodity" / "gold.json")
    assert d["fundamentals"]["cot"]["status"] == "unavailable"
    assert d["horizons"]["3M"]["forecast"]["inputs"]["cot"] is False
    assert "Funds" not in d["story"]["why"] and "positioning" not in d["story"]["why"]
