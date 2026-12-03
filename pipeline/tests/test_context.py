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
    fred = context.parse_fred("observation_date,DFII10\n2026-11-30,2.1\n2026-12-01,.\n", 1)
    rain = context.parse_rain(json.dumps({"daily": {"time": ["2026-11-20"], "precipitation_sum": [3.2]}}))
    assert dm["value"].iloc[0] == 31.5 and len(fred) == 1
    for df in (oni, dm, fred, rain):
        assert (df["known_at"] > df["observed_at"]).all()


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
