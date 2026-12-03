import _paths  # noqa: F401 - trabaja dentro de studies/data/
import io, json, pandas as pd
from urllib.request import Request, urlopen
from pipeline import cot
from pipeline.config import COMMODITIES

def get(url, hdr=None):
    return urlopen(Request(url, headers={"User-Agent": "commodity-intelligence/1.0", **(hdr or {})}), timeout=90).read().decode()

for k, c in COMMODITIES.items():
    df, w = cot.validate(cot.fetch_cot(c["cot_code"]))
    df.to_parquet(f"cot_{k}.parquet"); print("cot", k, len(df), df.observed_at.min().date(), w)

oni = pd.read_csv(io.StringIO(get("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt")), sep=r"\s+")
cen = {"DJF":1,"JFM":2,"FMA":3,"MAM":4,"AMJ":5,"MJJ":6,"JJA":7,"ASO":9,"SON":10,"OND":11,"NDJ":12,"JAS":8}
oni["month"] = oni.SEAS.map(cen)
oni["yr"] = oni.YR + (oni.SEAS == "NDJ").astype(int) * 0
oni["observed_at"] = pd.to_datetime(dict(year=oni.YR, month=oni.month, day=1)) + pd.offsets.MonthEnd(0)
oni["known_at"] = oni.observed_at + pd.Timedelta(days=10)
oni[["observed_at","known_at","ANOM"]].rename(columns={"ANOM":"oni"}).to_parquet("oni.parquet"); print("oni", len(oni), oni.observed_at.max().date())

rows = []
for y in range(2000, 2027):
    j = json.loads(get(f"https://usdmdataservices.unl.edu/api/USStatistics/GetDroughtSeverityStatisticsByAreaPercent?aoi=us&startdate=1/1/{y}&enddate=12/31/{y}&statisticsType=1", {"Accept":"application/json"}))
    rows += j
dm = pd.DataFrame(rows)
dm["observed_at"] = pd.to_datetime(dm.mapDate).dt.normalize()
dm["known_at"] = dm.observed_at + pd.Timedelta(days=3)  # mapa del martes, se publica el jueves
dm = dm.drop_duplicates("observed_at").sort_values("observed_at")
dm[["observed_at","known_at","d1","d2","d3","d4"]].to_parquet("drought.parquet"); print("drought", len(dm), dm.observed_at.min().date(), dm.observed_at.max().date())
