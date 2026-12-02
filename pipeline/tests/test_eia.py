import io
import json

import numpy as np
import pandas as pd
import pytest

from pipeline import backtest as bt
from pipeline import eia, prices
from pipeline import forecast as fc
from pipeline import run as run_mod
from pipeline.config import COMMODITIES


def _raw(n=400, kind="crude"):
    return eia.synthetic_eia(kind).iloc[-n:].reset_index(drop=True)


def test_mercados_con_inventarios():
    assert {k for k, c in COMMODITIES.items() if c.get("eia")} == {"wti", "brent", "natgas"}
    assert all(COMMODITIES[k]["eia"] in eia.SERIES for k in COMMODITIES if COMMODITIES[k].get("eia"))


def test_known_at_es_siete_dias_despues_del_viernes():
    df, _ = eia.validate(_raw())
    assert ((df["known_at"] - df["observed_at"]).dt.days == 7).all()


def test_validate_limpia_y_rechaza():
    raw = _raw()
    dup = pd.concat([raw, raw.iloc[[5]]])
    df, w = eia.validate(dup)
    assert len(df) == len(raw) and w
    bad = raw.copy()
    bad.loc[3, "value"] = -1
    with pytest.raises(ValueError, match="<= 0"):
        eia.validate(bad)
    with pytest.raises(ValueError, match="muy pocos"):
        eia.validate(raw.iloc[:50])
    nan = raw.copy()
    nan.loc[10, "value"] = None
    assert len(eia.validate(nan)[0]) == len(raw) - 1


def test_features_a_mano():
    n = 320
    df = pd.DataFrame({"observed_at": pd.date_range("2015-01-02", periods=n, freq="7D"),
                       "value": 1000.0 + np.arange(n)})
    df["known_at"] = df["observed_at"] + pd.Timedelta(days=7)
    f = eia.weekly_features(df)
    assert f["eia_dev"].iloc[:261].isna().all()  # faltan años previos
    i = 300
    normal = np.mean([1000.0 + i - k for k in eia.SEASON_LAGS])
    assert f["eia_dev"].iloc[i] == pytest.approx((1000.0 + i) / normal - 1)
    assert f["eia_dev_chg4w"].iloc[i] == pytest.approx(f["eia_dev"].iloc[i] - f["eia_dev"].iloc[i - 4])


def _px(name):
    px, _ = prices.validate(prices.synthetic(name))
    return px.iloc[-1500:].reset_index(drop=True)


def test_alineacion_usa_solo_datos_ya_conocidos():
    px = _px("a")
    feats = eia.weekly_features(eia.validate(_raw(700))[0])
    al = eia.align(px, feats)
    ok = al["eia_known_at"].notna()
    assert ok.sum() > 1000
    assert (al.loc[ok, "eia_known_at"] <= px.loc[ok, "known_at"]).all()


def test_cambiar_un_dato_futuro_no_cambia_features_ni_pronostico_pasados():
    px = _px("b")
    raw = _raw(700)
    a_feats = eia.weekly_features(eia.validate(raw)[0])
    i = 1200
    corte = px["known_at"].iloc[i]
    raw2 = raw.copy()
    futuro = pd.to_datetime(raw2["period"]) + pd.Timedelta(days=eia.LAG_DAYS) > corte
    raw2.loc[futuro, "value"] *= 3
    b_feats = eia.weekly_features(eia.validate(raw2)[0])
    fa, fb = fc.build_features(px, None, a_feats), fc.build_features(px, None, b_feats)
    assert futuro.sum() > 5 and fa.iloc[: i + 1]["eia_dev_chg4w"].notna().sum() > 300  # no vacuo
    pd.testing.assert_frame_equal(fa.iloc[: i + 1], fb.iloc[: i + 1])
    p1 = fc.forecast_at(fa, i, "1W", use_eia=True)
    p2 = fc.forecast_at(fb, i, "1W", use_eia=True)
    assert p1["data_hash"] == p2["data_hash"] and p1["p_up"] == p2["p_up"]
    assert p1["inputs"]["eia"] is True and p1["inputs"]["eia_known_at"] is not None


def test_ablacion_eia_misma_fecha_y_no_se_adopta_con_datos_sinteticos():
    px = _px("c")
    feat = fc.build_features(px, None, eia.weekly_features(eia.validate(_raw(900))[0]))
    t0 = bt.eia_start(feat, "3M")
    a, b = bt._rows(feat, "3M", t0, False, False), bt._rows(feat, "3M", t0, False, True)
    assert a["t"].tolist() == b["t"].tolist() and a["real"].tolist() == b["real"].tolist()
    r = bt.compare_eia(feat, "3M")
    assert r["available"] and r["adopt"] is False and r["reasons"]
    assert bt.compare_eia(fc.build_features(px), "3M")["available"] is False


def test_fetch_sin_clave_falla_sin_filtrar_nada(monkeypatch):
    monkeypatch.delenv("EIA_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="EIA_API_KEY"):
        eia.fetch_eia("crude")


def test_fetch_pagina_y_no_expone_la_clave(monkeypatch):
    calls = []

    def fake(req, timeout):
        calls.append(req.full_url)
        off = int(req.full_url.split("offset=")[1].split("&")[0])
        n = eia.PAGE if off == 0 else 3
        data = [{"period": "2020-01-03", "value": "1.0"}] * n
        return io.BytesIO(json.dumps({"response": {"total": str(eia.PAGE + 3), "data": data}}).encode())

    monkeypatch.setattr(eia, "urlopen", fake)
    df = eia.fetch_eia("gas", api_key="SECRETO")
    assert len(df) == eia.PAGE + 3 and len(calls) == 2
    assert "NW2_EPG0_SWO_R48_BCF" in calls[0] and "natural-gas/stor/wkly" in calls[0]


def test_conectores_cumplen_la_interfaz():
    for conn in (eia.SampleEiaConnector(),):
        df, _ = conn.validate(conn.fetch("gas"))
        assert {"observed_at", "known_at", "value"} <= set(df.columns)
    assert eia.EiaConnector().name == "eia"


def test_corrida_con_inventarios(tmp_path, monkeypatch):
    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    assert run_mod.main(["--sample", "--only", "wti", "gold"]) == 0
    d = json.loads((tmp_path / "export" / "commodity" / "wti.json").read_text())
    e = d["fundamentals"]["eia"]
    assert e["status"] == "ok" and e["known_at"] > e["observed_at"] and e["kind"] == "crude"
    assert e["sentence"] in d["story"]["why"] and set(e["ablation"]) == {"1W", "3M"}
    assert len(e["history"]["date"]) == len(e["history"]["dev"]) > 100
    assert d["horizons"]["1W"]["forecast"]["inputs"]["eia"] is False  # sin senal: no entra
    g = json.loads((tmp_path / "export" / "commodity" / "gold.json").read_text())
    assert "eia" not in g["fundamentals"]


def test_si_falla_la_eia_se_sigue_y_se_avisa(tmp_path, monkeypatch, capsys):
    def boom(self, kind):
        raise RuntimeError("EIA caida")

    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    monkeypatch.setattr(eia.SampleEiaConnector, "fetch", boom)
    assert run_mod.main(["--sample", "--only", "natgas"]) == 0
    assert "AVISO natgas" in capsys.readouterr().err
    d = json.loads((tmp_path / "export" / "commodity" / "natgas.json").read_text())
    assert d["fundamentals"]["eia"]["status"] == "unavailable"
    assert "inventor" not in d["story"]["why"] and "storage" not in d["story"]["why"]


def test_sin_clave_en_modo_real_se_avisa(monkeypatch, capsys):
    monkeypatch.delenv("EIA_API_KEY", raising=False)
    out = run_mod.run_eia(False, ["wti", "gold"])
    assert out == {"wti": None} and "EIA_API_KEY" in capsys.readouterr().err


def test_frases_de_inventarios_concuerdan_en_numero():
    from pipeline import texts

    assert texts.inventories("gas", 0.02) == "US natural gas storage is 2% above its 5-year seasonal average."
    assert texts.inventories("crude", -0.034) == "US crude oil inventories are 3% below their 5-year seasonal average."
    assert texts.inventories("gas", 0.005) == "US natural gas storage is close to its 5-year seasonal average."
    assert texts.inventories(None, 0.1) is None and texts.inventories("gas", None) is None
