"""Los estudios leen y escriben en studies/data/ (no se versiona) y usan los precios de ../../../data/prices/."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
(HERE / "data").mkdir(exist_ok=True)
sys.path.insert(0, str(HERE.parent))  # para importar el paquete pipeline
os.chdir(HERE / "data")
