import numpy as np
import pandas as pd

from pipeline import forecast, texts, trend


def _feat(growth: float, n: int = 600) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    close = 100 * np.exp(np.cumsum(growth + rng.normal(0, 0.004, n)))
    df = pd.DataFrame({"date": pd.bdate_range("2020-01-01", periods=n), "close": close})
    df["high"], df["low"] = df["close"] * 1.005, df["close"] * 0.995
    df["known_at"] = df["date"]
    return forecast.build_features(df)


def test_mercado_en_alza_es_tendencia_alcista_y_en_baja_bajista():
    up, down = trend.trend_now(_feat(0.004), {}), trend.trend_now(_feat(-0.004), {})
    for h in ("1W", "3M"):
        # el MACD de una deriva constante es ruido: en el corto plazo alcanza con superar el umbral lateral
        assert up[h]["state"] == "up" and up[h]["score"] > 0.25
        assert down[h]["state"] == "down" and down[h]["score"] < -0.25
    assert up["3M"]["strong"] and down["3M"]["strong"]


def test_lateral_y_estados():
    assert trend.state(0.1) == ("sideways", False)
    assert trend.state(0.4) == ("up", False)
    assert trend.state(-0.7) == ("down", True)
    assert trend.label("down", True) == "Strong downtrend"


def test_fundamentals_son_argumento_y_no_mueven_el_puntaje():
    comp = pd.DataFrame({"dist50": [1.0], "mom21": [1.0], "macd": [1.0], "dist200": [1.0], "mom60": [1.0],
                         "cross": [1.0], "cot": [-1.0]})
    s = trend.scores(comp, "short").iloc[0]
    assert s["tech"] == 1.0 and s["fund"] == -1.0 and s["score"] == 1.0
    assert trend.scores(comp.drop(columns="cot"), "short").iloc[0]["score"] == 1.0


def test_cuatro_plazos_y_horizontes_largos():
    t = trend.trend_now(_feat(0.004, 900), {})
    assert list(t) == ["1W", "3M", "6M", "12M"]
    assert [t[h]["horizon"] for h in t] == list(t)
    assert t["12M"]["follow_through"]["n"] > 0 and t["12M"]["state"] == "up"
    assert {d["id"] for d in t["12M"]["drivers"]} == {"dist200", "mom252", "cross"}


def _ft(n_up, up_then, base_up, n_down=0, down_then=None, since=2005):
    return {"n": n_up + n_down, "n_up": n_up, "n_down": n_down, "up_then_higher": up_then,
            "down_then_lower": down_then, "base_up": base_up, "since": since}


def test_conviccion_exige_muestra_frecuencia_y_correccion():
    assert trend.conviction("sideways", _ft(50, 0.9, 0.5))["level"] == "none"
    poca = trend.conviction("up", _ft(12, 0.75, 0.5))                              # muestra chica: igual informa
    assert poca["level"] == "untested" and poca["freq"] == 0.75 and poca["solidity"] == "Low"
    assert trend.conviction("up", _ft(80, 0.62, 0.5))["level"] == "lean"           # supera z=2 pero no 70%
    assert trend.conviction("up", _ft(80, 0.55, 0.5))["level"] == "none"           # no supera el azar
    alta = trend.conviction("up", _ft(120, 0.78, 0.5))
    assert alta["level"] == "high" and alta["z"] >= trend.Z_BONFERRONI and alta["freq"] == 0.78
    # el lado bajista se juzga igual, contra la tasa base de bajas
    assert trend.conviction("down", _ft(0, None, 0.55, n_down=60, down_then=0.52))["level"] == "none"
    assert trend.Z_BONFERRONI > 3 and trend.N_TESTS == 9 * 4 * 2


def test_historia_insuficiente_es_lateral_y_no_inventa_direccion():
    assert trend.state(float("nan")) == ("sideways", False)


def test_es_causal_cambiar_el_futuro_no_cambia_la_tendencia_pasada():
    feat = _feat(0.001)
    i = 450
    antes = trend.scores(trend.components(feat.iloc[: i + 1]), "medium")["score"].iloc[-1]
    alt = feat.copy()
    alt.loc[alt.index > i, "close"] *= 3  # futuro distinto
    alt = forecast.build_features(alt[["date", "close", "high", "low", "known_at"]])
    despues = trend.scores(trend.components(alt), "medium")["score"].iloc[i]
    assert abs(antes - despues) < 1e-12


def test_follow_through_cuenta_aciertos_sin_solape():
    feat = _feat(0.004, 1200)
    sc = pd.Series(1.0, index=feat.index)  # siempre alcista
    ft = trend.follow_through(feat, sc, 5)
    assert ft["n_down"] == 0 and ft["n_up"] == ft["n"] and ft["up_then_higher"] > 0.7
    assert ft["hit_rate"] == ft["up_then_higher"]



def test_historia_corta_muestra_los_casos_igual():
    c = trend.conviction("up", _ft(12, 8 / 12, 0.55))
    tx = texts.verdict({"state": "up", "horizon": "12M", "conviction": c})
    assert "8 of 12 past cases" in tx["testing"] and "12 months" in tx["testing"] and tx["verdict"] == "Limited evidence"
