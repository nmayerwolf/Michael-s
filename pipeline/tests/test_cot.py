import numpy as np
import pandas as pd
import pytest

from pipeline import cot, prices
from pipeline.config import COMMODITIES


def _raw(n=260, **over):
    r = cot.synthetic_cot("t").iloc[:n].copy()
    for k, v in over.items():
        r[k] = v
    return r


def _val(n=260):
    out, _ = cot.validate(_raw(n))
    return out


def test_cada_mercado_tiene_codigo_cftc():
    codes = [c["cot_code"] for c in COMMODITIES.values()]
    assert len(codes) == 9 and len(set(codes)) == 9


def test_known_at_es_siete_dias_despues_del_martes():
    v = _val()
    assert (v["known_at"] - v["observed_at"] == pd.Timedelta(days=7)).all()


def test_validate_limpia_y_rechaza():
    raw = _raw()
    raw = pd.concat([raw, raw.iloc[[5]]])
    raw.loc[raw.index[3], "open_interest_all"] = np.nan
    out, warns = cot.validate(raw)
    assert out["observed_at"].is_unique and warns
    with pytest.raises(ValueError):
        cot.validate(_raw(open_interest_all=0.0))
    with pytest.raises(ValueError):
        cot.validate(_raw(m_money_positions_short_all=-1.0))
    with pytest.raises(ValueError):
        cot.validate(_raw(50))


def test_features_a_mano():
    cotdf = pd.DataFrame({
        "observed_at": pd.date_range("2020-01-07", periods=6, freq="7D"),
        "oi": [100.0] * 6, "mm_long": [30, 30, 40, 40, 50, 20.0], "mm_short": [10, 20, 10, 10, 10, 30.0],
        "pm_long": [20.0] * 6, "pm_short": [40.0] * 6,
    })
    cotdf["known_at"] = cotdf["observed_at"] + pd.Timedelta(days=7)
    f = cot.weekly_features(cotdf)
    assert f["mm_net_oi"].tolist() == pytest.approx([0.2, 0.1, 0.3, 0.3, 0.4, -0.1])
    assert f["mm_chg4w"].iloc[4] == pytest.approx(0.4 - 0.2)  # semana 4 vs semana 0
    assert f["pm_net_oi"].iloc[0] == pytest.approx(-0.2)


def test_percentil_a_mano():
    n = 130
    mm = pd.Series(np.arange(n, dtype=float))  # siempre sube: el actual es el maximo
    cotdf = pd.DataFrame({
        "observed_at": pd.date_range("2010-01-05", periods=n, freq="7D"),
        "oi": 1000.0, "mm_long": mm + 100, "mm_short": 100.0, "pm_long": 1.0, "pm_short": 1.0,
    })
    cotdf["known_at"] = cotdf["observed_at"] + pd.Timedelta(days=7)
    f = cot.weekly_features(cotdf)
    assert f["mm_rank3y"].iloc[:103].isna().all()  # < 104 semanas: sin percentil
    assert f["mm_rank3y"].iloc[104:].eq(1.0).all()


def _px(name):
    """Precios 2007-2012: se solapan con los reportes COT (que arrancan en 2006)."""
    px, _ = prices.validate(prices.synthetic(name))
    return px.iloc[2000:3200].reset_index(drop=True)


def test_alineacion_usa_solo_reportes_ya_conocidos():
    px = _px("a")
    v = _val(300)
    feats = cot.weekly_features(v)
    al = cot.align(px, feats)
    ok = al["cot_known_at"].notna()
    assert ok.sum() > 1000  # el test no es vacuo
    # nunca se usa un reporte cuya publicacion conservadora es posterior al momento del pronostico
    assert (al.loc[ok, "cot_known_at"] <= px.loc[ok, "known_at"]).all()
    # y es el mas reciente posible: el siguiente reporte aun no era conocido
    nxt = feats["cot_known_at"].to_numpy()
    i = al.index[ok][-1]
    mas_nuevo = nxt[nxt <= px.loc[i, "known_at"].to_datetime64()].max()
    assert al.loc[i, "cot_known_at"].to_datetime64() == mas_nuevo


def test_cambiar_un_reporte_futuro_no_cambia_las_features_pasadas():
    px = _px("b")
    raw = _raw(300)
    a = cot.align(px, cot.weekly_features(cot.validate(raw)[0]))
    corte = px["known_at"].iloc[800]
    raw2 = raw.copy()
    futuro = pd.to_datetime(raw2["report_date_as_yyyy_mm_dd"]) + pd.Timedelta(days=cot.LAG_DAYS) > corte
    for c in ("m_money_positions_long_all", "m_money_positions_short_all", "open_interest_all"):
        raw2.loc[futuro, c] = raw2.loc[futuro, c] * 7
    b = cot.align(px, cot.weekly_features(cot.validate(raw2)[0]))
    assert futuro.sum() > 20 and a.iloc[:801]["cot_known_at"].notna().sum() > 700  # no vacuo
    pd.testing.assert_frame_equal(a.iloc[:801], b.iloc[:801])
    assert not a.iloc[801:].equals(b.iloc[801:])  # y el cambio si afecta al futuro


def test_conectores_cumplen_la_interfaz():
    for conn in (cot.SampleCotConnector(),):
        df, _ = conn.validate(conn.fetch("005602"))
        assert {"observed_at", "known_at", "mm_long"} <= set(df.columns)
