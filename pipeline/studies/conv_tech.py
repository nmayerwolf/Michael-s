"""Convergencia de factores tecnicos (precio solo) vs retorno futuro a 3M/6M/12M. Muestras no solapadas."""
import _paths  # noqa: F401 - trabaja dentro de studies/data/
import math, numpy as np, pandas as pd
from pipeline import rolls
from pipeline.config import COMMODITIES

H = {"3M": 63, "6M": 126, "12M": 252}

def load(k):
    d = pd.read_parquet(f"../../../data/prices/{k}.parquet"); d["date"] = pd.to_datetime(d["date"])
    d = d[["date","open","high","low","close","volume"]]
    d, _ = rolls.neutralize(d, COMMODITIES[k].get("roll"))
    return d.reset_index(drop=True)

def season_vote(d, t, h, fwd):
    """Voto estacional causal: solo usa ventanas del mismo dia del año cuyo resultado ya se conocia en t."""
    doy = d["date"].dt.dayofyear.values; date = d["date"].values
    idx = np.where((np.abs(doy[:t] - doy[t]) <= 7) & (np.arange(t) + h <= t))[0]
    # una muestra por año
    yrs = pd.Series(d["date"].dt.year.values[idx], index=idx).drop_duplicates(keep="first").index.values
    if len(yrs) < 5: return 0
    f = fwd[yrs]; f = f[~np.isnan(f)]
    if len(f) < 5: return 0
    up = (f > 0).mean()
    return 1 if up >= 0.65 else (-1 if up <= 0.35 else 0)

rows = []
for k in COMMODITIES:
    d = load(k); c = d["close"]; lc = np.log(c)
    r = lc.diff(); vol = r.rolling(60).std()
    sma50, sma200 = c.rolling(50).mean(), c.rolling(200).mean()
    hi, lo = c.rolling(252).max(), c.rolling(252).min()
    pos = (c - lo) / (hi - lo)
    for hn, h in H.items():
        fwd = (lc.shift(-h) - lc).values
        mom = (lc - lc.shift(h)).values
        for t in range(260, len(d) - h, h):
            v = {}
            v["trend"] = 1 if (c[t] > sma50[t] > sma200[t]) else (-1 if (c[t] < sma50[t] < sma200[t]) else 0)
            m = mom[t] / (vol[t] * math.sqrt(h)) if vol[t] > 0 else 0
            v["mom"] = 1 if m > 0.5 else (-1 if m < -0.5 else 0)
            v["range"] = 1 if pos[t] > 0.8 else (-1 if pos[t] < 0.2 else 0)
            v["season"] = season_vote(d, t, h, fwd)
            rows.append(dict(m=k, h=hn, date=d["date"][t], fwd=fwd[t], z=fwd[t]/(vol[t]*math.sqrt(h)), **v))
df = pd.DataFrame(rows).dropna()
df["score"] = df[["trend","mom","range","season"]].sum(axis=1)
df["ups"] = (df[["trend","mom","range","season"]] > 0).sum(axis=1)
df["downs"] = (df[["trend","mom","range","season"]] < 0).sum(axis=1)
df.to_pickle("conv_tech.pkl")

def binom_p(k, n, p0):
    # p-valor unilateral aprox normal
    if n == 0: return float("nan")
    se = math.sqrt(p0*(1-p0)/n); return 1 - 0.5*(1+math.erf(((k/n - p0)/se)/math.sqrt(2)))

for hn in H:
    s = df[df.h == hn]; base = (s.fwd > 0).mean()
    print(f"\n=== {hn}: n={len(s)}  tasa base de subidas={base*100:.0f}%  (fechas {s.date.min():%Y}-{s.date.max():%Y})")
    for name, mask in [("score >=3", s.score >= 3), ("score 2", s.score == 2), ("score 1", s.score == 1), ("score 0", s.score == 0),
                       ("score -1", s.score == -1), ("score -2", s.score == -2), ("score <=-3", s.score <= -3)]:
        x = s[mask]
        if len(x): print(f"  {name:11s} n={len(x):4d}  suben={((x.fwd>0).mean()*100):3.0f}%  z medio={x.z.mean():+.2f}  retorno medio={x.fwd.mean()*100:+5.1f}%")
    # por factor
    for f in ("trend","mom","range","season"):
        a, b = s[s[f] > 0], s[s[f] < 0]
        if len(a) and len(b): print(f"  factor {f:6s}: +1 n={len(a):3d} suben {((a.fwd>0).mean()*100):3.0f}% | -1 n={len(b):3d} suben {((b.fwd>0).mean()*100):3.0f}%")
