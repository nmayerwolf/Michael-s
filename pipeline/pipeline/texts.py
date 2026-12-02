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


def overview(markets: list[dict]) -> list[dict]:
    """Tres titulares del Overview a partir de los pronosticos 3M de todos los mercados."""
    rows = []
    for m in markets:
        f = m["forecast3m"]
        rows.append({**m, "z": f["exp_log_return"] / f["sigma_h"]})
    out = []
    flat = min(rows, key=lambda r: abs(r["z"]))
    near = _near(flat["dist50"])
    if flat["forecast3m"]["direction"] == "neutral":
        out.append({
            "title": f"{flat['name']} is moving sideways",
            "body": f"Price is {near} its 50-day average and our 3-month view is neutral. "
                    "Nothing strong is pushing either way.",
        })
    else:
        out.append({
            "title": f"{flat['name']} has the most balanced outlook",
            "body": f"Our 3-month view is {flat['forecast3m']['direction']}, but the lean is small.",
        })
    top = [r for r in sorted(rows, key=lambda r: -abs(r["z"])) if r["forecast3m"]["direction"] != "neutral"]
    top = top[:3]
    if top:
        names = [r["name"] for r in top]
        lead = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
        verb = "have" if len(names) > 1 else "has"
        leans = ", ".join(f"{r['name']} {r['forecast3m']['direction']}" for r in top)
        out.append({
            "title": f"{lead} {verb} the strongest outlook{'s' if len(names) > 1 else ''}",
            "body": f"Our 3-month views: {leans}. Strongest still means a modest lean, not a prediction.",
        })
    else:
        out.append({
            "title": "No market has a strong outlook today",
            "body": f"All {len(rows)} of the 3-month views are neutral. That is a valid result, not missing data.",
        })
    passed = sum(1 for m in markets for h in ("1W", "3M") if m["backtest"][h]["gate"]["passed"])
    total = len(markets) * 2
    out.append({
        "title": f"{passed} of {total} outlooks have beaten a simple benchmark in testing",
        "body": "Until more do, every forecast stays experimental and confidence stays low."
                if passed < total else "Forecasts can still be wrong. See the track record.",
    })
    return out
