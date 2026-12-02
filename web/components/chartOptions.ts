// Constructores de opciones de ECharts (funciones puras).
import type { ChartOption } from "./Chart";
import type { Detail, FanPoint } from "@/lib/types";
import { dateMonthYear, dateShort, price } from "@/lib/format";

const GREEN = "#1F6B4F";
const RED = "#B8503F";
const INK = "#17201C";
const AMBER = "#8A6D1F";
const GRID = { left: 56, right: 16, top: 28, bottom: 28 };

function nextBusinessDays(iso: string, k: number): string[] {
  const d = new Date(`${iso}T00:00:00Z`);
  const out: string[] = [];
  while (out.length < k) {
    d.setUTCDate(d.getUTCDate() + 1);
    const w = d.getUTCDay();
    if (w !== 0 && w !== 6) out.push(d.toISOString().slice(0, 10));
  }
  return out;
}

const nulls = (n: number) => Array<number | null>(n).fill(null);
const axisNum = (v: number) => v.toLocaleString("en-US", { maximumFractionDigits: 2 });

/** Precio + medias moviles (solo Profesional) + cono de pronostico (rango 50% y 80%). */
export function priceOption(d: Detail, fan: FanPoint[], pro: boolean, rows = 252): ChartOption {
  const s = d.series;
  const start = Math.max(0, s.date.length - rows);
  const dates = s.date.slice(start);
  const n = dates.length;
  const future = nextBusinessDays(dates[n - 1], fan.length - 1);
  const x = [...dates, ...future];
  const pad = (a: (number | null)[]) => [...a.slice(start), ...nulls(future.length)];
  const fut = (f: (p: FanPoint) => number) => [...nulls(n - 1), ...fan.map(f)];
  const area = (name: string, stack: string, color: string, data: (number | null)[], quiet = false) => ({
    name, type: "line", stack, data, symbol: "none", silent: true,
    lineStyle: { opacity: 0 },
    areaStyle: { color: quiet ? "rgba(0,0,0,0)" : color },
    tooltip: { show: false },
  });
  const series: object[] = [
    area("_lo80", "r80", "", fut((p) => p.lo80), true),
    area("80% range", "r80", "rgba(31,107,79,0.12)", fut((p) => p.hi80 - p.lo80)),
  ];
  if (pro) {
    series.push(
      area("_lo50", "r50", "", fut((p) => p.lo50), true),
      area("50% range", "r50", "rgba(31,107,79,0.22)", fut((p) => p.hi50 - p.lo50)),
    );
  }
  series.push(
    {
      name: "Close", type: "line", data: pad(s.close), symbol: "none", z: 5,
      lineStyle: { color: INK, width: 2 }, itemStyle: { color: INK },
      markLine: {
        symbol: "none", silent: true, lineStyle: { type: "dashed", color: "#8c968f" },
        label: { formatter: "Today" }, data: [{ xAxis: n - 1 }],
      },
    },
    {
      name: "Median forecast", type: "line", data: fut((p) => p.median), symbol: "none", z: 4,
      lineStyle: { color: GREEN, width: 2, type: "dashed" }, itemStyle: { color: GREEN },
    },
  );
  if (pro) {
    series.push(
      { name: "SMA 50", type: "line", data: pad(s.sma50), symbol: "none", lineStyle: { color: GREEN, width: 1.2 }, itemStyle: { color: GREEN } },
      { name: "SMA 200", type: "line", data: pad(s.sma200), symbol: "none", lineStyle: { color: AMBER, width: 1.2 }, itemStyle: { color: AMBER } },
    );
  }
  return {
    animation: false,
    grid: GRID,
    tooltip: {
      trigger: "axis",
      formatter: (params: { dataIndex: number }[]) => {
        const i = params[0].dataIndex;
        let t = `${dateShort(x[i])}`;
        if (i < n) t += `<br/>Close ${price(s.close[start + i])}`;
        else {
          const p = fan[i - n + 1];
          t += `<br/>Median ${price(p.median)}<br/>80% range ${price(p.lo80)} – ${price(p.hi80)}`;
        }
        return t;
      },
    },
    xAxis: { type: "category", data: x, boundaryGap: false, axisLabel: { hideOverlap: true, formatter: (v: string) => dateShort(v) } },
    yAxis: { type: "value", scale: true, axisLabel: { formatter: axisNum }, splitLine: { lineStyle: { color: "#edf0ee" } } },
    series,
  };
}

export function rsiOption(d: Detail, rows = 252): ChartOption {
  const s = d.series;
  const start = Math.max(0, s.date.length - rows);
  return {
    animation: false,
    grid: { ...GRID, top: 8 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: s.date.slice(start), boundaryGap: false, axisLabel: { hideOverlap: true, formatter: (v: string) => dateShort(v) } },
    yAxis: { type: "value", min: 0, max: 100, interval: 35, splitLine: { show: false } },
    series: [{
      name: "RSI (14)", type: "line", data: s.rsi14.slice(start), symbol: "none",
      lineStyle: { color: GREEN, width: 1.5 }, itemStyle: { color: GREEN },
      markLine: { symbol: "none", silent: true, lineStyle: { type: "dashed", color: "#8c968f" }, label: { position: "insideEndTop" }, data: [{ yAxis: 70 }, { yAxis: 30 }] },
    }],
  };
}

export function macdOption(d: Detail, rows = 252): ChartOption {
  const s = d.series;
  const start = Math.max(0, s.date.length - rows);
  return {
    animation: false,
    grid: { ...GRID, top: 8 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: s.date.slice(start), axisLabel: { hideOverlap: true, formatter: (v: string) => dateShort(v) } },
    yAxis: { type: "value", scale: true, splitLine: { lineStyle: { color: "#edf0ee" } }, axisLabel: { formatter: (v: number) => v.toFixed(3) } },
    series: [{
      name: "MACD histogram", type: "bar", data: s.macd_hist.slice(start),
      itemStyle: { color: (p: { value: number | null }) => ((p.value ?? 0) >= 0 ? GREEN : RED) },
    }],
  };
}

export function seasonOption(d: Detail): ChartOption {
  return {
    animation: false,
    grid: { ...GRID, left: 48 },
    tooltip: { trigger: "axis", valueFormatter: (v: number) => `${v.toFixed(2)}%` },
    xAxis: { type: "category", data: d.seasonality.map((w) => `Week ${w.week}`), axisLabel: { interval: 12 } },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: "#edf0ee" } } },
    series: [{
      name: "Average weekly return", type: "bar", data: d.seasonality.map((w) => +(w.mean * 100).toFixed(3)),
      itemStyle: { color: (p: { value: number }) => (p.value >= 0 ? GREEN : RED) },
    }],
  };
}

export function calibrationOption(points: { bin: string; n: number; mean_pred: number; observed: number }[]): ChartOption {
  return {
    animation: false,
    grid: { left: 52, right: 16, top: 12, bottom: 40 },
    tooltip: {
      formatter: (p: { data: number[] }) => `Said ${Math.round(p.data[0] * 100)}% → happened ${Math.round(p.data[1] * 100)}% (n=${p.data[2]})`,
    },
    xAxis: { type: "value", min: 0, max: 1, name: "What we said", nameLocation: "middle", nameGap: 26, axisLabel: { formatter: (v: number) => `${v * 100}%` } },
    yAxis: { type: "value", min: 0, max: 1, name: "What happened", axisLabel: { formatter: (v: number) => `${v * 100}%` }, splitLine: { lineStyle: { color: "#edf0ee" } } },
    series: [
      { type: "line", data: [[0, 0], [1, 1]], symbol: "none", silent: true, lineStyle: { color: "#8c968f", type: "dashed" } },
      {
        type: "scatter", data: points.map((p) => [p.mean_pred, p.observed, p.n]),
        symbolSize: (v: number[]) => Math.min(30, 8 + Math.sqrt(v[2])), itemStyle: { color: GREEN },
      },
    ],
  };
}

/** Posicionamiento neto de fondos (% del interes abierto), ultimas 156 semanas. */
export function cropOption(h: { date: string[]; ge: number[] }): ChartOption {
  return {
    animation: false,
    grid: { ...GRID, left: 48 },
    tooltip: { trigger: "axis", valueFormatter: (v: number) => `${v.toFixed(0)}%` },
    xAxis: { type: "category", data: h.date, boundaryGap: false, axisLabel: { hideOverlap: true, formatter: (v: string) => dateMonthYear(v) } },
    yAxis: { type: "value", min: 0, max: 100, axisLabel: { formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: "#edf0ee" } } },
    series: [{
      name: "Good or excellent", type: "line", data: h.ge.map((v) => +(v * 100).toFixed(1)), symbol: "none",
      lineStyle: { color: GREEN, width: 1.8 }, itemStyle: { color: GREEN },
    }],
  };
}

export function inventoryOption(h: { date: string[]; dev: number[] }): ChartOption {
  return {
    animation: false,
    grid: { ...GRID, left: 48 },
    tooltip: { trigger: "axis", valueFormatter: (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(1)}%` },
    xAxis: { type: "category", data: h.date, boundaryGap: false, axisLabel: { hideOverlap: true, formatter: (v: string) => dateMonthYear(v) } },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: "#edf0ee" } } },
    series: [{
      name: "Versus 5-year average", type: "line", data: h.dev.map((v) => +(v * 100).toFixed(2)), symbol: "none",
      lineStyle: { color: GREEN, width: 1.8 }, itemStyle: { color: GREEN },
      markLine: { symbol: "none", silent: true, lineStyle: { type: "dashed", color: "#8c968f" }, label: { show: false }, data: [{ yAxis: 0 }] },
    }],
  };
}

export function positioningOption(h: { date: string[]; mm_net_oi: number[] }): ChartOption {
  return {
    animation: false,
    grid: { ...GRID, left: 48 },
    tooltip: { trigger: "axis", valueFormatter: (v: number) => `${v.toFixed(1)}%` },
    xAxis: { type: "category", data: h.date, boundaryGap: false, axisLabel: { hideOverlap: true, formatter: (v: string) => dateMonthYear(v) } },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => `${v}%` }, splitLine: { lineStyle: { color: "#edf0ee" } } },
    series: [{
      name: "Funds net position", type: "line", data: h.mm_net_oi.map((v) => +(v * 100).toFixed(2)), symbol: "none",
      lineStyle: { color: GREEN, width: 1.8 }, itemStyle: { color: GREEN },
      markLine: { symbol: "none", silent: true, lineStyle: { type: "dashed", color: "#8c968f" }, label: { show: false }, data: [{ yAxis: 0 }] },
    }],
  };
}
