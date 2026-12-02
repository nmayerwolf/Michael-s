import math

import numpy as np
import pandas as pd
import pytest

from pipeline import forecast as fc
from pipeline import prices


@pytest.fixture(scope="module")
def df():
    d, _ = prices.validate(prices.synthetic("soybeans"))
    return d.iloc[:3000].reset_index(drop=True)


@pytest.fixture(scope="module")
def f1w(df):
    return fc.make_forecast(df, "1W")


@pytest.fixture(scope="module")
def f3m(df):
    return fc.make_forecast(df, "3M")


def test_probabilidades_y_escenarios(f1w, f3m):
    for f in (f1w, f3m):
        assert f["p_up"] + f["p_down"] == pytest.approx(1.0)
        assert sum(s["prob_pct"] for s in f["scenarios"].values()) == 100
        assert all(isinstance(s["prob_pct"], int) for s in f["scenarios"].values())


def test_cuantiles_ordenados_y_rangos(f3m):
    prices_q = [f3m["quantiles"][k]["price"] for k in ("5", "10", "25", "50", "75", "90", "95")]
    assert prices_q == sorted(prices_q)
    assert f3m["range80"] == [f3m["quantiles"]["10"]["price"], f3m["quantiles"]["90"]["price"]]
    assert f3m["quantiles"]["50"]["price"] == pytest.approx(f3m["exp_price"])


def test_horizontes_y_fecha_objetivo(f1w, f3m):
    assert (f1w["horizon_days"], f3m["horizon_days"]) == (5, 63)
    assert f3m["sigma_h"] > f1w["sigma_h"]
    assert pd.Timestamp(f3m["target_date"]) > pd.Timestamp(f3m["last_data_date"])


def test_banda_muerta(df):
    feat = fc.build_features(df)
    f = fc.forecast_at(feat, len(feat) - 1, "3M")
    band = 0.25 * f["sigma_h"]
    esperado = (
        "bullish" if f["exp_log_return"] > band
        else "bearish" if f["exp_log_return"] < -band
        else "neutral"
    )
    assert f["direction"] == esperado


def test_media_del_conjunto_es_promedio_de_tres(f3m):
    m = {x["id"]: x["exp_return"] for x in f3m["models"]}
    assert m["random_walk"] == 0.0
    assert m["ensemble"] == pytest.approx((m["random_walk"] + m["drift"] + m["ridge"]) / 3)
    assert f3m["exp_log_return"] == pytest.approx(m["ensemble"])


def test_deriva_a_mano(df, f1w):
    r = np.diff(np.log(df["close"].to_numpy()))
    m = {x["id"]: x["exp_return"] for x in f1w["models"]}
    assert m["drift"] == pytest.approx(r.mean() * 5)


def test_prob_de_tocar_nivel_es_distinta_de_prob_de_subir(f3m):
    t = f3m["touch"]
    assert t["level"] > f3m["last_close"]
    assert 0 <= t["prob"] <= 1
    assert t["prob"] != f3m["p_up"]  # son campos distintos, guardados por separado


def test_confianza_limitada_a_baja_sin_compuerta(df):
    feat = fc.build_features(df)
    f = fc.forecast_at(feat, len(feat) - 1, "3M", skill=1.0, gate_passed=False)
    assert f["confidence"]["level"] == "Low" and f["status"] == "Experimental"
    assert f["confidence"]["score"] < 40  # el puntaje tambien queda topado
    g = fc.forecast_at(feat, len(feat) - 1, "3M", skill=1.0, gate_passed=True)
    assert g["status"] == "Validated"


def test_sin_fuga_cambiar_datos_futuros_no_cambia_el_pronostico(df):
    i = 2500
    base = fc.forecast_at(fc.build_features(df), i, "3M")
    futuro = df.copy()
    cols = ["open", "high", "low", "close"]
    futuro.loc[futuro.index[i + 1 :], cols] *= 5.0
    mod = fc.forecast_at(fc.build_features(futuro), i, "3M")
    assert mod == base


def test_pronostico_con_datos_truncados_igual_al_de_serie_completa(df):
    i = 2400
    a = fc.make_forecast(df.iloc[: i + 1], "1W")
    b = fc.forecast_at(fc.build_features(df), i, "1W")
    assert a == b


def test_hash_cambia_si_cambia_un_dato_pasado(df):
    base = fc.make_forecast(df, "1W")["data_hash"]
    alt = df.copy()
    alt.loc[alt.index[100], "close"] *= 1.01
    assert fc.make_forecast(alt, "1W")["data_hash"] != base


def test_pocos_datos_falla(df):
    with pytest.raises(ValueError):
        fc.make_forecast(df.iloc[:300], "1W")


def test_nivel_redondo():
    assert fc._round_level(1045.5, 1090) == pytest.approx(1100)
    assert fc._round_level(3.1, 3.3) == pytest.approx(3.3)
    assert math.isclose(fc._round_level(70.0, 70.0), 70.0)


def test_pct_ints_suman_100():
    assert sum(fc._pct_ints(0.333, 0.333, 0.334)) == 100
    assert fc._pct_ints(0.5, 0.25, 0.25) == [50, 25, 25]
