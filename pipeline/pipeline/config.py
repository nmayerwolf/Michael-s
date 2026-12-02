from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Agregar un commodity = agregar una entrada aqui (y correr el pipeline).
COMMODITIES = {
    # Agricultura
    "soybeans": {"name": "Soybeans", "group": "agriculture", "ticker": "ZS=F", "unit": "USc/bu"},
    "corn": {"name": "Corn", "group": "agriculture", "ticker": "ZC=F", "unit": "USc/bu"},
    "wheat": {"name": "Wheat", "group": "agriculture", "ticker": "ZW=F", "unit": "USc/bu"},
    # Energia
    "wti": {"name": "WTI crude oil", "group": "energy", "ticker": "CL=F", "unit": "USD/bbl"},
    "brent": {"name": "Brent crude oil", "group": "energy", "ticker": "BZ=F", "unit": "USD/bbl"},
    "natgas": {"name": "Natural gas", "group": "energy", "ticker": "NG=F", "unit": "USD/MMBtu"},
    # Metales
    "gold": {"name": "Gold", "group": "metals", "ticker": "GC=F", "unit": "USD/oz"},
    "silver": {"name": "Silver", "group": "metals", "ticker": "SI=F", "unit": "USD/oz"},
    "copper": {"name": "Copper", "group": "metals", "ticker": "HG=F", "unit": "USD/lb"},
}
GROUPS = ["agriculture", "energy", "metals"]

# Horizontes en dias habiles.
HORIZONS = {"1W": 5, "3M": 63}

MODEL_VERSION = "v1.0.0"
MIN_TRAIN_ROWS = 750
WARMUP = 200  # filas iniciales sin indicadores completos (SMA 200)
DEAD_BAND = 0.25  # neutral si |retorno esperado| < DEAD_BAND * sigma del horizonte
QUANTILES = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]


def data_dir(sample: bool) -> Path:
    base = ROOT / "data"
    return base / "sample" if sample else base
