from pipeline.config import COMMODITIES, GROUPS, HORIZONS


def test_nueve_mercados_en_tres_grupos():
    assert len(COMMODITIES) == 9
    assert {c["group"] for c in COMMODITIES.values()} == set(GROUPS)
    for g in GROUPS:
        assert sum(c["group"] == g for c in COMMODITIES.values()) == 3


def test_horizontes():
    assert HORIZONS == {"1W": 5, "3M": 63}
