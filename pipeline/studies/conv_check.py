import _paths  # noqa: F401 - trabaja dentro de studies/data/
import pandas as pd, numpy as np
df = pd.read_pickle("conv_tech.pkl")
for hn in ("3M","6M","12M"):
    s = df[df.h==hn]
    print(f"\n{hn}: suben % por periodo")
    for a,b in [(2001,2009),(2010,2017),(2018,2026)]:
        x = s[(s.date.dt.year>=a)&(s.date.dt.year<=b)]
        hi = x[x.score>=3]; lo = x[x.score<=-3]
        f = lambda y: (y.fwd>0).mean()*100 if len(y) else float('nan')
        print(f"  {a}-{b}: alcista n={len(hi):3d} {f(hi):3.0f}% | bajista n={len(lo):3d} {f(lo):3.0f}% | base {f(x):3.0f}%")
    out=[]
    for m,x in s.groupby("m"):
        hi = x[x.score>=3]; out.append(f"{m[:4]} {len(hi)}:{((hi.fwd>0).mean()*100 if len(hi) else float('nan')):.0f}%")
    print("  alcista por mercado:", " | ".join(out))
    hi = s[s.score>=3]; print("  trimestres distintos con señal alcista:", hi.date.dt.to_period('Q').nunique(), "de", len(hi), "señales")
