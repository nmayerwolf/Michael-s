import numpy as np
import pandas as pd
import pytest

from pipeline import backtest as bt
from pipeline import forecast as fc
from pipeline import prices


@pytest.fixture(scope="module")
def df():
    d, _ = prices.validate(prices.synthetic("soybeans"))
    return d.iloc[:2600].reset_index(drop=True)


def test_muestras_no_solapadas_y_resultados_observados(df):
    res = bt.run_backtest(df, "3M")
    assert res["n"] > 20
    # pasos de h dias: n pronosticos entran en la ventana disponible
    assert res["n"] == len(range(bt.MIN_TRAIN_ROWS, len(df) - 63, 63))
    assert 0 <= res["hit_rate"] <= 1 and 0 <= res["coverage80"] <= 1


def test_sin_fuga_en_el_backtest(df):
    """Cambiar datos posteriores a un punto de test no cambia el pronostico de ese punto."""
    feat = fc.build_features(df)
    t, h = 1500, 5
    a = fc.forecast_at(feat, t, "1W", embargo=h, with_hash=False)
    fut = df.copy()
    fut.loc[fut.index[t + 1 :], ["open", "high", "low", "close"]] *= 4.0
    b = fc.forecast_at(fc.build_features(fut), t, "1W", embargo=h, with_hash=False)
    assert a == b


def test_embargo_reduce_el_entrenamiento(df):
    feat = fc.build_features(df)
    a = fc.forecast_at(feat, 1500, "1W", embargo=0, with_hash=False)
    b = fc.forecast_at(feat, 1500, "1W", embargo=5, with_hash=False)
    assert a["models"][2]["exp_return"] != b["models"][2]["exp_return"]


def _fake(n=60, mu=0.0, real=None, p=0.5, pb=0.5):
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "date": pd.bdate_range("2020-01-01", periods=n),
        "mu": mu, "p_up": p, "p_base": pb,
        "real": rng.normal(0, 0.05, n) if real is None else real,
        "lo": 90.0, "hi": 110.0, "price_real": 100.0,
    })


def test_metricas_a_mano():
    r = _fake(n=4, mu=0.01, real=np.array([0.02, -0.01, 0.03, 0.01]), p=0.6, pb=0.5)
    r["real"] = [0.02, -0.01, 0.03, 0.01]
    out = bt.summarize(r)
    assert out["hit_rate"] == pytest.approx(0.75)
    # Brier ens: aciertos (0.6-1)^2=.16 x3 ; fallo (0.6-0)^2=.36 -> media .21 ; base .25
    assert out["brier"] == pytest.approx(0.21) and out["brier_base"] == pytest.approx(0.25)
    assert out["brier_skill"] == pytest.approx(1 - 0.21 / 0.25)
    assert out["mae"] == pytest.approx(np.mean([0.01, 0.02, 0.02, 0.0]))
    assert out["coverage80"] == 1.0


def test_compuerta_falla_con_pocas_muestras_o_sin_habilidad():
    out = bt.summarize(_fake(n=10))
    assert out["gate"]["passed"] is False
    assert any("only 10" in x for x in out["gate"]["reasons"])


def test_compuerta_pasa_con_habilidad_clara():
    rng = np.random.default_rng(1)
    real = rng.normal(0.0, 0.05, 400)
    # modelo que ve el futuro (solo para probar la compuerta)
    r = _fake(n=400, real=real)
    r["mu"] = real * 0.5
    r["p_up"] = np.where(real > 0, 0.7, 0.3)
    out = bt.summarize(r)
    assert out["gate"]["passed"], out["gate"]["reasons"]
    assert out["skill_component"] == 1.0


def test_calibracion_cuenta_todo():
    r = _fake(n=50)
    r["p_up"] = np.linspace(0.1, 0.9, 50)
    out = bt.summarize(r)
    assert sum(c["n"] for c in out["calibration"]) == 50


# ---------- ablacion con COT ----------
@pytest.fixture(scope="module")
def feat_cot():
    from pipeline import cot as cotmod

    d, _ = prices.validate(prices.synthetic("soybeans"))
    v, _ = cotmod.validate(cotmod.synthetic_cot("soybeans"))
    return fc.build_features(d, cotmod.weekly_features(v))


def test_ablacion_usa_exactamente_las_mismas_fechas(feat_cot):
    a = bt._rows(feat_cot, "3M", bt.cot_start(feat_cot, "3M"), False)
    b = bt._rows(feat_cot, "3M", bt.cot_start(feat_cot, "3M"), True)
    assert a["t"].tolist() == b["t"].tolist() and a["real"].tolist() == b["real"].tolist()
    assert a["p_base"].tolist() == b["p_base"].tolist()  # misma referencia


def test_ablacion_con_posicionamiento_sintetico_no_se_adopta(feat_cot):
    r = bt.compare_cot(feat_cot, "3M")
    assert r["available"] and r["n"] >= 20
    assert r["adopt"] is False and r["reasons"]  # los datos sinteticos no tienen senal


def test_ablacion_sin_cot_no_disponible():
    d, _ = prices.validate(prices.synthetic("x"))
    assert bt.compare_cot(fc.build_features(d.iloc[:2000]), "3M")["available"] is False


def test_cot_start_respeta_entrenamiento_minimo(feat_cot):
    t0 = bt.cot_start(feat_cot, "1W")
    first = int(feat_cot["mm_rank3y"].notna().to_numpy().argmax())
    assert t0 >= first + fc.WARMUP + 250


# ---------- correccion por comparaciones multiples ----------
def test_cantidad_de_comparaciones_sale_de_la_configuracion():
    assert bt.n_tests() == 9 * 2 + 3 * 2 + 3 * 2  # COT en 9 mercados, EIA en 3, USDA en 3, 2 horizontes


def test_umbral_de_t_bonferroni():
    assert bt.t_needed(500) == pytest.approx(2.95, abs=0.03)  # normal con alpha 0.05/30 (una cola) ~ 2.94
    assert bt.t_needed(500) > 2.94  # nunca menos exigente que la normal
    assert bt.t_needed(24) > bt.t_needed(100) > bt.t_needed(1000)  # con pocas muestras sube solo
    assert bt.t_needed(29) == pytest.approx(3.2, abs=0.05)  # cuantil t(29) exacto ~ 3.2


def test_ablacion_informa_el_umbral(feat_cot):
    r = bt.compare_cot(feat_cot, "3M")
    assert r["t_needed"] == pytest.approx(bt.t_needed(r["n"])) and "comparisons" in " ".join(r["reasons"])
