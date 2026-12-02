import io
import json

import numpy as np
import pandas as pd
import pytest

from pipeline import backtest as bt
from pipeline import forecast as fc
from pipeline import prices, usda
from pipeline import run as run_mod
from pipeline.config import COMMODITIES

SPEC = {"commodity": "SOYBEANS", "class": "ALL CLASSES"}


def _val(name="SOYBEANS"):
    return usda.validate(usda.synthetic_usda(name))[0]


def test_mercados_con_condicion_de_cultivos():
    assert {k for k, c in COMMODITIES.items() if c.get("usda")} == {"soybeans", "corn", "wheat"}


def test_known_at_es_tres_dias_despues_del_domingo():
    v = _val()
    assert ((v["known_at"] - v["observed_at"]).dt.days == 3).all()


def test_validate_une_bueno_y_excelente_y_rechaza():
    raw = usda.synthetic_usda("SOYBEANS")
    v, _ = usda.validate(raw)
    g = raw[raw["unit"] == "PCT GOOD"].iloc[0]
    e = raw[(raw["unit"] == "PCT EXCELLENT") & (raw["week_ending"] == g["week_ending"])].iloc[0]
    fila = v[v["observed_at"] == pd.Timestamp(g["week_ending"])].iloc[0]
    assert fila["good_excellent"] == float(g["Value"]) + float(e["Value"])
    nd = raw.copy()
    nd.loc[0, "Value"] = "(D)"  # NASS usa (D) para datos no divulgados
    assert len(usda.validate(nd)[0]) == len(v) - 1
    malo = raw.copy()
    malo.loc[1, "Value"] = "150"
    with pytest.raises(ValueError, match="fuera de 0-100"):
        usda.validate(malo)
    with pytest.raises(ValueError, match="muy pocos"):
        usda.validate(raw.groupby("unit").head(40))


def test_features_a_mano_y_sin_saltos_entre_temporadas():
    obs = list(pd.date_range("2020-04-05", periods=4, freq="7D")) + list(pd.date_range("2021-04-04", periods=3, freq="7D"))
    d = pd.DataFrame({"observed_at": obs, "good_excellent": [60.0, 62, 65, 70, 50, 55, 58]})
    d["known_at"] = d["observed_at"] + pd.Timedelta(days=3)
    f = usda.weekly_features(d)
    assert f["usda_ge"].iloc[2] == pytest.approx(0.65)
    assert f["usda_ge_chg2w"].iloc[2] == pytest.approx(0.05)
    assert f["usda_ge_chg2w"].iloc[3] == pytest.approx(0.08)
    assert np.isnan(f["usda_ge_chg2w"].iloc[4]) and np.isnan(f["usda_ge_chg2w"].iloc[5])  # cruza el invierno
    assert f["usda_ge_chg2w"].iloc[6] == pytest.approx(0.08)


def test_alineacion_solo_datos_conocidos_y_vencidos_fuera_de_campana():
    px, _ = prices.validate(prices.synthetic("a"))
    px = px.iloc[-1500:].reset_index(drop=True)
    feats = usda.weekly_features(_val())
    al = usda.align(px, feats)
    fresh = al["usda_ge"].notna()
    assert fresh.sum() > 500 and (~fresh).sum() > 300  # hay campaña y hay invierno
    assert (al.loc[fresh, "usda_known_at"] <= px.loc[fresh, "known_at"]).all()
    assert ((px.loc[fresh, "known_at"] - al.loc[fresh, "usda_known_at"]).dt.days <= usda.STALE_DAYS).all()
    invierno = px["known_at"].dt.month.isin([1, 2])
    assert al.loc[invierno, "usda_ge"].isna().all()  # dato vencido: NaN, no se arrastra el ultimo valor


def test_cambiar_un_dato_futuro_no_cambia_features_ni_pronostico_pasados():
    px, _ = prices.validate(prices.synthetic("b"))
    px = px.iloc[-1500:].reset_index(drop=True)
    raw = usda.synthetic_usda("SOYBEANS")
    base = fc.build_features(px, None, None, usda.weekly_features(usda.validate(raw)[0]))
    i = int(np.flatnonzero(base["usda_ge_chg2w"].notna().to_numpy())[-300])
    corte = px["known_at"].iloc[i]
    raw2 = raw.copy()
    futuro = pd.to_datetime(raw2["week_ending"]) + pd.Timedelta(days=usda.LAG_DAYS) > corte
    raw2.loc[futuro, "Value"] = "5"
    alt = fc.build_features(px, None, None, usda.weekly_features(usda.validate(raw2)[0]))
    assert futuro.sum() > 50
    pd.testing.assert_frame_equal(base.iloc[: i + 1], alt.iloc[: i + 1])
    p1 = fc.forecast_at(base, i, "1W", use_usda=True)
    p2 = fc.forecast_at(alt, i, "1W", use_usda=True)
    assert p1["data_hash"] == p2["data_hash"] and p1["p_up"] == p2["p_up"]
    assert p1["inputs"]["usda"] is True and p1["inputs"]["usda_known_at"]


def test_el_modelo_con_usda_no_pronostica_sin_dato_fresco():
    px, _ = prices.validate(prices.synthetic("c"))
    feat = fc.build_features(px, None, None, usda.weekly_features(_val()))
    assert feat[list(usda.USDA_FEATURES)].iloc[-1].isna().all()  # hoy (dic) es fuera de campaña
    with pytest.raises(ValueError, match="frescos"):
        fc.forecast_at(feat, len(feat) - 1, "1W", use_usda=True)


def test_ablacion_usda_mismas_fechas_y_no_se_adopta_con_datos_sinteticos():
    px, _ = prices.validate(prices.synthetic("d"))
    feat = fc.build_features(px, None, None, usda.weekly_features(_val()))
    t0 = bt.usda_start(feat, "3M")
    a = bt._rows(feat, "3M", t0, False, fresh=True)
    b = bt._rows(feat, "3M", t0, False, False, True, fresh=True)
    assert a["t"].tolist() == b["t"].tolist() and a["real"].tolist() == b["real"].tolist() and len(a) >= 30
    r = bt.compare_usda(feat, "3M")
    assert r["available"] and r["adopt"] is False and r["reasons"]
    assert bt.compare_usda(fc.build_features(px), "3M")["available"] is False


def test_fetch_sin_clave_falla_y_no_expone_la_clave(monkeypatch):
    monkeypatch.delenv("USDA_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="USDA_API_KEY"):
        usda.fetch_usda("CORN", "ALL CLASSES")

    def vacio(req, timeout):
        return io.BytesIO(json.dumps({"error": ["bad request - no records"]}).encode())

    monkeypatch.setattr(usda, "urlopen", vacio)
    with pytest.raises(RuntimeError) as e:
        usda.fetch_usda("CORN", "ALL CLASSES", api_key="SECRETO")
    assert "SECRETO" not in str(e.value) and "no records" in str(e.value)


def test_fetch_consulta_bueno_y_excelente(monkeypatch):
    urls = []

    def fake(req, timeout):
        urls.append(req.full_url)
        return io.BytesIO(json.dumps({"data": [{"week_ending": "2024-06-09", "Value": "1,0"}]}).encode())

    monkeypatch.setattr(usda, "urlopen", fake)
    df = usda.fetch_usda("WHEAT", "WINTER", api_key="K")
    assert len(urls) == 2 and set(df["unit"]) == {"PCT GOOD", "PCT EXCELLENT"}
    assert all("commodity_desc=WHEAT" in u and "class_desc=WINTER" in u and "CONDITION" in u for u in urls)


def test_corrida_con_condicion_de_cultivos(tmp_path, monkeypatch):
    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    assert run_mod.main(["--sample", "--only", "corn", "gold"]) == 0
    d = json.loads((tmp_path / "export" / "commodity" / "corn.json").read_text())
    u = d["fundamentals"]["usda"]
    assert u["status"] == "ok" and u["fresh"] is False and u["sentence"] is None  # diciembre: fuera de campaña
    assert set(u["ablation"]) == {"1W", "3M"} and len(u["history"]["date"]) == len(u["history"]["ge"])
    assert d["horizons"]["1W"]["forecast"]["inputs"]["usda"] is False
    g = json.loads((tmp_path / "export" / "commodity" / "gold.json").read_text())
    assert "usda" not in g["fundamentals"]


def test_si_falla_usda_se_sigue_y_se_avisa(tmp_path, monkeypatch, capsys):
    def boom(self, spec):
        raise RuntimeError("NASS caida")

    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    monkeypatch.setattr(usda.SampleUsdaConnector, "fetch", boom)
    assert run_mod.main(["--sample", "--only", "wheat"]) == 0
    assert "AVISO wheat" in capsys.readouterr().err
    d = json.loads((tmp_path / "export" / "commodity" / "wheat.json").read_text())
    assert d["fundamentals"]["usda"]["status"] == "unavailable"


def test_sin_clave_en_modo_real_se_avisa(monkeypatch, capsys):
    monkeypatch.delenv("USDA_API_KEY", raising=False)
    out = run_mod.run_usda(False, ["corn", "gold"])
    assert out == {"corn": None} and "USDA_API_KEY" in capsys.readouterr().err


def test_conectores_cumplen_la_interfaz():
    conn = usda.SampleUsdaConnector()
    df, _ = conn.validate(conn.fetch(SPEC))
    assert {"observed_at", "known_at", "good_excellent"} <= set(df.columns)
    assert usda.UsdaConnector().name == "usda"
