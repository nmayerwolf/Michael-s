"""Titulares de mercado que afectan a los commodities (contexto, NO insumo del modelo).

Fuentes: los RSS publicos de medios y organismos (EIA, OilPrice, Mining.com, Investing.com, Farm Progress), que
los publican para que otros los enlacen. De cada nota se guarda SOLO titular, medio, fecha y enlace: nunca el
texto. El etiquetado por mercado es por palabras clave (sin IA) y ningun titular entra al registro de pronosticos.
Conector con interfaz fetch -> validate; si una fuente falla se sigue con las demas y se avisa.
"""
import html
import re
import sys
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

MAX_AGE_DAYS = 4
MAX_ITEMS = 40
MAX_PER_SOURCE = 12
MAX_BYTES = 3_000_000
UA = "Mozilla/5.0 (compatible; commodity-intelligence/1.0)"

# (medio, url del RSS)
FEEDS = [
    ("EIA Today in Energy", "https://www.eia.gov/rss/todayinenergy.xml"),
    ("OilPrice.com", "https://oilprice.com/rss/main"),
    ("Mining.com", "https://www.mining.com/feed/"),
    ("Investing.com", "https://www.investing.com/rss/news_11.rss"),
    ("Farm Progress", "https://www.farmprogress.com/rss.xml"),
]

# mercado -> expresion (sin distinguir mayusculas, con limites de palabra). WTI y Brent comparten las de petroleo.
_OIL = r"crude|(?<!palm )(?<!olive )(?<!cooking )(?<!soy )(?<!soybean )(?<!vegetable )oil|opec|brent|wti|petroleum|refiner\w*|tanker\w*"
KEYWORDS = {
    "soybeans": r"soybeans?|soy|soymeal|soyoil|oilseeds?",
    "corn": r"corn|maize",
    "wheat": r"wheat",
    "wti": _OIL,
    "brent": _OIL,
    "natgas": r"natural gas|lng|henry hub",
    "gold": r"gold",
    "silver": r"silver",
    "copper": r"copper",
}
GROUP_OF = {"soybeans": "agriculture", "corn": "agriculture", "wheat": "agriculture", "wti": "energy",
            "brent": "energy", "natgas": "energy", "gold": "metals", "silver": "metals", "copper": "metals"}
_RX = {k: re.compile(rf"\b(?:{v})\b", re.IGNORECASE) for k, v in KEYWORDS.items()}


def fetch_feed(url: str) -> bytes:
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=20) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("el feed es demasiado grande")
    return data


def parse_feed(data: bytes, source: str) -> list[dict]:
    """RSS 2.0 -> lista de dicts crudos. Rechaza DTD/entidades (evita expansion maliciosa de entidades)."""
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data[:20000].lower():
        raise ValueError("el feed trae DTD o entidades: se rechaza")
    root = ET.fromstring(data)
    return [{"title": i.findtext("title") or "", "link": (i.findtext("link") or "").strip(),
             "date": (i.findtext("pubDate") or "").strip(), "source": source} for i in root.iter("item")]


def _parse_date(s: str) -> datetime | None:
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.strptime(s, "%Y-%m-%d %H:%M:%S")  # Investing.com, sin zona (UTC)
        except ValueError:
            return None
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)


def _clean(title: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html.unescape(title))
    return re.sub(r"\s+", " ", t).strip()


def tags_for(title: str) -> list[str]:
    return [k for k, rx in _RX.items() if rx.search(title)]


def validate(raw: list[dict], now: datetime | None = None) -> tuple[list[dict], list[str]]:
    """Limpia, descarta lo viejo/duplicado/sin relacion con los mercados y etiqueta. Mas nuevo primero."""
    now = datetime.now(UTC) if now is None else now
    warnings: list[str] = []
    seen: set[str] = set()
    out: list[dict] = []
    dropped = 0
    for r in raw:
        title, when = _clean(r["title"]), _parse_date(r["date"])
        key = re.sub(r"\W+", " ", title.lower()).strip()
        ok_link = r["link"].startswith(("https://", "http://"))
        if (not title or len(title) > 220 or not ok_link or when is None or key in seen
                or when > now + timedelta(hours=1) or now - when > timedelta(days=MAX_AGE_DAYS)):
            dropped += 1
            continue
        tags = tags_for(title)
        if not tags:
            continue  # no habla de ninguno de los 9 mercados
        seen.add(key)
        out.append({"title": title, "url": r["link"], "source": r["source"],
                    "published_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "tags": tags,
                    "groups": sorted({GROUP_OF[t] for t in tags})})
    if dropped:
        warnings.append(f"se descartaron {dropped} notas (viejas, duplicadas o con datos invalidos)")
    out.sort(key=lambda x: x["published_at"], reverse=True)
    return out, warnings


def collect(feeds: list[tuple[str, str]] | None = None, now: datetime | None = None) -> list[dict] | None:
    """Junta las fuentes. Una que falla no tira a las demas; si fallan todas devuelve None (sin noticias)."""
    items: list[dict] = []
    ok = 0
    for name, url in feeds or FEEDS:
        try:
            got, warns = validate(parse_feed(fetch_feed(url), name), now)
        except Exception as e:  # noqa: BLE001 - un medio caido no debe frenar la corrida
            print(f"[news] AVISO {name}: sin datos hoy ({e})", file=sys.stderr, flush=True)
            continue
        ok += 1
        items += got[:MAX_PER_SOURCE]
        print(f"[news] {name}: {len(got)} notas utiles", flush=True)
        for w in warns:
            print(f"[news] {name}: aviso: {w}", flush=True)
    if not ok:
        return None
    items.sort(key=lambda x: x["published_at"], reverse=True)
    return items[:MAX_ITEMS]


def sample_items(now: datetime | None = None) -> list[dict]:
    """Titulares de ejemplo (modo --sample, sin red). Claramente ficticios."""
    base = (datetime.now(UTC) if now is None else now).replace(minute=0, second=0, microsecond=0)
    spec = [("Sample headline: soybean exports in focus", ["soybeans"]),
            ("Sample headline: crude oil moves on supply news", ["wti", "brent"]),
            ("Sample headline: gold steadies ahead of data", ["gold"])]
    return [{"title": t, "url": f"https://example.com/sample/{i}", "source": "Sample feed",
             "published_at": (base - timedelta(hours=i + 1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "tags": tags,
             "groups": sorted({GROUP_OF[x] for x in tags})} for i, (t, tags) in enumerate(spec)]
