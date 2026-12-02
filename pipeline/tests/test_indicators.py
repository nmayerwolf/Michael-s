"""Indicadores contra valores calculados a mano + prueba de causalidad (sin fuga)."""
import numpy as np
import pandas as pd
import pytest

from pipeline import indicators as ind
from pipeline import prices


def S(*v):
    return pd.Series(v, dtype=float)


def test_sma():
    r = ind.sma(S(1, 2, 3, 4, 5), 3)
    assert r.isna().tolist() == [True, True, False, False, False]
    assert r.iloc[2:].tolist() == [2.0, 3.0, 4.0]


def test_ema_a_mano():
    # span=3 -> alpha=0.5; e0=1, e1=.5*2+.5*1=1.5, e2=.5*3+.5*1.5=2.25
    assert ind.ema(S(1, 2, 3), 3).tolist() == pytest.approx([1.0, 1.5, 2.25])


def test_rsi_solo_subidas_es_100_y_solo_bajadas_es_0():
    up = ind.rsi(S(*range(1, 30)), 14)
    dn = ind.rsi(S(*range(30, 1, -1)), 14)
    assert up.dropna().iloc[-1] == pytest.approx(100.0)
    assert dn.dropna().iloc[-1] == pytest.approx(0.0)


def test_rsi_a_mano():
    # n=2, alpha=.5. cierres 10,11,10 -> up: nan,1,0 ; dn: nan,0,1
    # t=1: au=1 (primer valor), ad=0 -> min_periods=2 aun nan
    # t=2: au=.5*0+.5*1=.5 ; ad=.5*1+.5*0=.5 -> rs=1 -> rsi=50
    r = ind.rsi(S(10, 11, 10), 2)
    assert r.iloc[2] == pytest.approx(50.0)


def test_macd_a_mano():
    c = S(10, 12, 11)
    line, sig, hist = ind.macd(c, fast=2, slow=3, signal=2)
    # ema2: a=2/3 -> 10, 11.3333, 11.1111 ; ema3: a=.5 -> 10, 11, 11
    assert line.tolist() == pytest.approx([0.0, 1 / 3, 1 / 9 * 1.0], abs=1e-9)
    assert hist.iloc[-1] == pytest.approx(line.iloc[-1] - sig.iloc[-1])


def test_atr_a_mano():
    df = pd.DataFrame(
        {"high": [11, 12, 13.0], "low": [9, 10, 11.0], "close": [10, 11, 12.0]}
    )
    # TR0=2 (high-low); TR1=max(2,|12-10|,|10-10|)=2 ; TR2=max(2,2,0)=2 -> ATR(2)=2
    assert ind.atr(df, 2).iloc[-1] == pytest.approx(2.0)


def test_log_returns_y_vol_constante():
    c = S(*(100 * np.exp(0.01 * np.arange(100))))
    r = ind.log_returns(c).dropna()
    assert r.tolist() == pytest.approx([0.01] * 99)
    assert ind.realized_vol(c, 20).dropna().iloc[-1] == pytest.approx(0.0, abs=1e-12)


def test_ewma_vol_a_mano():
    c = S(100, 110, 100)
    r1, r2 = np.log(1.1), np.log(100 / 110)
    got = ind.ewma_vol(c)
    # el primer retorno valido inicializa la varianza: vol = |r1|
    assert got.iloc[1] == pytest.approx(abs(r1))
    assert got.iloc[2] == pytest.approx((0.94 * r1**2 + 0.06 * r2**2) ** 0.5)


def test_seasonality_a_mano():
    # Cierre constante dentro de cada semana y +1% de una semana a la siguiente:
    # el retorno semanal medio debe ser log(1.01) en todas las semanas del anio.
    dates = pd.bdate_range("2018-01-01", "2022-12-30")
    wk = (dates - dates[0]).days // 7
    df = pd.DataFrame({"date": dates, "close": 100 * 1.01**wk})
    res = ind.seasonality(df)
    assert 50 <= len(res) <= 52
    assert all(r["mean"] == pytest.approx(np.log(1.01)) for r in res)
    assert all(r["n"] >= 4 for r in res)


def test_indicadores_son_causales():
    """Cambiar datos futuros no altera ningun indicador pasado."""
    df, _ = prices.validate(prices.synthetic("causal").iloc[:900])
    cut = 700
    a = ind.add_indicators(df).iloc[:cut]
    futuro = df.copy()
    futuro.loc[futuro.index[cut:], ["open", "high", "low", "close"]] *= 3.0
    b = ind.add_indicators(futuro).iloc[:cut]
    pd.testing.assert_frame_equal(a, b)
