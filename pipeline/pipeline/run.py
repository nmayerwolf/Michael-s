"""Pipeline nocturno. Uso: uv run python -m pipeline.run [--sample] [--only soybeans corn]

Orden: descarga y validacion (de TODOS los mercados) -> indicadores -> backtest y pronostico
-> registro solo-anexar -> resultados vencidos -> JSON de la web.
Si una fuente falla se aborta con error: nunca se inventan datos.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

from pipeline import backtest, export, forecast, ledger, prices
from pipeline.config import COMMODITIES, HORIZONS, data_dir

BACKFILL_WEEKS = 12  # solo --sample: semanas de historia con las que se inicializa el registro


def run_prices(sample: bool, only: list[str]) -> dict[str, pd.DataFrame]:
    """Descarga, valida y guarda precios de los mercados pedidos."""
    conn = prices.SampleConnector() if sample else prices.YahooConnector()
    out_dir = data_dir(sample) / "prices"
    dfs: dict[str, pd.DataFrame] = {}
    for key in only:
        c = COMMODITIES[key]
        raw = conn.fetch(key, last_price=c["sample_price"]) if sample else conn.fetch(c["ticker"])
        df, warns = conn.validate(raw)
        prices.save(df, out_dir / f"{key}.parquet")
        dfs[key] = df
        print(f"[prices] {key}: {len(df)} filas hasta {df['date'].iloc[-1].date()}", flush=True)
        for w in warns:
            print(f"[prices] {key}: aviso: {w}", flush=True)
    return dfs


def _backfill_sample(fc_path: Path, key: str, feat: pd.DataFrame) -> None:
    """Datos de ejemplo: pronosticos semanales pasados, calculados punto a punto (causales)."""
    n = len(feat)
    for k in range(BACKFILL_WEEKS, 0, -1):
        i = n - 1 - 5 * k
        for h in HORIZONS:
            ledger.add_forecast(fc_path, key, forecast.forecast_at(feat, i, h))


def run_markets(dfs: dict[str, pd.DataFrame], sample: bool) -> None:
    base = data_dir(sample)
    fc_path, out_path = base / "ledger" / "forecasts.jsonl", base / "ledger" / "outcomes.jsonl"
    seed = sample and not fc_path.exists()
    markets = []
    for key, df in dfs.items():
        feat = forecast.build_features(df)
        n = len(feat)
        if seed:
            _backfill_sample(fc_path, key, feat)
        fcs, bts = {}, {}
        for h in HORIZONS:
            bt = backtest.run_backtest(df, h, feat)
            f = forecast.forecast_at(feat, n - 1, h, skill=bt["skill_component"],
                                     gate_passed=bt["gate"]["passed"])
            ledger.add_forecast(fc_path, key, f)
            fcs[h], bts[h] = f, bt
        markets.append(export.build_market(key, COMMODITIES[key], df, feat, fcs, bts))
        print(f"[forecast] {key}: 1W {fcs['1W']['direction']}, 3M {fcs['3M']['direction']}", flush=True)
    new = ledger.resolve_outcomes(fc_path, out_path, dfs)
    print(f"[ledger] {len(new)} resultados nuevos", flush=True)
    errors = ledger.verify(fc_path) + ledger.verify(out_path)
    if errors:
        raise RuntimeError("registro corrupto: " + "; ".join(errors[:3]))
    export.write_all(base / "export", markets, fc_path, out_path, sample)
    print(f"[export] {base / 'export'}", flush=True)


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
        dfs = run_prices(args.sample, args.only)
        run_markets(dfs, args.sample)
    except Exception as e:  # noqa: BLE001 - fuente caida o datos invalidos: abortar, no inventar
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
