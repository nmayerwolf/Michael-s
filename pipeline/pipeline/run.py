"""Pipeline nocturno. Uso: uv run python -m pipeline.run [--sample] [--only soybeans]"""
import argparse
import sys

from pipeline import prices
from pipeline.config import COMMODITIES, data_dir


def run_prices(sample: bool, only: list[str]) -> dict[str, list[str]]:
    """Descarga, valida y guarda precios. Si una fuente falla, avisa: nunca inventa datos."""
    conn = prices.SampleConnector() if sample else prices.YahooConnector()
    out_dir = data_dir(sample) / "prices"
    report: dict[str, list[str]] = {}
    for key in only:
        c = COMMODITIES[key]
        df = conn.fetch(c["ticker"] if not sample else key)
        df, warns = conn.validate(df)
        prices.save(df, out_dir / f"{key}.parquet")
        report[key] = warns
        print(f"[prices] {key}: {len(df)} filas hasta {df['date'].iloc[-1].date()}", flush=True)
        for w in warns:
            print(f"[prices] {key}: aviso: {w}", flush=True)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="datos sinteticos, sin red")
    ap.add_argument("--only", nargs="*", default=list(COMMODITIES), help="mercados a procesar")
    args = ap.parse_args(argv)
    unknown = [k for k in args.only if k not in COMMODITIES]
    if unknown:
        print(f"Mercados desconocidos: {unknown}", file=sys.stderr)
        return 2
    try:
        run_prices(args.sample, args.only)
    except Exception as e:  # noqa: BLE001 - fuente caida o datos invalidos: abortar, no inventar
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
