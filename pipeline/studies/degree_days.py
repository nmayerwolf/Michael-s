"""Grados-dia (frio/calor en EE.UU.) y gas natural. Usa la MISMA regla que se muestra en la web (context._degdays),
fijada ANTES de mirar resultados: ultimos 30 dias frente a los 10 años previos; nov-mar calefaccion, jun-sep aire
acondicionado; voto +1 si esta en el 20% mas exigente, -1 si en el 20% menos exigente. Muestras sin solape.
Con 3 plazos, la vara de Bonferroni es |z| >= 2,39."""
import _paths  # noqa: F401 - trabaja dentro de studies/data/
import math
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline import context, rolls
from pipeline.config import COMMODITIES

cache = Path("temp_us.parquet")
if not cache.exists():
    context.fetch_temp(pd.Timestamp.today().normalize(), 1990).to_parquet(cache)
data = {"temp": pd.read_parquet(cache)}

d = pd.read_parquet("../../../data/prices/natgas.parquet")
d["date"] = pd.to_datetime(d.date).astype("datetime64[ns]")
d, _ = rolls.neutralize(d[["date", "open", "high", "low", "close", "volume"]], COMMODITIES["natgas"].get("roll"))
dates, close = list(d.date), d.close.to_numpy()
votes = {}
for i, t in enumerate(dates):
    r = context.readings(data, "natgas", t)
    votes[i] = r[0]["vote"] if r else None

for name, h in (("1W", 5), ("1M", 21), ("3M", 63)):
    rows, i = [], 0
    while i + h < len(dates):
        if votes[i] is None:
            i += 1
            continue
        rows.append((votes[i], math.log(close[i + h] / close[i])))
        i += h
    s = pd.DataFrame(rows, columns=["v", "fwd"])
    base = (s.fwd > 0).mean()
    sig = s[s.v != 0]
    hit = np.where(sig.v > 0, sig.fwd > 0, sig.fwd < 0)
    exp = np.where(sig.v > 0, base, 1 - base)
    z = (hit.sum() - exp.sum()) / math.sqrt((exp * (1 - exp)).sum())
    up, dn = s[s.v > 0], s[s.v < 0]
    print(f"{name}: n={len(s)} base sube {base:.0%} | exigente n={len(up)} sube {(up.fwd > 0).mean():.0%} "
          f"| suave n={len(dn)} sube {(dn.fwd > 0).mean():.0%} | aciertos {hit.mean():.0%} vs {exp.mean():.0%} z={z:+.2f}")
