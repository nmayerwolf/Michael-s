"""Condicion de cultivos de EE.UU. (USDA NASS, Crop Progress): % de lotes en estado bueno o excelente.

Fuente: API QuickStats de NASS (clave gratuita en la variable USDA_API_KEY). Conector con interfaz
fetch -> validate. La clave nunca se imprime ni se guarda.

Tiempos (regla de no-fuga): cada dato describe la semana que termina el domingo (`observed_at`); NASS lo
publica el lunes siguiente (martes si hay feriado). Se considera conocido (`known_at`) 3 dias despues del
domingo: nunca antes de su publicacion real.

El informe solo existe durante la campaña (abril a noviembre). Fuera de ella las features valen NaN
(el dato se considera vencido pasados 21 dias), y el modelo con USDA solo pronostica con datos frescos.
"""
import json
import os
import zlib
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

URL = "https://quickstats.nass.usda.gov/api/api_GET/"
LAG_DAYS = 3
STALE_DAYS = 21
MIN_ROWS = 300
FIRST_YEAR = 2000

USDA_FEATURES = {
    "usda_ge": "share of crops in good or excellent condition",
    "usda_ge_chg2w": "2-week change in good/excellent crop condition",
}
UNITS = ("PCT GOOD", "PCT EXCELLENT")


def fetch_usda(commodity: str, cls: str, api_key: str | None = None) -> pd.DataFrame:
    """Descarga la condicion semanal nacional (dos consultas: bueno y excelente)."""
    key = api_key or os.environ.get("USDA_API_KEY")
    if not key:
        raise RuntimeError("falta la variable de entorno USDA_API_KEY")
    frames = []
    for unit in UNITS:
        qs = urlencode({
            "key": key, "source_desc": "SURVEY", "commodity_desc": commodity,
            "class_desc": cls, "statisticcat_desc": "CONDITION", "unit_desc": unit,
            "agg_level_desc": "NATIONAL", "freq_desc": "WEEKLY", "year__GE": FIRST_YEAR, "format": "JSON",
        })
        req = Request(f"{URL}?{qs}", headers={"User-Agent": "commodity-intelligence/1.0"})
        with urlopen(req, timeout=60) as r:
            body = json.load(r)
        rows = body.get("data", [])
        if not rows:
            raise RuntimeError(f"NASS no devolvio datos para {commodity} / {cls} / {unit}: {body.get('error', '')}")
        d = pd.DataFrame(rows)[["week_ending", "Value"]]
        d["unit"] = unit
        frames.append(d)
    return pd.concat(frames, ignore_index=True)


def validate(df: pd.DataFrame, min_rows: int = MIN_ROWS) -> tuple[pd.DataFrame, list[str]]:
    """Une bueno + excelente por semana. Devuelve observed_at, good_excellent (0-100) y known_at."""
    warnings: list[str] = []
    d = df.copy()
    d["Value"] = pd.to_numeric(d["Value"].astype(str).str.replace(",", ""), errors="coerce")
    d["observed_at"] = pd.to_datetime(d["week_ending"]).dt.tz_localize(None).dt.normalize()
    n0 = len(d)
    d = d.dropna(subset=["Value"]).drop_duplicates(["observed_at", "unit"], keep="last")
    if len(d) < n0:
        warnings.append(f"se descartaron {n0 - len(d)} filas (valores no numericos o duplicadas)")
    if ((d["Value"] < 0) | (d["Value"] > 100)).any():
        raise ValueError("hay porcentajes fuera de 0-100")
    wide = d.pivot(index="observed_at", columns="unit", values="Value")
    if not set(UNITS) <= set(wide.columns):
        raise ValueError("falta la serie de bueno o de excelente")
    wide = wide.dropna(subset=list(UNITS))
    out = pd.DataFrame({"observed_at": wide.index, "good_excellent": (wide["PCT GOOD"] + wide["PCT EXCELLENT"]).to_numpy()})
    out = out.sort_values("observed_at").reset_index(drop=True)
    if (out["good_excellent"] > 100).any():
        raise ValueError("bueno + excelente suma mas de 100")
    if len(out) < min_rows:
        raise ValueError(f"muy pocos datos de condicion: {len(out)} (minimo {min_rows})")
    out["known_at"] = out["observed_at"] + pd.Timedelta(days=LAG_DAYS)
    return out, warnings


def weekly_features(usda: pd.DataFrame) -> pd.DataFrame:
    """Features semanales causales: solo usan la semana actual y semanas anteriores."""
    ge = usda["good_excellent"] / 100
    consecutive = usda["observed_at"].diff(2).dt.days <= 15  # sin saltos entre temporadas
    chg = (ge - ge.shift(2)).where(consecutive)
    return pd.DataFrame({
        "usda_observed_at": usda["observed_at"], "usda_known_at": usda["known_at"],
        "usda_ge": ge, "usda_ge_chg2w": chg,
    })


def align(prices: pd.DataFrame, feats: pd.DataFrame) -> pd.DataFrame:
    """Une el ultimo dato YA CONOCIDO; si tiene mas de STALE_DAYS (fuera de campaña) las features quedan NaN."""
    left = prices[["known_at"]].reset_index().sort_values("known_at")
    right = feats.sort_values("usda_known_at")
    m = pd.merge_asof(left, right, left_on="known_at", right_on="usda_known_at", direction="backward")
    stale = (m["known_at"] - m["usda_known_at"]).dt.days > STALE_DAYS
    m.loc[stale, list(USDA_FEATURES)] = np.nan
    return m.set_index("index").sort_index().drop(columns="known_at")


def synthetic_usda(name: str, end: str = "2026-10-25") -> pd.DataFrame:
    """Condicion sintetica reproducible (abril-noviembre, sin relacion con precios). SOLO pruebas."""
    rng = np.random.default_rng(zlib.crc32(("usda:" + name).encode()))
    rows = []
    for year in range(2000, 2027):
        weeks = pd.date_range(f"{year}-04-12", f"{year}-11-08", freq="7D")
        weeks = weeks[weeks <= pd.Timestamp(end)]
        level = rng.uniform(55, 75)
        for w in weeks:
            level = float(np.clip(level + rng.normal(0, 2), 30, 90))
            good = level * 0.7
            rows.append((w.strftime("%Y-%m-%d"), good, level - good))
    d = pd.DataFrame(rows, columns=["week_ending", "PCT GOOD", "PCT EXCELLENT"])
    long = d.melt("week_ending", var_name="unit", value_name="Value")
    long["Value"] = long["Value"].round(0).astype(int).astype(str)
    return long


class UsdaConnector:
    """Conector NASS: fetch -> validate."""

    name = "usda"

    def fetch(self, spec: dict) -> pd.DataFrame:
        return fetch_usda(spec["commodity"], spec["class"])

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)


class SampleUsdaConnector:
    name = "usda-sample"

    def fetch(self, spec: dict) -> pd.DataFrame:
        return synthetic_usda(spec["commodity"])

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        return validate(df)
