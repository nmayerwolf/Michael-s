import numpy as np
import pandas as pd
import pytest
from test_ledger import _fc

from pipeline import forecast as fc
from pipeline import ledger, prices, rolls
from pipeline import run as run_mod
from pipeline.config import COMMODITIES


def _dates(start, end):
    return pd.Series(pd.bdate_range(start, end))


def test_dias_de_roll_coinciden_con_los_saltos_reales_observados():
    d = _dates("2021-01-04", "2026-03-01")
    corn = rolls.roll_days("cbot:3,5,7,9,12", d)
    for dia in ("2021-07-15", "2022-07-15", "2023-07-17"):  # caidas de -14% a -19% en datos reales
        assert pd.Timestamp(dia) in corn
    assert pd.Timestamp("2026-01-29") in rolls.roll_days("ng", d)  # gas natural: -64% ese dia


def test_vencimiento_de_granos_es_el_dia_habil_previo_al_15():
    # 15/7/2022 fue viernes: vence el jueves 14 y el primer dato nuevo es el viernes 15
    r = rolls.roll_days("cbot:7", _dates("2022-06-01", "2022-08-31"))
    assert r == [pd.Timestamp("2022-07-15")]
    # 15/7/2023 fue sabado: vence el viernes 14 y el primer dato nuevo es el lunes 17
    assert rolls.roll_days("cbot:7", _dates("2023-06-01", "2023-08-31")) == [pd.Timestamp("2023-07-17")]


def test_regla_desconocida_falla():
    with pytest.raises(ValueError, match="desconocida"):
        rolls.roll_days("xyz", _dates("2022-01-03", "2022-03-01"))


def _serie(n=60):
    d = pd.bdate_range("2022-06-01", periods=n)
    c = pd.Series(100 + np.arange(n) * 0.1)
    c.loc[d >= pd.Timestamp("2022-07-15")] *= 0.8  # salto de contrato de -20% el dia 15/7
    return pd.DataFrame({"date": d, "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1.0})


def test_neutralizar_deja_en_cero_el_retorno_del_dia_de_roll_y_no_toca_lo_demas():
    df = _serie()
    out, w = rolls.neutralize(df, "cbot:7")
    r0, r1 = np.log(df["close"]).diff(), np.log(out["close"]).diff()
    t = int(np.flatnonzero(df["date"] == pd.Timestamp("2022-07-15"))[0])
    assert r0.iloc[t] == pytest.approx(np.log(0.8), abs=0.01) and r1.iloc[t] == pytest.approx(0, abs=1e-12)
    rest = r0.index != t
    np.testing.assert_allclose(r0[rest].to_numpy()[1:], r1[rest].to_numpy()[1:], atol=1e-12)
    assert out["close"].iloc[-1] == df["close"].iloc[-1]  # el ultimo precio es el cotizado
    assert out["close_raw"].tolist() == df["close"].tolist() and w and "1 dias" in w[0]
    assert (out["high"] > out["low"]).all()  # el ajuste conserva el orden de la barra


def test_sin_regla_no_cambia_nada():
    df = _serie()
    out, w = rolls.neutralize(df, None)
    assert out is df and w == []


def test_las_features_pasadas_no_dependen_de_un_roll_futuro():
    full = prices.validate(prices.synthetic("roll"))[0].iloc[-1200:].reset_index(drop=True)
    i = 900
    cut = full.iloc[: i + 1]
    # un roll FUTURO (despues de i) multiplica por una constante todo lo anterior: los cocientes no cambian
    futuro = full.copy()
    j = i + 50
    for c in ("open", "high", "low", "close"):
        futuro.loc[:j - 1, c] = futuro.loc[:j - 1, c] * 0.7
    a, b = fc.build_features(cut), fc.build_features(futuro)
    cols = ["mom5", "mom21", "mom60", "dist50", "dist200", "rsi", "macd", "atr", "vol60"]
    np.testing.assert_allclose(a[cols].iloc[-1].to_numpy(), b[cols].iloc[i].to_numpy(), rtol=1e-9)


def test_el_resultado_no_cuenta_el_salto_de_contrato(tmp_path):
    f, o = tmp_path / "f.jsonl", tmp_path / "o.jsonl"
    ledger.add_forecast(f, "soybeans", _fc(last="2024-01-05", target="2024-01-12"))  # last_close = 100
    # cotizado: 100, 100.4 y roll de -20% el 2024-01-09 (movimiento real: +0.4% por dia)
    closes = np.array([100, 100.4, 80.4, 80.7, 81.0, 81.3])
    raw = pd.DataFrame({"date": pd.bdate_range("2024-01-05", periods=6), "open": closes, "high": closes + 1,
                        "low": closes - 1, "close": closes})
    # con el salto sin neutralizar, el resultado seria -20%
    k = 80.4 / 100.4  # lo que hace neutralize: escala lo anterior al roll para dejar su retorno en 0
    adj = raw.copy()
    adj.loc[:1, ["open", "high", "low", "close"]] *= k
    r = ledger.resolve_outcomes(f, o, {"soybeans": adj})[0]
    esperado = np.log(81.3 / (100.0 * k))  # retorno entre las dos fechas de la serie ajustada
    assert r["realized_log_return"] == pytest.approx(esperado)
    assert abs(r["realized_log_return"]) < 0.02
    assert r["realized_close"] == pytest.approx(100 * np.exp(esperado))  # comparable con el precio de emision
    sin = ledger.resolve_outcomes(f, tmp_path / "o2.jsonl", {"soybeans": raw})[0]
    assert sin["realized_log_return"] == pytest.approx(np.log(0.813))  # sin ajuste: aparece el salto


def test_solo_granos_y_gas_tienen_regla_de_roll():
    assert {k for k, c in COMMODITIES.items() if c.get("roll")} == {"soybeans", "corn", "wheat", "natgas"}
    for c in COMMODITIES.values():
        if c.get("roll"):
            assert rolls.roll_days(c["roll"], _dates("2024-01-02", "2024-12-31"))


def test_en_modo_sample_no_se_ajusta_y_no_hay_nota(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    assert run_mod.main(["--sample", "--only", "corn"]) == 0
    d = json.loads((tmp_path / "export" / "commodity" / "corn.json").read_text())
    assert "price_adjustment" not in d
