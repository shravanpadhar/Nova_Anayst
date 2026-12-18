import type { ChartSpec } from "@/lib/api-types";

export const PALETTE = ["#7C5CFF", "#22D3EE", "#F59E0B", "#F43F5E", "#22C55E", "#A78BFA", "#FB923C", "#94A3B8"];

function num(v: unknown): number | null {
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

/** Validated ChartSpec → ECharts option. */
export function toOption(spec: ChartSpec, dark: boolean) {
  const text = dark ? "#A3ACCF" : "#4E5777";
  const grid = dark ? "#2A3561" : "#D9DEEA";
  const base = {
    color: PALETTE,
    backgroundColor: "transparent",
    textStyle: { fontFamily: "var(--font-inter), system-ui, sans-serif", color: text },
    tooltip: { trigger: spec.type === "pie" || spec.type === "donut" ? "item" : "axis", confine: true },
    animationDuration: 300,
  };
  const x = spec.x ?? "";
  if (spec.type === "pie" || spec.type === "donut") {
    return {
      ...base,
      legend: { bottom: 0, textStyle: { color: text }, type: "scroll" },
      series: [
        {
          type: "pie",
          radius: spec.type === "donut" ? ["45%", "70%"] : ["0%", "70%"],
          center: ["50%", "45%"],
          itemStyle: { borderColor: dark ? "#121933" : "#fff", borderWidth: 2 },
          label: { color: text, formatter: "{b}: {d}%" },
          data: spec.data.map((d) => ({ name: String(d[x]), value: num(d[spec.y[0]]) })),
        },
      ],
    };
  }
  if (spec.type === "scatter") {
    return {
      ...base,
      tooltip: { trigger: "item" },
      grid: { left: 56, right: 16, top: 24, bottom: 40 },
      xAxis: { type: "value", name: x, axisLine: { lineStyle: { color: grid } }, splitLine: { lineStyle: { color: grid } } },
      yAxis: { type: "value", name: spec.y[0], axisLine: { lineStyle: { color: grid } }, splitLine: { lineStyle: { color: grid } } },
      series: [{ type: "scatter", symbolSize: 7, data: spec.data.map((d) => [num(d[x]), num(d[spec.y[0]])]) }],
    };
  }
  const categories = spec.data.map((d) => String(d[x]));
  const horizontal = spec.type === "bar" && categories.length > 6 && categories.some((c) => c.length > 10);
  const catAxis = {
    type: "category",
    data: categories,
    axisLabel: { color: text, hideOverlap: true, ...(horizontal ? {} : { rotate: categories.length > 8 ? 35 : 0 }) },
    axisLine: { lineStyle: { color: grid } },
    inverse: horizontal,
  };
  const valAxis = { type: "value", axisLabel: { color: text }, splitLine: { lineStyle: { color: grid } } };
  return {
    ...base,
    legend: spec.y.length > 1 ? { top: 0, textStyle: { color: text } } : undefined,
    grid: { left: horizontal ? 130 : 56, right: 16, top: spec.y.length > 1 ? 32 : 16, bottom: horizontal ? 24 : 56, containLabel: false },
    xAxis: horizontal ? valAxis : catAxis,
    yAxis: horizontal ? catAxis : valAxis,
    series: spec.y.map((col) => ({
      name: col,
      type: spec.type === "area" ? "line" : spec.type === "line" ? "line" : "bar",
      smooth: spec.type !== "bar",
      areaStyle: spec.type === "area" ? { opacity: 0.25 } : undefined,
      showSymbol: spec.data.length < 40,
      barMaxWidth: 36,
      itemStyle: { borderRadius: horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0] },
      data: spec.data.map((d) => num(d[col])),
    })),
  };
}
