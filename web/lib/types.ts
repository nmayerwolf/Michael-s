// Tipos de los JSON que genera el pipeline (ver pipeline/pipeline/export.py).
export type Direction = "bullish" | "neutral" | "bearish";
export type HorizonKey = "1W" | "3M";
export type Level = "Low" | "Medium" | "High";

export interface Meta {
  sample: boolean;
  as_of: string;
  generated_at?: string; // hora UTC de la corrida del pipeline (ausente en exports anteriores)
  model_version: string;
  markets: number;
}

export interface Outlook {
  direction: Direction;
  confidence: Level;
  p_up: number;
}

export interface ProRow {
  exp_return: number;
  range80: [number, number];
  sigma_h: number;
  status: "Experimental" | "Validated";
  n_tested: number;
  brier_skill?: number | null;
  hit_rate?: number | null;
  gate_passed: boolean;
}

export interface NewsItem {
  title: string;
  url: string;
  source: string;
  published_at: string;
  tags: string[];
  groups: string[];
}

export interface NewsData {
  status: "ok" | "unavailable";
  generated_at?: string;
  items: NewsItem[];
}

export type TrendKey = "1W" | "3M" | "6M" | "12M";
export type TrendState = "up" | "down" | "sideways";
export type Solidity = "Low" | "Medium" | "High";

export interface TrendCard {
  state: TrendState;
  strong: boolean;
  label: string;
  verdict: string;
  solidity: Solidity | null;
}

export interface TrendDriver {
  id: string;
  kind: "technical" | "fundamental";
  vote: number;
  raw: number;
  text: string;
}

export interface Trend extends Omit<TrendCard, "solidity"> {
  score: number;
  drivers: TrendDriver[];
  conviction: { level: "high" | "lean" | "none" | "untested"; solidity: Solidity | null; n?: number; freq?: number; base?: number };
  text: { headline: string; body: string; verdict: string; testing: string };
}

export interface ContextItem {
  id: string;
  kind: "climate" | "macro";
  vote: number;
  raw: number;
  observed_at: string;
  text: string;
}

export interface Card {
  id: string;
  name: string;
  group: string;
  unit: string;
  last_close: number;
  change_pct: number;
  last_date: string;
  spark: number[];
  outlook: Record<HorizonKey, Outlook>;
  pro?: Record<HorizonKey, ProRow>; // ausente en exports anteriores
  trend?: Record<TrendKey, TrendCard>; // ausente en exports anteriores
}

export interface Group {
  id: string;
  name: string;
  blurb: string;
  markets: Card[];
}

export interface IndexData {
  groups: Group[];
  headlines: { title: string; body: string }[];
}

export interface Quantile {
  return: number;
  price: number;
}

export interface Scenario {
  prob_pct: number;
}

export interface ModelRow {
  id: string;
  name: string;
  exp_return: number;
  p_up: number;
  weight: string | null;
}

export interface Forecast {
  horizon: HorizonKey;
  horizon_days: number;
  last_data_date: string;
  target_date: string;
  last_close: number;
  direction: Direction;
  dead_band_pct: number;
  p_up: number;
  p_down: number;
  exp_return: number;
  exp_price: number;
  sigma_h: number;
  quantiles: Record<string, Quantile>;
  range50: [number, number];
  range80: [number, number];
  scenarios: Record<"bull" | "base" | "bear", Scenario>;
  touch: { level: number; prob: number };
  models: ModelRow[];
  ridge_drivers: { feature: string; label: string; sign: "+" | "-" }[];
  confidence: {
    score: number;
    level: Level;
    components: Record<string, number>;
    capped_by_skill_gate: boolean;
  };
  status: "Experimental" | "Validated";
  inputs?: { cot: boolean; eia?: boolean; usda?: boolean };
  invalidation: { id: string; text: string }[];
}

export interface FanPoint {
  t: number;
  median: number;
  lo50: number;
  hi50: number;
  lo80: number;
  hi80: number;
}

export interface Backtest {
  n: number;
  hit_rate?: number;
  hit_rate_base?: number;
  brier?: number;
  brier_base?: number;
  brier_skill?: number;
  coverage80?: number;
  gate: { passed: boolean; reasons: string[] };
}

export interface PathInfo {
  prob_pct: number;
  price: number;
  change: number;
}

export interface SimpleTexts {
  direction_label: string;
  banner: string;
  happen: string;
  reliability: string;
  paths_note: string;
  paths: Record<"higher" | "flat" | "lower", PathInfo>;
  change_mind: string[];
}

export interface HorizonData {
  forecast: Forecast;
  fan: FanPoint[];
  backtest: Backtest;
  simple: SimpleTexts;
}

export interface CotAblation {
  available: boolean;
  adopt: boolean;
  n?: number;
  first_date?: string;
  brier_without?: number;
  brier_with?: number;
  brier_change?: number;
  t_stat?: number;
  t_needed?: number;
  rmse_without?: number;
  rmse_with?: number;
  reasons?: string[];
}

export interface CotBlock {
  status: "ok" | "unavailable";
  observed_at?: string;
  known_at?: string;
  mm_net_oi?: number;
  mm_rank3y?: number | null;
  mm_chg4w?: number | null;
  pm_net_oi?: number;
  sentence?: string | null;
  history?: { date: string[]; mm_net_oi: number[] };
  used_in_model?: Record<HorizonKey, boolean>;
  ablation?: Record<HorizonKey, CotAblation>;
}

export interface EiaBlock {
  status: "ok" | "unavailable";
  kind: "crude" | "gas";
  observed_at?: string;
  known_at?: string;
  value?: number;
  dev?: number | null;
  sentence?: string | null;
  history?: { date: string[]; dev: number[] };
  used_in_model?: Record<HorizonKey, boolean>;
  ablation?: Record<HorizonKey, CotAblation>;
}

export interface UsdaBlock {
  status: "ok" | "unavailable";
  commodity: string;
  fresh?: boolean;
  observed_at?: string;
  known_at?: string;
  ge?: number;
  sentence?: string | null;
  history?: { date: string[]; ge: number[] };
  used_in_model?: Record<HorizonKey, boolean>;
  ablation?: Record<HorizonKey, CotAblation>;
}

export interface Detail {
  id: string;
  name: string;
  group: string;
  unit: string;
  last_close: number;
  change_pct: number;
  last_date: string;
  story: { what: string; why: string; risks: string };
  horizons: Record<HorizonKey, HorizonData>;
  trend?: Record<TrendKey, Trend>; // ausente en exports anteriores
  context?: ContextItem[]; // clima y macro; ausente en exports anteriores, vacio en energia
  series: {
    date: string[];
    close: number[];
    sma50: (number | null)[];
    sma200: (number | null)[];
    rsi14: (number | null)[];
    macd_hist: (number | null)[];
  };
  seasonality: { week: number; mean: number; std: number; n: number }[];
  price_adjustment?: { rolls: number }; // solo datos reales de granos y gas natural
  fundamentals?: { cot: CotBlock; eia?: EiaBlock; usda?: UsdaBlock }; // ausente en exports anteriores a v1.1; eia solo en energia, usda solo en agricultura
}

export interface TrendRecord {
  recorded: number;
  since: string | null;
  rows: { horizon: TrendKey; recorded: number; resolved: number; independent: number; followed: number | null; usual: number | null }[];
  latest: { market: string; market_id: string; date: string; states: Partial<Record<TrendKey, TrendState>> }[];
  integrity: { ok: boolean; errors: string[]; lines: number; fingerprint: string };
}

export interface TrackRecord {
  trends?: TrendRecord; // ausente en exports anteriores
  issued: number;
  resolved: number;
  beating: number;
  pairs: number;
  integrity: { ok: boolean; errors: string[]; lines: number; fingerprint: string; checked_on: string };
  table: {
    market: string;
    market_id: string;
    horizon: HorizonKey;
    tested: number;
    hit_rate: number | null;
    hit_rate_base: number | null;
    brier_skill: number | null;
    status: string;
  }[];
  calibration: Record<HorizonKey, { bin: string; n: number; mean_pred: number; observed: number }[]>;
  recent: {
    issued: string;
    market: string;
    horizon: HorizonKey;
    outlook: Direction;
    p_up: number;
    result: string;
  }[];
}
