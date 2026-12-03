import _paths  # noqa: F401 - trabaja dentro de studies/data/
import math, numpy as np, pandas as pd
S = ""
df = pd.read_pickle("conv_tech.pkl"); df["date"] = df["date"].astype("datetime64[ns]"); df = df.sort_values("date")
GR = ["soybeans","corn","wheat"]
# --- COT (rank 3y)
from pipeline import cot as C
parts = []
for k in df.m.unique():
    c = pd.read_parquet(S + f"cot_{k}.parquet"); f = C.weekly_features(c); f["cot_known_at"] = f["cot_known_at"].astype("datetime64[ns]")
    x = df[df.m == k]
    m = pd.merge_asof(x, f[["cot_known_at","mm_rank3y","mm_chg4w"]].sort_values("cot_known_at"), left_on="date", right_on="cot_known_at", direction="backward")
    parts.append(m)
df = pd.concat(parts)
df["cot"] = np.where(df.mm_rank3y >= 0.9, -1, np.where(df.mm_rank3y <= 0.1, 1, 0))      # reversion en extremos
df["cot_tf"] = np.where(df.mm_rank3y >= 0.9, 1, np.where(df.mm_rank3y <= 0.1, -1, 0))   # seguimiento (alternativa)
df.loc[df.mm_rank3y.isna(), ["cot","cot_tf"]] = np.nan
# --- ENSO (solo granos)
oni = pd.read_parquet(S + "oni.parquet"); oni["known_at"] = oni["known_at"].astype("datetime64[ns]"); oni = oni.sort_values("known_at")
df = pd.merge_asof(df.sort_values("date"), oni[["known_at","oni"]], left_on="date", right_on="known_at", direction="backward")
df["enso"] = np.where(df.m.isin(GR), np.where(df.oni <= -0.5, 1, 0), np.nan)  # La Nina -> +1 (riesgo de cosecha Sudamerica)
# --- Sequia (solo granos): % D1+ vs su percentil de 5 años
dm = pd.read_parquet(S + "drought.parquet"); dm["known_at"] = dm["known_at"].astype("datetime64[ns]"); dm = dm.sort_values("known_at")
dm["d1p"] = dm.d1
dm["rank5"] = dm.d1p.rolling(260, min_periods=156).apply(lambda w: float((w <= w[-1]).mean()), raw=True)
df = pd.merge_asof(df.sort_values("date"), dm[["known_at","rank5"]].rename(columns={"known_at":"dk"}), left_on="date", right_on="dk", direction="backward")
df["drought"] = np.where(df.m.isin(GR), np.where(df.rank5 >= 0.8, 1, 0), np.nan)
df.to_pickle("conv_all.pkl")

def rep(s, label, mask):
    x = s[mask]
    if len(x) < 8: return f"  {label:34s} n={len(x):3d}  (muestra insuficiente)"
    p = (x.fwd > 0).mean(); b = (s.fwd > 0).mean()
    z = (p - b) / math.sqrt(b * (1 - b) / len(x))
    return f"  {label:34s} n={len(x):3d}  suben={p*100:3.0f}%  (base {b*100:.0f}%, z={z:+.1f})  retorno medio={x.fwd.mean()*100:+5.1f}%"

for hn in ("3M","6M","12M"):
    s = df[(df.h == hn) & df.mm_rank3y.notna()].copy()   # misma muestra desde 2008 para comparar
    print(f"\n=== {hn} (desde {s.date.min():%Y}, n={len(s)}, base {((s.fwd>0).mean()*100):.0f}%)")
    print(rep(s, "tecnico solo: score>=3", s.score >= 3))
    s["fscore"] = s[["trend","mom","range","season"]].sum(axis=1) + s.cot.fillna(0) + s.enso.fillna(0) + s.drought.fillna(0)
    print(rep(s, "tecnico+fund: score>=3", s.fscore >= 3))
    print(rep(s, "tecnico+fund: score>=4", s.fscore >= 4))
    print(rep(s, "tecnico+fund: score<=-3", s.fscore <= -3))
    print("  -- fundamentals solos --")
    print(rep(s, "COT extremo corto (rank<=10%)", s.cot > 0)); print(rep(s, "COT extremo largo (rank>=90%)", s.cot < 0))
    g = s[s.m.isin(GR)]
    print(rep(g, "granos: La Nina", g.enso > 0)); print(rep(g, "granos: sequia alta (rank5>=80%)", g.drought > 0))
    print(rep(g, "granos: La Nina Y sequia", (g.enso > 0) & (g.drought > 0)))
