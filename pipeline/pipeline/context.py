"""Clima y macro como CONTEXTO de cada commodity: nunca suman a la tendencia, al modelo ni al registro.

Fuentes publicas sin clave (conector fetch -> validate):
  oni       indice ENSO de la NOAA (El Niño / La Niña), mensual
  drought   US Drought Monitor, % de EE.UU. en sequia (D1 o peor), semanal
  rain_*    lluvia diaria (reanalisis ERA5 via Open-Meteo, uso no comercial) en Mato Grosso, Parana y la pampa
  usd       indice del dolar (Yahoo DX-Y.NYB)
  real10    tasa real, leida del precio de los bonos del Tesoro atados a la inflacion (Yahoo TIP): si el bono
            baja, la tasa real sube (correlacion -0,96 con la tasa real a 10 años de la Fed en los cambios de 3 meses).
            Se usa Yahoo porque FRED no responde desde GitHub Actions
  china     confianza empresarial de China (FRED/OECD CHNBSCICP02STSAM); no hay PMI chino gratuito

Cada fila lleva observed_at y known_at (conservador); una lectura solo usa filas con known_at <= fecha pedida.
Un dato vencido no se muestra. La direccion de cada lectura es la regla economica habitual, fijada de antemano:
en nuestras pruebas ninguna anticipo el precio de forma convincente, y la web lo dice.
"""
import io
import json
import sys
import time
import zlib
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
import yfinance as yf

ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
DROUGHT_URL = "https://usdmdataservices.unl.edu/api/USStatistics/GetDroughtSeverityStatisticsByAreaPercent"
RAIN_URL = "https://archive-api.open-meteo.com/v1/archive"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="

FRED = {"china": ("CHNBSCICP02STSAM", 75)}  # serie, rezago en dias
YAHOO = {"usd": "DX-Y.NYB", "real10": "TIP"}
YAHOO_LAG = 2  # dias: la barra del dia puede no estar cerrada
ATTEMPTS = 2
REGIONS = {"matogrosso": (-13.0, -56.0), "parana": (-24.5, -51.5), "pampa": (-33.0, -61.0)}
# dias maximos entre la ultima observacion y la fecha pedida; mas viejo que esto no se muestra
STALE = {"oni": 110, "drought": 24, "rain": 16, "usd": 12, "real10": 12, "china": 160}
RAIN_START = 2001
DROUGHT_YEARS = 7
ONI_CENTER = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6, "JJA": 7, "JAS": 8, "ASO": 9,
              "SON": 10, "OND": 11, "NDJ": 12}

# mercado -> lecturas que le corresponden
MARKETS = {
    "soybeans": ["enso", "drought", "rain"], "corn": ["enso", "drought", "rain"], "wheat": ["enso", "drought", "rain"],
    "gold": ["usd", "real10"], "silver": ["usd", "real10"], "copper": ["usd", "china"],
}
# cultivo -> regiones y meses en que la lluvia importa
RAIN_RULES = {
    "soybeans": (["matogrosso", "parana", "pampa"], [12, 1, 2, 3], "Brazil and Argentina"),
    "corn": (["matogrosso", "parana", "pampa"], [12, 1, 2, 3], "Brazil and Argentina"),
    "wheat": (["pampa"], [9, 10, 11, 12], "the Argentine pampas"),
}


def _get(url: str) -> str:
    headers = {"User-Agent": "commodity-intelligence/1.0"}
    if url.startswith(DROUGHT_URL):  # solo esta API necesita pedir JSON; FRED se cuelga con cabeceras extra
        headers["Accept"] = "application/json"
    req = Request(url, headers=headers)
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urlopen(req, timeout=45) as r:
                return r.read().decode()
        except OSError:  # incluye URLError y TimeoutError
            if attempt == ATTEMPTS:
                raise
            time.sleep(3)
    raise AssertionError("inalcanzable")


def _stamp(df: pd.DataFrame, lag_days: int) -> pd.DataFrame:
    df = df.dropna().drop_duplicates("observed_at", keep="last").sort_values("observed_at").reset_index(drop=True)
    df["known_at"] = df["observed_at"] + pd.Timedelta(days=lag_days)
    return df


def parse_oni(text: str) -> pd.DataFrame:
    raw = pd.read_csv(io.StringIO(text), sep=r"\s+")
    parts = {"year": raw["YR"], "month": raw["SEAS"].map(ONI_CENTER), "day": 1}
    obs = pd.to_datetime(pd.DataFrame(parts)) + pd.offsets.MonthEnd(0)
    # el promedio centrado en un mes se publica a principios del segundo mes siguiente
    return _stamp(pd.DataFrame({"observed_at": obs, "value": pd.to_numeric(raw["ANOM"], errors="coerce")}), 40)


def parse_drought(text: str) -> pd.DataFrame:
    raw = pd.DataFrame(json.loads(text))
    obs = pd.to_datetime(raw["mapDate"]).dt.normalize()
    return _stamp(pd.DataFrame({"observed_at": obs, "value": pd.to_numeric(raw["d1"], errors="coerce")}), 3)


def parse_fred(text: str, lag_days: int, monthly: bool = False) -> pd.DataFrame:
    raw = pd.read_csv(io.StringIO(text))
    obs = pd.to_datetime(raw.iloc[:, 0])
    if monthly:
        obs = obs + pd.offsets.MonthEnd(0)
    return _stamp(pd.DataFrame({"observed_at": obs, "value": pd.to_numeric(raw.iloc[:, 1], errors="coerce")}), lag_days)


def parse_yahoo(close: pd.Series) -> pd.DataFrame:
    dates = pd.DatetimeIndex(close.index)
    if dates.tz is not None:
        dates = dates.tz_localize(None)
    return _stamp(pd.DataFrame({"observed_at": dates.normalize(), "value": close.to_numpy(dtype=float)}), YAHOO_LAG)


def parse_rain(text: str) -> pd.DataFrame:
    d = json.loads(text)["daily"]
    return _stamp(pd.DataFrame({"observed_at": pd.to_datetime(d["time"]),
                                "value": pd.to_numeric(pd.Series(d["precipitation_sum"]), errors="coerce")}), 5)


def fetch(source: str, today: pd.Timestamp) -> pd.DataFrame:
    if source == "oni":
        return parse_oni(_get(ONI_URL))
    if source == "drought":
        return parse_drought(_get(f"{DROUGHT_URL}?aoi=us&startdate=1/1/{today.year - DROUGHT_YEARS}"
                                  f"&enddate={today.month}/{today.day}/{today.year}&statisticsType=1"))
    if source in YAHOO:
        return parse_yahoo(yf.Ticker(YAHOO[source]).history(period="10y", auto_adjust=False)["Close"])
    if source in FRED:
        series, lag = FRED[source]
        return parse_fred(_get(FRED_URL + series), lag, monthly=source == "china")
    lat, lon = REGIONS[source.removeprefix("rain_")]
    end = today - pd.Timedelta(days=5)
    parts = []
    for first, last in ((f"{RAIN_START}-01-01", "2013-12-31"), ("2014-01-01", end.date().isoformat())):
        parts.append(parse_rain(_get(f"{RAIN_URL}?latitude={lat}&longitude={lon}&start_date={first}"
                                     f"&end_date={last}&daily=precipitation_sum&timezone=UTC")))
        time.sleep(2)
    return pd.concat(parts, ignore_index=True)


def validate(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Falla si la fuente devolvio algo que no sirve."""
    min_rows = 3000 if source.startswith("rain_") else 150
    if len(df) < min_rows:
        raise ValueError(f"muy pocos datos de {source}: {len(df)} (minimo {min_rows})")
    low, high = {"oni": (-4, 4), "drought": (0, 100), "usd": (50, 250), "real10": (50, 200),
                 "china": (-100, 200)}.get(source, (0, 2000))
    if not df["value"].between(low, high).all():
        raise ValueError(f"valores fuera de rango en {source}")
    return df


SOURCES = ["oni", "drought", "usd", "real10", "china", *[f"rain_{r}" for r in REGIONS]]


def collect(today: pd.Timestamp | None = None) -> dict[str, pd.DataFrame]:
    """Baja todas las fuentes. Una fuente caida no frena la corrida: se avisa y su lectura no se muestra."""
    today = today or pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    out = {}
    for s in SOURCES:
        try:
            out[s] = validate(fetch(s, today), s)
            print(f"[context] {s}: {len(out[s])} filas hasta {out[s]['observed_at'].iloc[-1].date()}", flush=True)
        except Exception as e:  # noqa: BLE001 - contexto opcional
            print(f"[context] AVISO {s} no disponible ({type(e).__name__}); se sigue sin ese dato", file=sys.stderr)
    return out


def sample_data(end: str = "2026-12-01") -> dict[str, pd.DataFrame]:
    """Series sinteticas reproducibles (sin relacion con precios). SOLO pruebas y datos de ejemplo."""
    def series(name, freq, periods, base, amp, lag, positive=False):
        rng = np.random.default_rng(zlib.crc32(("context:" + name).encode()))
        dates = pd.date_range(end=pd.Timestamp(end) - pd.Timedelta(days=lag), periods=periods, freq=freq)
        noise = np.zeros(periods)
        for i in range(1, periods):
            noise[i] = 0.9 * noise[i - 1] + rng.normal(0, 0.4)
        value = base + amp * noise
        return _stamp(pd.DataFrame({"observed_at": dates, "value": np.abs(value) if positive else value}), lag)

    out = {"oni": series("oni", "30D", 300, 0, 0.6, 40), "drought": series("drought", "7D", 360, 35, 8, 3, True),
           "usd": series("usd", "B", 2500, 105, 2, 2), "real10": series("real10", "B", 2500, 110, 1.5, 2),
           "china": series("china", "30D", 250, 5, 2, 75)}
    for r in REGIONS:
        out[f"rain_{r}"] = series(f"rain_{r}", "D", 9000, 4, 2, 5, True)
    return out


def _known(df: pd.DataFrame | None, as_of: pd.Timestamp, stale_days: int) -> pd.DataFrame | None:
    """Filas ya conocidas en as_of; None si no hay o la ultima esta vencida."""
    if df is None:
        return None
    k = df[df["known_at"] <= as_of]
    if k.empty or (as_of - k["observed_at"].iloc[-1]).days > stale_days:
        return None
    return k


def _enso(data, key, as_of):
    k = _known(data.get("oni"), as_of, STALE["oni"])
    if k is None:
        return None
    v = float(k["value"].iloc[-1])
    return {"id": "enso", "kind": "climate", "raw": v, "vote": 1 if v <= -0.5 else 0,
            "observed_at": k["observed_at"].iloc[-1]}


def _drought(data, key, as_of):
    k = _known(data.get("drought"), as_of, STALE["drought"])
    if k is None or len(k) < 156:
        return None
    window = k["value"].iloc[-260:]  # ~5 años
    rank = float((window <= window.iloc[-1]).mean())
    return {"id": "drought", "kind": "climate", "raw": float(window.iloc[-1]), "rank": rank,
            "vote": 1 if rank >= 0.8 else -1 if rank <= 0.2 else 0, "observed_at": k["observed_at"].iloc[-1]}


def _rain(data, key, as_of):
    regions, months, where = RAIN_RULES[key]
    ratios, ranks, last = [], [], None
    for r in regions:
        k = _known(data.get(f"rain_{r}"), as_of, STALE["rain"])
        if k is None:
            return None
        s = k.set_index("observed_at")["value"]
        end = s.index[-1]
        if end.month not in months:  # fuera de campaña la lluvia no dice nada del cultivo
            return None
        total = s.rolling(60).sum()
        previous = [total.get(end - pd.DateOffset(years=y)) for y in range(1, end.year - RAIN_START + 1)]
        previous = np.array([x for x in previous if x is not None and not np.isnan(x)])
        if len(previous) < 5 or np.isnan(total.iloc[-1]) or previous.mean() <= 0:
            return None
        ranks.append(float((previous <= total.iloc[-1]).mean()))
        ratios.append(float(total.iloc[-1] / previous.mean() - 1))
        last = end
    rank = float(np.mean(ranks))
    return {"id": "rain", "kind": "climate", "raw": float(np.mean(ratios)), "rank": rank, "where": where,
            "vote": 1 if rank <= 0.25 else -1 if rank >= 0.75 else 0, "observed_at": last}


def _change(source, supports):
    """Cambio porcentual de 3 meses; relevante si supera medio desvio de sus cambios historicos.
    supports: +1 si una suba apoya al precio del metal (bono TIP: tasa real a la baja), -1 si lo presiona (dolar)."""
    def read(data, key, as_of):
        k = _known(data.get(source), as_of, STALE[source])
        if k is None or len(k) < 600:
            return None
        chg = k["value"] / k["value"].shift(63) - 1
        sd = float(chg.std())
        now = float(chg.iloc[-1])
        return {"id": source, "kind": "macro", "raw": now, "level": float(k["value"].iloc[-1]),
                "vote": supports if now > 0.5 * sd else -supports if now < -0.5 * sd else 0,
                "observed_at": k["observed_at"].iloc[-1]}
    return read


def _china(data, key, as_of):
    k = _known(data.get("china"), as_of, STALE["china"])
    if k is None or len(k) < 36:
        return None
    v, med = float(k["value"].iloc[-1]), float(k["value"].median())
    return {"id": "china", "kind": "macro", "raw": v, "level": med, "vote": 1 if v > med else -1,
            "observed_at": k["observed_at"].iloc[-1]}


READERS = {"enso": _enso, "drought": _drought, "rain": _rain, "usd": _change("usd", -1), "real10": _change("real10", 1),
           "china": _china}


def readings(data: dict[str, pd.DataFrame], key: str, as_of: pd.Timestamp) -> list[dict]:
    """Lecturas de contexto de un mercado con lo que se conocia en as_of."""
    out = []
    for name in MARKETS.get(key, []):
        r = READERS[name](data, key, pd.Timestamp(as_of))
        if r is not None:
            out.append({**r, "observed_at": pd.Timestamp(r["observed_at"]).date().isoformat()})
    return out
