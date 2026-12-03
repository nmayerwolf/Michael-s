"""Textos de la vista Simple, generados con PLANTILLAS sobre datos estructurados (sin IA).

Reglas: sin jerga, ~60 palabras como maximo por bloque, la incertidumbre siempre visible.
Idioma de la interfaz: ingles.
"""

H_LABEL = {"1W": "1-week", "3M": "3-month"}
MAX_WORDS = 60

GROUP_RISKS = {
    "agriculture": "Weather in key growing regions, trade policy news, and USDA supply and demand revisions.",
    "energy": "Production decisions by major oil producers, weekly inventory reports, and geopolitical news.",
    "metals": "Interest-rate and US dollar moves, central-bank buying, and demand from China.",
}

GROUP_CHANGE_MIND = {
    "agriculture": "A big revision in the USDA supply and demand report",
    "energy": "A surprise in oil production decisions or weekly inventory reports",
    "metals": "A sharp move in interest rates or the US dollar",
}


def fmt_price(x: float, ref: float) -> str:
    """Precio legible: sin decimales si el nivel es alto (>= 500), con 2 si no."""
    return f"{x:,.0f}" if ref >= 500 else f"{x:,.2f}"


def fmt_pct(x: float, signed: bool = True) -> str:
    s = f"{x * 100:+.1f}%" if signed else f"{abs(x) * 100:.1f}%"
    return s.replace("-", "−")


def plain_name(name: str) -> str:
    """'Soybeans' -> 'soybeans'; 'WTI crude oil' queda igual."""
    return name if name[:2].isupper() else name[0].lower() + name[1:]


def words(text: str) -> int:
    return len(text.split())


def _near(dist: float, tol: float = 0.02) -> str:
    return "close to" if abs(dist) < tol else ("above" if dist > 0 else "below")


def positioning(rank: float | None) -> str | None:
    """Frase sobre el posicionamiento de fondos (percentil dentro de los ultimos 3 anios)."""
    if rank is None:
        return None
    if rank >= 0.8:
        return "Funds are more bullish than usual (top fifth of the past 3 years)."
    if rank <= 0.2:
        return "Funds are more bearish than usual (bottom fifth of the past 3 years)."
    return "Fund positioning is not extreme in either direction."


# (sujeto con verbo, posesivo): concordancia de numero
INVENTORY_LABEL = {"crude": ("US crude oil inventories are", "their"), "gas": ("US natural gas storage is", "its")}


def inventories(kind: str | None, dev: float | None) -> str | None:
    """Frase sobre inventarios EIA vs el promedio estacional de 5 anios (dev = fraccion, ej. 0.04)."""
    if kind is None or dev is None:
        return None
    label, poss = INVENTORY_LABEL[kind]
    if abs(dev) < 0.02:
        return f"{label} close to {poss} 5-year seasonal average."
    side = "above" if dev > 0 else "below"
    return f"{label} {abs(dev) * 100:.0f}% {side} {poss} 5-year seasonal average."


CROP_LABEL = {"SOYBEANS": "soybean", "CORN": "corn", "WHEAT": "winter wheat"}


def crop_condition(commodity: str | None, ge: float | None, fresh: bool) -> str | None:
    """Frase sobre la condicion del cultivo (ge = fraccion bueno+excelente); solo en campaña."""
    if commodity is None or ge is None or not fresh:
        return None
    return f"{ge * 100:.0f}% of the US {CROP_LABEL[commodity]} crop is rated good or excellent."


def story(name: str, group: str, stats: dict, cot_rank: float | None = None,
          inventory: str | None = None, crop: str | None = None) -> dict:
    """Bloques 'what is happening / why / risks'. stats: ret42, dist50, dist200, mom21, vol60."""
    nm = plain_name(name)
    sideways = abs(stats["ret42"]) < 0.5 * stats["vol60"] * (42**0.5)
    if sideways:
        move = "moved sideways"
    else:
        move = ("risen " if stats["ret42"] > 0 else "fallen ") + fmt_pct(stats["ret42"], False)
    what = (
        f"The price of {nm} has {move} over the past two months "
        f"and is {_near(stats['dist50'])} its 50-day average."
    )
    above200 = "above" if stats["dist200"] > 0 else "below"
    mom = "positive" if stats["mom21"] > 0 else "negative"
    why = (
        f"Price is {above200} its long-term (200-day) average, "
        f"and its momentum over the past month is {mom}."
    )
    pos = positioning(cot_rank)
    if pos:
        why += " " + pos
    if inventory:
        why += " " + inventory
    if crop:
        why += " " + crop
    return {"what": what, "why": why, "risks": GROUP_RISKS[group]}


def _odds(p_up: float) -> str:
    if 0.45 <= p_up <= 0.55:
        return "roughly even odds of a rise or a fall"
    return f"about {round(p_up * 100)}% odds of a rise and {round((1 - p_up) * 100)}% of a fall"


def horizon_texts(f: dict, bt: dict, group: str, paths: dict) -> dict:
    """Textos por horizonte. f: pronostico, bt: backtest, paths: precios representativos."""
    ref = f["last_close"]
    hl = H_LABEL[f["horizon"]]
    exp = f["status"] == "Experimental"
    direction = f["direction"].capitalize()
    lo, hi = f["range80"]
    happen = (
        f"Our {'experimental ' if exp else ''}{hl} view is {f['direction']}: "
        f"{_odds(f['p_up'])}. A typical range is {fmt_price(lo, ref)} to {fmt_price(hi, ref)}."
    )
    level = f["confidence"]["level"]
    if bt.get("gate", {}).get("passed"):
        reliab = f"{level}. In testing, the model beat a simple benchmark, but forecasts can still be wrong."
    else:
        reliab = f"{level}. In testing, the model has no proven edge over a simple benchmark yet."
    banner = (
        "Experimental forecast. In testing, this model has not yet beaten a simple benchmark, "
        "so treat it as one input, not a prediction."
        if exp
        else "This forecast passed our testing gate. It can still be wrong."
    )
    change = [
        "Price closes outside the range above",
        GROUP_CHANGE_MIND[group],
        "Volatility jumps to an unusually high level",
    ]
    return {
        "direction_label": direction,
        "banner": banner,
        "happen": happen,
        "reliability": reliab,
        "paths_note": "The three add up to 100%. This is the chance of a direction, not of hitting a specific price.",
        "paths": paths,
        "change_mind": change,
    }


FUND_NAME = {"cot": "fund positioning", "eia": "inventories", "usda": "crop conditions"}
LEAN = {"up": "higher", "down": "lower", "flat": "in no clear direction"}


def driver_text(d: dict) -> str:
    """Frase de una lectura de la tendencia (d: id, raw, detail)."""
    k, raw = d["id"], d["raw"]
    if k in ("dist50", "dist200"):
        n = "50-day" if k == "dist50" else "200-day"
        side = _near(raw, 0.01)
        return f"Price is {side} its {n} average" + ("" if side == "close to" else f" ({fmt_pct(raw, False)})") + "."
    if k in ("mom21", "mom60", "mom126", "mom252"):
        span = {"mom21": "month", "mom60": "3 months", "mom126": "6 months", "mom252": "12 months"}[k]
        return f"Price {'rose' if raw > 0 else 'fell'} {fmt_pct(raw, False)} over the past {span}."
    if k == "macd":
        return f"Short-term momentum (MACD) is {'positive' if raw > 0 else 'negative'}."
    if k == "cross":
        return f"The 50-day average is {'above' if raw > 0 else 'below'} the 200-day average."
    if k == "cot":
        if raw >= 0.6:
            return "Funds are leaning bullish compared with the past 3 years."
        if raw <= 0.4:
            return "Funds are leaning bearish compared with the past 3 years."
        return "Fund positioning is near its usual level."
    if k == "eia":
        return inventories(d.get("detail"), raw) or ""
    if k == "usda":
        return crop_condition(d.get("detail"), raw, True) or ""
    return ""


def context_text(c: dict) -> str:
    """Frase de una lectura de clima o macro (plantillas)."""
    k, raw = c["id"], c["raw"]
    if k == "enso":
        if raw <= -0.5:
            return f"La Niña conditions in the Pacific (index {raw:+.1f}): a usual risk for South American crops."
        if raw >= 0.5:
            return f"El Niño conditions in the Pacific (index {raw:+.1f})."
        return f"No El Niño or La Niña in the Pacific (index {raw:+.1f})."
    if k == "drought":
        how = "more than usual" if c["vote"] > 0 else "less than usual" if c["vote"] < 0 else "about usual"
        return f"{raw:.0f}% of the US is in drought, {how} for the past 5 years."
    if k == "rain":
        side = "below" if raw < 0 else "above"
        return f"Rain over the past 60 days in {c['where']} was {fmt_pct(raw, False)} {side} normal."
    if k == "degdays":
        what = "heating" if c["use"] == "heating" else "air conditioning"
        side = "more" if raw > 0 else "less"
        return f"US weather over the past 30 days called for {fmt_pct(raw, False)} {side} {what} than normal."
    if k == "usd":
        if c["vote"] == 0:
            return "The US dollar has been broadly steady over 3 months."
        return f"The US dollar {'rose' if raw > 0 else 'fell'} {fmt_pct(raw, False)} over 3 months."
    if k == "real10":
        if c["vote"] == 0:
            return "US inflation-protected bonds are broadly steady, so real interest rates have moved little."
        moved, rates = ("rose", "fell") if raw > 0 else ("fell", "rose")
        return (f"US inflation-protected bonds {moved} {fmt_pct(raw, False)} over 3 months, "
                f"a sign real interest rates {rates}.")
    if k == "china":
        side = "above" if c["vote"] > 0 else "below"
        return f"China business confidence is {side} its long-run middle (OECD survey, not the PMI)."
    return ""


def _phrase(t: dict) -> str:
    if t["state"] == "sideways":
        return "moving sideways"
    word = t["label"].lower()
    return f"in {'an' if word[0] in 'aeiou' else 'a'} {word}"


def trend_texts(name: str, t: dict) -> dict:
    """Titular, cuerpo y nota de validacion de la tendencia (plantillas; la tendencia sale de reglas fijas)."""
    funds = [FUND_NAME[d["id"]] for d in t["drivers"] if d["kind"] == "fundamental"]
    body = ("Price action shows no clear direction." if t["tech_lean"] == "flat"
            else f"Price action points {LEAN[t['tech_lean']]}.")
    if funds:
        fl = t["fund_lean"]
        body += f" Fundamentals ({', '.join(funds)}) " + ("are neutral." if fl == "flat" else f"point {LEAN[fl]}.")
        if t["disagree"]:
            body += " They disagree, so treat this trend with extra caution."
    else:
        body += " No fundamentals data was available, so this is a price-only trend."
    if funds:
        body += " Fundamentals add context but do not change the call."
    return {"headline": f"{name} is {_phrase(t)}", "body": body, **verdict(t)}


LATER = {"1W": "a week later", "3M": "3 months later", "6M": "6 months later", "12M": "12 months later"}


def verdict(t: dict) -> dict:
    """Veredicto, frase de historia propia y solidez (plantillas, sin IA). Siempre muestra los casos que haya."""
    c, hz = t["conviction"], t.get("horizon", "3M")
    if t["state"] == "sideways":
        return {"verdict": "No clear direction",
                "testing": "Price is not trending, so there is no direction to compare with its history."}
    side = "higher" if c["side"] == "up" else "lower"
    if not c.get("n"):
        return {"verdict": "Limited evidence", "testing": "There is no earlier case of this trend in this market's history."}
    when = f" since {c['since']}" if c.get("since") else ""
    hits = round(c["freq"] * c["n"])
    freq = (f"With a trend like this, this market was {side} {LATER[hz]} in {hits} of {c['n']} past cases{when} "
            f"({c['freq'] * 100:.0f}%; usually {c['base'] * 100:.0f}%).")
    if c["level"] == "high":
        return {"verdict": f"Highly likely {side}", "testing": freq}
    if c["level"] == "lean":
        return {"verdict": f"Leaning {side}", "testing": freq + " A lean, not a prediction."}
    if c["level"] == "untested":
        return {"verdict": "Limited evidence", "testing": freq + " Too few cases to rely on this number."}
    return {"verdict": "No clear edge", "testing": freq + " That is not clearly better than usual."}


def overview(markets: list[dict]) -> list[dict]:
    """Tres titulares del Overview a partir de la tendencia de mediano plazo (3M) de todos los mercados."""
    tr = [(m, m["trend_full"]["3M"]) for m in markets]
    ups = [m["name"] for m, t in tr if t["state"] == "up"]
    downs = [m["name"] for m, t in tr if t["state"] == "down"]
    side = len(markets) - len(ups) - len(downs)
    parts = []
    if ups:
        parts.append("Uptrends: " + ", ".join(ups) + ".")
    if downs:
        parts.append("Downtrends: " + ", ".join(downs) + ".")
    if side:
        parts.append(f"{side} moving sideways.")
    out = [{
        "title": f"{len(ups)} of {len(markets)} markets are in an uptrend and {len(downs)} in a downtrend",
        "body": " ".join(parts) + " Medium-term trend from price action; fundamentals are shown as context.",
    }]
    m, t = max(tr, key=lambda x: abs(x[1]["score"]))
    tx = trend_texts(m["name"], t)
    out.append({"title": f"{m['name']} has the strongest trend: {t['label'].lower()}",
                "body": tx["body"]})
    split = [m["name"] for m, t in tr if t["disagree"]]
    if split:
        lead = ", ".join(split[:-1]) + " and " + split[-1] if len(split) > 1 else split[0]
        out.append({"title": f"Technicals and fundamentals disagree on {lead}",
                    "body": "Price action and fundamentals point in opposite directions there. Treat those trends with extra caution."})
    else:
        passed = sum(1 for m in markets for h in ("1W", "3M") if m["backtest"][h]["gate"]["passed"])
        total = len(markets) * 2
        out.append({
            "title": "No market has technicals and fundamentals pulling in opposite directions",
            "body": f"{passed} of {total} statistical forecasts have beaten a simple benchmark in testing; "
                    "until more do, forecasts stay experimental.",
        })
    return out
