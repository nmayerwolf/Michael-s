import _paths  # noqa: F401 - trabaja dentro de studies/data/
import io, json, pandas as pd, time
from urllib.request import Request, urlopen
def get(u): return urlopen(Request(u, headers={"User-Agent": "commodity-intelligence/1.0"}), timeout=120).read().decode()
for sid, name in [("DTWEXBGS","usd"),("DFII10","real10"),("CHNBSCICP02STSAM","chn_conf")]:
    d = pd.read_csv(io.StringIO(get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")))
    d.columns = ["observed_at","value"]; d["observed_at"] = pd.to_datetime(d.observed_at).astype("datetime64[ns]")
    d["value"] = pd.to_numeric(d.value, errors="coerce"); d = d.dropna()
    lag = {"usd": 7, "real10": 1, "chn_conf": 75}[name]   # dolar: semanal con rezago; tasas: diario; OECD mensual: ~45 dias tras fin de mes (+margen)
    if name == "chn_conf": d["observed_at"] = d.observed_at + pd.offsets.MonthEnd(0)
    d["known_at"] = d.observed_at + pd.Timedelta(days=lag)
    d.to_parquet(f"{name}.parquet"); print(name, len(d), d.observed_at.min().date(), d.observed_at.max().date())
REG = {"matogrosso": (-13.0, -56.0), "parana": (-24.5, -51.5), "pampa": (-33.0, -61.0)}
for k, (la, lo) in REG.items():
    rows = []
    for y0, y1 in [(1999, 2012), (2013, 2026)]:
        j = json.loads(get(f"https://archive-api.open-meteo.com/v1/archive?latitude={la}&longitude={lo}&start_date={y0}-01-01&end_date={min(y1,2026)}-{'11-25' if y1==2026 else '12-31'}&daily=precipitation_sum&timezone=UTC"))
        rows.append(pd.DataFrame({"date": pd.to_datetime(j["daily"]["time"]), "precip": j["daily"]["precipitation_sum"]}))
        time.sleep(3)
    d = pd.concat(rows).drop_duplicates("date"); d["date"] = d.date.astype("datetime64[ns]")
    d.to_parquet(f"rain_{k}.parquet"); print("rain", k, len(d), d.date.min().date(), d.date.max().date(), "NaN:", int(d.precip.isna().sum()))
