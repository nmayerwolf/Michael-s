import numpy as np
import pandas as pd
import pytest

from pipeline import prices, run
from pipeline.run import main


def _df(n=600):
    return prices.synthetic("test").iloc[:n].copy()


def test_synthetic_es_reproducible():
    a, b = prices.synthetic("soybeans"), prices.synthetic("soybeans")
    pd.testing.assert_frame_equal(a, b)
    assert not a.equals(prices.synthetic("corn"))


def test_validate_agrega_observed_y_known_at():
    df, _ = prices.validate(_df())
    assert (df["known_at"] - df["observed_at"] == pd.Timedelta(days=1)).all()
    assert (df["observed_at"] == df["date"]).all()


def test_validate_limpia_duplicados_y_nan():
    df = _df()
    df = pd.concat([df, df.iloc[[10]]])
    df.loc[df.index[5], "close"] = np.nan
    out, warns = prices.validate(df)
    assert out["date"].is_unique and out["close"].notna().all()
    assert warns


def test_validate_descarta_pocos_precios_no_positivos_con_aviso():
    df = _df()
    fecha = df["date"].iloc[3]
    df.loc[df.index[3], "close"] = -37.63
    out, warns = prices.validate(df)
    assert fecha not in set(out["date"]) and (out["close"] > 0).all()
    assert any("cierres <= 0" in w and fecha.date().isoformat() in w for w in warns)


def test_validate_rechaza_muchos_precios_no_positivos():
    df = _df()
    df.loc[df.index[:10], "close"] = 0.0
    with pytest.raises(ValueError):
        prices.validate(df)


def test_validate_rechaza_pocos_datos():
    with pytest.raises(ValueError):
        prices.validate(_df(100))


def test_validate_avisa_huecos_y_saltos():
    df = _df().drop(index=range(100, 120))  # ~28 dias sin datos
    df.loc[df.index[200], "close"] *= 1.5
    _, warns = prices.validate(df)
    assert any("huecos" in w for w in warns) and any("saltos" in w for w in warns)


def test_parquet_ida_y_vuelta(tmp_path):
    df, _ = prices.validate(_df())
    prices.save(df, tmp_path / "x" / "p.parquet")
    pd.testing.assert_frame_equal(df, prices.load(tmp_path / "x" / "p.parquet"))


def test_run_sample_soja(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "data_dir", lambda sample: tmp_path)
    assert main(["--sample", "--only", "soybeans"]) == 0
    assert (tmp_path / "prices" / "soybeans.parquet").exists()


def test_run_aborta_si_la_fuente_falla(monkeypatch, tmp_path):
    def boom(self, ticker):
        raise RuntimeError("sin red")

    monkeypatch.setattr(run, "data_dir", lambda sample: tmp_path)
    monkeypatch.setattr(prices.YahooConnector, "fetch", boom)
    assert main(["--only", "soybeans"]) == 1
    assert not list(tmp_path.rglob("*.parquet"))


def test_drop_incomplete_exige_que_la_barra_se_consolide():
    df, _ = prices.validate(_df())
    ult = df["date"].iloc[-1]
    # a las 08:19 UTC de la fecha de la ultima barra esta en curso; a las 23:30 UTC aun no esta consolidada
    en_curso, w = prices.drop_incomplete(df, now=ult + pd.Timedelta(hours=8))
    assert len(en_curso) == len(df) - 1 and en_curso["date"].iloc[-1] < ult and w
    sin_consolidar, w1 = prices.drop_incomplete(df, now=ult + pd.Timedelta(hours=23, minutes=30))
    assert len(sin_consolidar) == len(df) - 1 and w1  # el caso que fallo: 00:45 UTC ya del dia siguiente tambien
    tarde, w0 = prices.drop_incomplete(df, now=ult + pd.Timedelta(days=1, hours=0, minutes=45))
    assert len(tarde) == len(df) - 1 and w0
    # recien a las 08:00 UTC del dia siguiente la barra se acepta
    ok, w2 = prices.drop_incomplete(df, now=ult + pd.Timedelta(days=1, hours=8))
    assert len(ok) == len(df) and not w2


def test_drop_incomplete_no_toca_barras_viejas():
    df, _ = prices.validate(_df())
    out, w = prices.drop_incomplete(df, now=df["date"].iloc[-1] + pd.Timedelta(days=30))
    assert out.equals(df.reset_index(drop=True)) and not w
