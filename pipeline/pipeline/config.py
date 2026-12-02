from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Agregar un commodity = agregar una entrada aqui (y correr el pipeline).
# cot_code: contrato en la CFTC (Disaggregated Futures Only).
# roll (opcional): regla de cambio de contrato a neutralizar en datos reales (ver rolls.py).
# usda (opcional): consulta NASS de condicion de cultivos (Crop Progress).
# eia (opcional): tipo de inventario semanal de la EIA (crude | gas).
# sample_price: ultimo precio de la serie sintetica (solo modo --sample).
COMMODITIES = {
    # Agricultura
    "soybeans": {"name": "Soybeans", "group": "agriculture", "ticker": "ZS=F", "unit": "USc/bu", "sample_price": 1045.5, "cot_code": "005602", "roll": "cbot:1,3,5,7,8,9,11", "usda": {"commodity": "SOYBEANS", "class": "ALL CLASSES"}},
    "corn": {"name": "Corn", "group": "agriculture", "ticker": "ZC=F", "unit": "USc/bu", "sample_price": 438.25, "cot_code": "002602", "roll": "cbot:3,5,7,9,12", "usda": {"commodity": "CORN", "class": "ALL CLASSES"}},
    "wheat": {"name": "Wheat", "group": "agriculture", "ticker": "ZW=F", "unit": "USc/bu", "sample_price": 552.0, "cot_code": "001602", "roll": "cbot:3,5,7,9,12", "usda": {"commodity": "WHEAT", "class": "WINTER"}},
    # Energia
    "wti": {"name": "WTI crude oil", "group": "energy", "ticker": "CL=F", "unit": "USD/bbl", "sample_price": 62.1, "cot_code": "067651", "eia": "crude"},
    "brent": {"name": "Brent crude oil", "group": "energy", "ticker": "BZ=F", "unit": "USD/bbl", "sample_price": 66.05, "cot_code": "06765T", "eia": "crude"},
    "natgas": {"name": "Natural gas", "group": "energy", "ticker": "NG=F", "unit": "USD/MMBtu", "sample_price": 3.42, "cot_code": "023651", "roll": "ng", "eia": "gas"},
    # Metales
    "gold": {"name": "Gold", "group": "metals", "ticker": "GC=F", "unit": "USD/oz", "sample_price": 2650.4, "cot_code": "088691"},
    "silver": {"name": "Silver", "group": "metals", "ticker": "SI=F", "unit": "USD/oz", "sample_price": 31.2, "cot_code": "084691"},
    "copper": {"name": "Copper", "group": "metals", "ticker": "HG=F", "unit": "USD/lb", "sample_price": 4.35, "cot_code": "085692"},
}
GROUPS = ["agriculture", "energy", "metals"]

# Horizontes en dias habiles.
HORIZONS = {"1W": 5, "3M": 63}

MODEL_VERSION = "v1.1.0"
MIN_TRAIN_ROWS = 750
WARMUP = 200  # filas iniciales sin indicadores completos (SMA 200)
DEAD_BAND = 0.25  # neutral si |retorno esperado| < DEAD_BAND * sigma del horizonte
QUANTILES = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]


def data_dir(sample: bool) -> Path:
    base = ROOT / "data"
    return base / "sample" if sample else base
