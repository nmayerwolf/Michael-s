"""Factores macro y lluvia de Sudamerica. Reglas fijadas ANTES de mirar resultados."""
import _paths  # noqa: F401 - trabaja dentro de studies/data/
import math, numpy as np, pandas as pd
from statistics import NormalDist
S = ""
H = {"3M": 63, "6M": 126, "12M": 252}
base = pd.read_pickle("conv_all.pkl")[["m","h","date","fwd","score"]].copy()
base["date"] = base.date.astype("datetime64[ns]")

def load(n):
    d = pd.read_parquet(S + n + ".parquet"); d["known_at"] = d.known_at.astype("datetime64[ns]")
    return d.sort_values("known_at").reset_index(drop=True)

def change_vote(d, h, sign):
    """Cambio pasado en h dias habiles; > +-0.5 desvios (desvio expansivo, >=2 anios) -> voto = sign * (+1/-1)."""
    v = d.value; chg = v - v.shift(h); sd = chg.expanding(min_periods=504).std()
    vote = np.where(chg > 0.5 * sd, 1, np.where(chg < -0.5 * sd, -1, 0)) * sign
    return pd.DataFrame({"known_at": d.known_at, "vote": np.where(sd.isna(), np.nan, vote)}).dropna()

def level_vote(d):
    """China: nivel de confianza empresarial vs su mediana expansiva (>=3 anios): arriba +1, abajo -1."""
    med = d.value.expanding(min_periods=36).median()
    return pd.DataFrame({"known_at": d.known_at, "vote": np.where(med.isna(), np.nan, np.where(d.value > med, 1, -1))}).dropna()

def attach(x, feat):
    m = pd.merge_asof(x.sort_values("date"), feat, left_on="date", right_on="known_at", direction="backward")
    return m["vote"].values

def rain_pct(region, dates, win=60):
    """Percentil de la lluvia de los ultimos 60 dias (con 5 dias de rezago) frente al mismo dia de AÑOS ANTERIORES."""
    r = pd.read_parquet(S + f"rain_{region}.parquet").set_index("date").precip
    R = r.rolling(win).sum()
    res = []
    for t in dates:
        t0 = t - pd.Timedelta(days=5); cur = R.get(t0, np.nan)
        prev = []
        for y in range(t0.year - 1, 1999, -1):
            try: tt = t0.replace(year=y)
            except ValueError: tt = t0.replace(year=y, day=28)
            v = R.get(tt, np.nan)
            if not np.isnan(v): prev.append(v)
        res.append(float(np.mean(np.array(prev) <= cur)) if len(prev) >= 5 and not np.isnan(cur) else np.nan)
    return np.array(res)

usd, real, chn = load("usd"), load("real10"), load("chn_conf")
rows = []
for hn, h in H.items():
    x = base[base.h == hn].copy(); x["v"] = np.nan; x["factor"] = ""
    parts = []
    # 1) dolar: se debilita -> +1 ; metales
    for fac, ms, vote in [("USD (metales)", ["gold","silver","copper"], change_vote(usd, h, -1)),
                          ("Tasas reales 10a (oro y plata)", ["gold","silver"], change_vote(real, h, -1)),
                          ("Confianza China (cobre)", ["copper"], level_vote(chn))]:
        y = x[x.m.isin(ms)].sort_values("date").copy(); y["v"] = attach(y, vote); y["factor"] = fac; parts.append(y)
    # 4) lluvia Sudamerica (granos): seca (percentil <=25) +1 / humeda (>=75) -1; solo dic-mar (soja y maiz) ; trigo: pampa sep-dic
    y = x[x.m.isin(["soybeans","corn"])].sort_values("date").copy()
    p = np.nanmean([rain_pct(r, y.date) for r in ("matogrosso","parana","pampa")], axis=0)
    inseason = y.date.dt.month.isin([12,1,2,3]).values
    y["v"] = np.where(inseason & (p <= 0.25), 1, np.where(inseason & (p >= 0.75), -1, np.where(inseason, 0, np.nan)))
    y["factor"] = "Lluvia Sudamerica dic-mar (soja y maiz)"; parts.append(y)
    y = x[x.m == "wheat"].sort_values("date").copy(); p = rain_pct("pampa", y.date)
    inseason = y.date.dt.month.isin([9,10,11,12]).values
    y["v"] = np.where(inseason & (p <= 0.25), 1, np.where(inseason & (p >= 0.75), -1, np.where(inseason, 0, np.nan)))
    y["factor"] = "Lluvia pampa sep-dic (trigo)"; parts.append(y)
    rows.append(pd.concat(parts).assign(h=hn))
d = pd.concat(rows).dropna(subset=["v"]); d.to_pickle("conv_macro.pkl")

NT = 5 * 3   # 5 factores x 3 plazos
zc = NormalDist().inv_cdf(1 - 0.05 / NT / 2)
print(f"Comparaciones nuevas: {NT}; umbral Bonferroni (dos colas) z = {zc:.2f}\n")
for fac, g in d.groupby("factor", sort=False):
    print(fac)
    for hn in H:
        s = g[g.h == hn]; a, b = s[s.v > 0], s[s.v < 0]; z0 = s[s.v == 0]
        pa, pb = (a.fwd > 0).mean(), (b.fwd > 0).mean()
        if len(a) >= 8 and len(b) >= 8:
            se = math.sqrt(pa*(1-pa)/len(a) + pb*(1-pb)/len(b)); zz = (pa - pb) / se
            print(f"  {hn}: +1 n={len(a):3d} suben {pa*100:3.0f}% | -1 n={len(b):3d} suben {pb*100:3.0f}% | diferencia {100*(pa-pb):+4.0f} pts z={zz:+.2f} {'<-- supera Bonferroni' if abs(zz)>=zc else ''}  (neutral n={len(z0)})")
        else: print(f"  {hn}: +1 n={len(a)}  -1 n={len(b)}  (muestra insuficiente)  neutral n={len(z0)}")
