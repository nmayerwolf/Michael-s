import json

import pandas as pd
import pytest

from pipeline import context, texts

AS_OF = pd.Timestamp("2026-12-02")


@pytest.fixture(scope="module")
def data():
    return context.sample_data()


def test_parsers_y_known_at_posterior_a_la_observacion():
    oni = context.parse_oni(" SEAS YR TOTAL ANOM\n DJF 2026 25.0 -0.9\n NDJ 2025 25.1 -0.8\n")
    assert list(oni["observed_at"].dt.strftime("%Y-%m-%d")) == ["2025-12-31", "2026-01-31"]
    dm = context.parse_drought(json.dumps([{"mapDate": "2026-11-24T00:00:00", "d1": 31.5}]))
    china = context.parse_china("MEASURE,UNIT_MEASURE,ACTIVITY,ADJUSTMENT,TIME_PERIOD,OBS_VALUE\n"
                                "BCICP,PB,C,Y,2026-10,-1.4\nBCICP,PB,C,Y,2026-09,0.2\nXX,PB,C,Y,2026-10,9\n")
    assert list(china["value"]) == [0.2, -1.4] and china["observed_at"].iloc[-1] == pd.Timestamp("2026-10-31")
    rain = context.parse_rain(json.dumps({"daily": {"time": ["2026-11-20"], "precipitation_sum": [3.2]}}))
    assert dm["value"].iloc[0] == 31.5
    for df in (oni, dm, china, rain):
        assert (df["known_at"] > df["observed_at"]).all()


def test_yahoo_y_direccion_de_dolar_y_tasa_real():
    idx = pd.bdate_range("2023-01-02", periods=800, tz="America/New_York")
    base = [100.0] * 700 + [100 + 0.2 * i for i in range(100)]  # sube fuerte al final
    close = pd.Series(base, index=idx) + pd.Series([0.01 * (i % 7) for i in range(800)], index=idx)
    df = context.parse_yahoo(close)
    assert (df["known_at"] - df["observed_at"]).dt.days.eq(2).all()
    as_of = df["known_at"].iloc[-1]
    got = {r["id"]: r for r in context.readings({"usd": df, "real10": df}, "gold", as_of)}
    assert got["usd"]["vote"] == -1  # dolar fuerte presiona
    assert got["real10"]["vote"] == 1  # el bono TIP sube: tasa real a la baja, apoya
    assert "real interest rates fell" in texts.context_text(got["real10"])


def test_reintenta_una_fuente_que_falla(monkeypatch):
    calls = []
    def flaky(req, timeout):
        calls.append(1)
        raise TimeoutError()
    monkeypatch.setattr(context, "urlopen", flaky)
    monkeypatch.setattr(context.time, "sleep", lambda s: None)
    with pytest.raises(TimeoutError):
        context._get(context.ONI_URL)
    assert len(calls) == context.ATTEMPTS


def test_cada_mercado_recibe_sus_lecturas(data):
    en_campana = context.sample_data(end="2027-01-20")
    as_of = pd.Timestamp("2027-01-21")
    ids = {k: [r["id"] for r in context.readings(en_campana, k, as_of)] for k in ("corn", "gold", "copper", "wti")}
    assert {"enso", "drought", "rain"} <= set(ids["corn"])
    assert ids["gold"] == ["usd", "real10"] and ids["copper"] == ["usd", "china"] and ids["wti"] == []
    for k in ids:
        for r in context.readings(en_campana, k, as_of):
            assert r["vote"] in (-1, 0, 1) and texts.context_text(r)


def test_sin_fuga_cambiar_datos_aun_no_conocidos_no_cambia_la_lectura(data):
    as_of = pd.Timestamp("2026-01-15")
    antes = {k: context.readings(data, k, as_of) for k in context.MARKETS}
    alt = {}
    for name, df in data.items():
        df = df.copy()
        df.loc[df["known_at"] > as_of, "value"] = 1.0
        alt[name] = df
    assert antes == {k: context.readings(alt, k, as_of) for k in context.MARKETS}


def test_dato_vencido_o_ausente_no_se_muestra(data):
    assert context.readings(data, "gold", pd.Timestamp("2027-06-01")) == []
    assert context.readings({}, "corn", AS_OF) == []


def test_lluvia_solo_en_campaña(data):
    ids = [r["id"] for r in context.readings(data, "soybeans", pd.Timestamp("2026-07-15"))]
    assert "rain" not in ids


def test_validate_rechaza_basura(data):
    with pytest.raises(ValueError):
        context.validate(data["usd"].head(10), "usd")
    malo = data["drought"].copy()
    malo.loc[0, "value"] = 500
    with pytest.raises(ValueError):
        context.validate(malo, "drought")


def test_una_fuente_caida_no_frena(monkeypatch):
    def falla(source, today):
        raise OSError("caida")
    monkeypatch.setattr(context, "fetch", falla)
    assert context.collect(AS_OF) == {}


def test_grados_dia_en_gas_natural():
    t = context.parse_temp([json.dumps({"daily": {"time": ["2026-01-01", "2026-07-01"], "temperature_2m_mean": [8.33, 28.33]}})])
    assert list(t["hdd"].round(2)) == [10, 0] and list(t["cdd"].round(2)) == [0, 10]
    dates = pd.date_range("2014-01-01", "2026-11-27", freq="D")
    hdd = pd.Series(10.0, index=dates)
    hdd[dates >= "2026-10-01"] = 13.0  # otoño 2026 mas frio que lo normal
    df = pd.DataFrame({"observed_at": dates, "value": hdd.to_numpy(), "hdd": hdd.to_numpy(), "cdd": 0.0})
    df["known_at"] = df["observed_at"] + pd.Timedelta(days=5)
    r = context.readings({"temp": df}, "natgas", pd.Timestamp("2026-12-02"))[0]
    assert r["id"] == "degdays" and r["use"] == "heating" and r["vote"] == 1
    assert r["raw"] == pytest.approx(0.3)
    assert texts.context_text(r) == "US weather over the past 30 days called for 30.0% more heating than normal."
    assert context.readings({"temp": df}, "natgas", pd.Timestamp("2026-05-06")) == []  # primavera
