"""Pipeline nocturno. Uso: uv run python -m pipeline.run [--sample] [--only soybeans corn]

Orden: descarga y validacion (de TODOS los mercados) -> indicadores -> backtest y pronostico
-> registro solo-anexar -> resultados vencidos -> JSON de la web.
Si la fuente de PRECIOS falla se aborta con error: nunca se inventan datos.
Si falla la de posicionamiento (CFTC) se sigue con el modelo de solo precios y se avisa fuerte;
el registro anota en `inputs` que insumos uso cada pronostico.
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd

from pipeline import (
    backtest,
    context,
    cot,
    eia,
    export,
    forecast,
    ledger,
    news,
    prices,
    rolls,
    trend_ledger,
    usda,
)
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
        if not sample:  # solo datos reales: nunca registrar un pronostico con una barra parcial
            df, w2 = prices.drop_incomplete(df)
            df, w3 = rolls.neutralize(df, c.get("roll"))
            warns += w2 + w3
        prices.save(df, out_dir / f"{key}.parquet")
        dfs[key] = df
        print(f"[prices] {key}: {len(df)} filas hasta {df['date'].iloc[-1].date()}", flush=True)
        for w in warns:
            print(f"[prices] {key}: aviso: {w}", flush=True)
    return dfs


def run_cot(sample: bool, only: list[str]) -> dict[str, pd.DataFrame | None]:
    """Descarga y valida COT. Un fallo degrada a None (sin COT) con aviso visible, no aborta."""
    conn = cot.SampleCotConnector() if sample else cot.CotConnector()
    out: dict[str, pd.DataFrame | None] = {}
    for key in only:
        try:
            df, warns = conn.validate(conn.fetch(COMMODITIES[key]["cot_code"]))
        except Exception as e:  # noqa: BLE001 - CFTC caida: seguir sin COT, avisando
            print(f"[cot] AVISO {key}: sin posicionamiento hoy ({e})", file=sys.stderr, flush=True)
            out[key] = None
            continue
        out[key] = df
        print(f"[cot] {key}: {len(df)} reportes hasta {df['observed_at'].iloc[-1].date()}", flush=True)
        for w in warns:
            print(f"[cot] {key}: aviso: {w}", flush=True)
    return out


def run_eia(sample: bool, only: list[str]) -> dict[str, pd.DataFrame | None]:
    """Descarga y valida inventarios EIA (solo mercados con `eia`). Un fallo degrada a None, avisando."""
    keys = [k for k in only if COMMODITIES[k].get("eia")]
    if not sample and keys and not os.environ.get("EIA_API_KEY"):
        print("[eia] AVISO: sin EIA_API_KEY, se sigue sin inventarios", file=sys.stderr, flush=True)
        return dict.fromkeys(keys)
    conn = eia.SampleEiaConnector() if sample else eia.EiaConnector()
    out: dict[str, pd.DataFrame | None] = {}
    for key in keys:
        try:
            df, warns = conn.validate(conn.fetch(COMMODITIES[key]["eia"]))
        except Exception as e:  # noqa: BLE001 - EIA caida: seguir sin inventarios, avisando
            print(f"[eia] AVISO {key}: sin inventarios hoy ({e})", file=sys.stderr, flush=True)
            out[key] = None
            continue
        out[key] = df
        print(f"[eia] {key}: {len(df)} semanas hasta {df['observed_at'].iloc[-1].date()}", flush=True)
        for w in warns:
            print(f"[eia] {key}: aviso: {w}", flush=True)
    return out


def run_usda(sample: bool, only: list[str]) -> dict[str, pd.DataFrame | None]:
    """Descarga y valida la condicion de cultivos (solo mercados con `usda`). Un fallo degrada a None, avisando."""
    keys = [k for k in only if COMMODITIES[k].get("usda")]
    if not sample and keys and not os.environ.get("USDA_API_KEY"):
        print("[usda] AVISO: sin USDA_API_KEY, se sigue sin condicion de cultivos", file=sys.stderr, flush=True)
        return dict.fromkeys(keys)
    conn = usda.SampleUsdaConnector() if sample else usda.UsdaConnector()
    out: dict[str, pd.DataFrame | None] = {}
    for key in keys:
        try:
            df, warns = conn.validate(conn.fetch(COMMODITIES[key]["usda"]))
        except Exception as e:  # noqa: BLE001 - NASS caida: seguir sin condicion de cultivos, avisando
            print(f"[usda] AVISO {key}: sin condicion de cultivos hoy ({e})", file=sys.stderr, flush=True)
            out[key] = None
            continue
        out[key] = df
        print(f"[usda] {key}: {len(df)} semanas hasta {df['observed_at'].iloc[-1].date()}", flush=True)
        for w in warns:
            print(f"[usda] {key}: aviso: {w}", flush=True)
    return out


def _backfill_sample(fc_path: Path, key: str, feat: pd.DataFrame) -> None:
    """Datos de ejemplo: pronosticos semanales pasados, calculados punto a punto (causales)."""
    n = len(feat)
    for k in range(BACKFILL_WEEKS, 0, -1):
        i = n - 1 - 5 * k
        for h in HORIZONS:
            ledger.add_forecast(fc_path, key, forecast.forecast_at(feat, i, h))


def run_markets(dfs: dict[str, pd.DataFrame], cots: dict[str, pd.DataFrame | None], sample: bool,
                eias: dict[str, pd.DataFrame | None] | None = None,
                usdas: dict[str, pd.DataFrame | None] | None = None,
                headlines: list[dict] | None = None,
                ctx: dict[str, pd.DataFrame] | None = None) -> None:
    base = data_dir(sample)
    fc_path, out_path = base / "ledger" / "forecasts.jsonl", base / "ledger" / "outcomes.jsonl"
    seed = sample and not fc_path.exists()
    markets = []
    for key, df in dfs.items():
        cot_df = cots.get(key)
        cf = cot.weekly_features(cot_df) if cot_df is not None else None
        eia_df = (eias or {}).get(key)
        ef = eia.weekly_features(eia_df) if eia_df is not None else None
        usda_df = (usdas or {}).get(key)
        uf = usda.weekly_features(usda_df) if usda_df is not None else None
        feat = forecast.build_features(df, cf, ef, uf)
        n = len(feat)
        if seed:
            _backfill_sample(fc_path, key, feat)
        fcs, bts, cmps, used = {}, {}, {}, {}
        ecmps, eused, ucmps, uused = {}, {}, {}, {}
        for h in HORIZONS:
            # ablacion pareada: el COT entra al modelo solo si mejora de forma convincente
            cmp = backtest.compare_cot(feat, h) if cf is not None else {"available": False, "adopt": False}
            use = bool(cmp["adopt"])
            ecmp = backtest.compare_eia(feat, h) if ef is not None else {"available": False, "adopt": False}
            use_e = bool(ecmp["adopt"])
            ucmp = backtest.compare_usda(feat, h) if uf is not None else {"available": False, "adopt": False}
            # fuera de campaña no hay dato fresco: aunque se haya adoptado, hoy no se puede usar
            use_u = bool(ucmp["adopt"]) and bool(feat[list(usda.USDA_FEATURES)].iloc[-1].notna().all())
            bt = backtest.run_backtest(df, h, feat, use_cot=use, use_eia=use_e, use_usda=use_u)
            f = forecast.forecast_at(feat, n - 1, h, skill=bt["skill_component"],
                                     gate_passed=bt["gate"]["passed"], use_cot=use, use_eia=use_e, use_usda=use_u)
            ecmps[h], eused[h], ucmps[h], uused[h] = ecmp, use_e, ucmp, use_u
            status, _ = ledger.add_or_correct(fc_path, key, f)
            if status == "corrected":
                print(f"[ledger] AVISO {key} {h}: la fuente reescribio el cierre del {f['last_data_date']}; "
                      "pronostico corregido con una linea nueva", file=sys.stderr, flush=True)
            fcs[h], bts[h], cmps[h], used[h] = f, bt, cmp, use
        fund = export.cot_block(cot_df, cf, cmps, used)
        if COMMODITIES[key].get("usda"):
            fund["usda"] = export.usda_block(COMMODITIES[key]["usda"]["commodity"], usda_df, uf,
                                             pd.Timestamp(fcs["1W"]["as_of"]), ucmps, uused)
        if COMMODITIES[key].get("eia"):
            fund["eia"] = export.eia_block(COMMODITIES[key]["eia"], eia_df, ef, ecmps, eused)
        rule = COMMODITIES[key].get("roll")
        adj = {"rolls": len(rolls.roll_days(rule, df["date"]))} if rule and not sample else None
        markets.append(export.build_market(key, COMMODITIES[key], df, feat, fcs, bts, fund, adj,
                                           context.readings(ctx or {}, key, pd.Timestamp(fcs["1W"]["as_of"]))))
        print(f"[forecast] {key}: 1W {fcs['1W']['direction']}, 3M {fcs['3M']['direction']}"
              f" | COT en modelo: {used}"
              + (f" | EIA en modelo: {eused}" if ef is not None else "")
              + (f" | USDA en modelo: {uused}" if uf is not None else ""), flush=True)
    # las tendencias publicadas tambien quedan anotadas (solo-anexar) y se comparan con lo que paso despues
    tr_path, tr_out = (base / "ledger" / f for f in trend_ledger.FILES)
    added = sum(trend_ledger.record(tr_path, d["id"], d["trend"], d["last_date"], d["last_close"])
                for d, _ in markets)
    resolved = trend_ledger.resolve(tr_path, tr_out, dfs)
    print(f"[trends] {added} tendencias anotadas, {resolved} resultados nuevos", flush=True)
    new = ledger.resolve_outcomes(fc_path, out_path, dfs)
    print(f"[ledger] {len(new)} resultados nuevos", flush=True)
    errors = ledger.verify(fc_path) + ledger.verify(out_path) + trend_ledger.verify(base / "ledger")
    if errors:
        raise RuntimeError("registro corrupto: " + "; ".join(errors[:3]))
    export.write_all(base / "export", markets, fc_path, out_path, sample, headlines)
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
        run_markets(dfs, run_cot(args.sample, args.only), args.sample, run_eia(args.sample, args.only),
                    run_usda(args.sample, args.only),
                    news.sample_items() if args.sample else news.collect(),
                    context.sample_data() if args.sample else context.collect())
    except Exception as e:  # noqa: BLE001 - fuente caida o datos invalidos: abortar, no inventar
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
