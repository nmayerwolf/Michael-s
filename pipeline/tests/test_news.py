import json
from datetime import UTC, datetime, timedelta

import pytest

from pipeline import news
from pipeline import run as run_mod

NOW = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)
RSS = """<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>"""


def _item(title, link="https://ex.com/a", date="Wed, 02 Dec 2026 12:00:00 GMT"):
    return f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate></item>"


def test_etiquetas_por_palabra_clave():
    assert news.tags_for("Corn and soybean exports rise") == ["soybeans", "corn"]
    assert news.tags_for("Oil climbs as tanker attacks mount") == ["wti", "brent"]
    assert "natgas" in news.tags_for("Japan boosts coal as LNG prices stay high")
    assert news.tags_for("Gold and copper diverge") == ["gold", "copper"]
    assert news.tags_for("Palm oil and olive oil prices") == []  # aceites vegetales no son petroleo
    assert news.tags_for("Bitcoin falls") == [] and news.tags_for("Golden State wins") == []  # palabras enteras


def test_validate_limpia_ordena_y_descarta():
    raw = news.parse_feed(RSS.format(items="".join([
        _item("Gold &amp; silver rise", date="Wed, 02 Dec 2026 10:00:00 GMT"),
        _item("Gold &amp; silver rise", link="https://ex.com/dup"),  # duplicado
        _item("Wheat rallies", date="Tue, 01 Dec 2026 08:00:00 GMT"),
        _item("Copper old news", date="Mon, 20 Jan 2025 08:00:00 GMT"),  # viejo
        _item("Copper from the future", date="Wed, 09 Dec 2026 08:00:00 GMT"),  # fecha futura
        _item("Silver bad link", link="javascript:alert(1)"),  # enlace no http(s)
        _item("Soybean broken date", date="ayer"),
        _item("Bitcoin rises"),  # sin relacion con los 9 mercados
        _item("&lt;b&gt;Oil&lt;/b&gt;   jumps   on supply  fears", date="2026-12-02 14:00:00"),  # Investing: sin zona
    ])).encode(), "Test")
    out, w = news.validate(raw, NOW)
    assert [i["title"] for i in out] == ["Oil jumps on supply fears", "Gold & silver rise", "Wheat rallies"]
    assert out[0]["published_at"] == "2026-12-02T14:00:00Z" and out[0]["groups"] == ["energy"]
    assert out[1]["tags"] == ["gold", "silver"] and out[1]["groups"] == ["metals"] and w


def test_el_feed_con_dtd_o_entidades_se_rechaza():
    mala = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel/></rss>'
    with pytest.raises(ValueError, match="DTD"):
        news.parse_feed(mala, "X")


def test_una_fuente_caida_no_frena_a_las_demas(monkeypatch, capsys):
    def fake(url):
        if "caida" in url:
            raise OSError("timeout")
        return RSS.format(items=_item("Gold rises")).encode()

    monkeypatch.setattr(news, "fetch_feed", fake)
    out = news.collect([("Buena", "https://ok/x"), ("Caida", "https://caida/x")], now=NOW)
    assert [i["source"] for i in out] == ["Buena"] and "AVISO Caida" in capsys.readouterr().err
    assert news.collect([("Caida", "https://caida/x")], now=NOW) is None  # todas caen: sin noticias


def test_limites_de_cantidad(monkeypatch):
    items = "".join(_item(f"Gold story {k}", link=f"https://ex.com/{k}") for k in range(30))
    monkeypatch.setattr(news, "fetch_feed", lambda url: RSS.format(items=items).encode())
    out = news.collect([("A", "https://a/x"), ("B", "https://b/x"), ("C", "https://c/x"), ("D", "https://d/x")], NOW)
    assert len(out) == news.MAX_ITEMS and sum(i["source"] == "A" for i in out) <= news.MAX_PER_SOURCE


def test_ejemplos_son_validos_y_ficticios():
    for i in news.sample_items(NOW):
        assert i["source"] == "Sample feed" and i["title"].startswith("Sample headline") and i["tags"]
        assert datetime.fromisoformat(i["published_at"].replace("Z", "+00:00")) < NOW


def test_las_fuentes_configuradas_son_https():
    assert all(u.startswith("https://") for _, u in news.FEEDS) and len({n for n, _ in news.FEEDS}) == len(news.FEEDS)


def test_corrida_escribe_news_json(tmp_path, monkeypatch):
    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    assert run_mod.main(["--sample", "--only", "gold"]) == 0
    d = json.loads((tmp_path / "export" / "news.json").read_text())
    assert d["status"] == "ok" and d["items"] and {"title", "url", "source", "published_at", "tags", "groups"} <= set(d["items"][0])
    # los titulares no llegan al registro de pronosticos
    assert "Sample headline" not in (tmp_path / "ledger" / "forecasts.jsonl").read_text()


def test_sin_noticias_el_export_lo_indica(tmp_path, monkeypatch):
    monkeypatch.setattr(run_mod.news, "sample_items", list)
    monkeypatch.setattr(run_mod, "data_dir", lambda sample: tmp_path)
    assert run_mod.main(["--sample", "--only", "gold"]) == 0
    d = json.loads((tmp_path / "export" / "news.json").read_text())
    assert d["status"] == "unavailable" and d["items"] == []


def test_ventana_de_antiguedad():
    assert timedelta(days=news.MAX_AGE_DAYS) <= timedelta(days=7)
