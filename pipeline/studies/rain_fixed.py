import _paths  # noqa: F401 - trabaja dentro de studies/data/
import math, numpy as np, pandas as pd, sys
sys.argv=["x"]; S = ""; exec(open("../conv_macro.py").read().split("usd, real, chn")[0])
from pipeline import rolls
from pipeline.config import COMMODITIES
def px(k):
    d = pd.read_parquet(f"../../../data/prices/{k}.parquet"); d["date"] = pd.to_datetime(d.date).astype("datetime64[ns]")
    d, _ = rolls.neutralize(d[["date","open","high","low","close","volume"]], COMMODITIES[k].get("roll")); return d.set_index("date").close
cases = [("soybeans", ["matogrosso","parana","pampa"], [(1,15),(2,15)]), ("corn", ["matogrosso","parana","pampa"], [(1,15),(2,15)]), ("wheat", ["pampa"], [(10,15)])]
rows = []
for k, regs, days in cases:
    c = px(k)
    for (mo, dy) in days:
        dates = [pd.Timestamp(y, mo, dy) for y in range(2001, 2026)]
        p = np.nanmean([rain_pct(r, dates) for r in regs], axis=0)
        for t, pp in zip(dates, p):
            i = c.index.searchsorted(t)
            for hn, h in (("3M", 63), ("6M", 126)):
                if i + h < len(c) and not np.isnan(pp): rows.append((k, hn, t.year, pp, np.log(c.iloc[i+h] / c.iloc[i])))
d = pd.DataFrame(rows, columns=["m","h","yr","pct","fwd"])
for hn in ("3M","6M"):
    s = d[d.h == hn]; dry, wet = s[s.pct <= 0.25], s[s.pct >= 0.75]
    print(f"{hn}: seca (<=25%) n={len(dry)} suben {((dry.fwd>0).mean()*100):.0f}% ret {dry.fwd.mean()*100:+.1f}% | humeda (>=75%) n={len(wet)} suben {((wet.fwd>0).mean()*100):.0f}% ret {wet.fwd.mean()*100:+.1f}% | base {((s.fwd>0).mean()*100):.0f}% (n={len(s)})")
