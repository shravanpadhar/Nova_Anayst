"use client";
import { forwardRef, useImperativeHandle, useRef } from "react";
import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { BarChart, LineChart, PieChart, ScatterChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useTheme } from "next-themes";
import type { ChartSpec } from "@/lib/api-types";
import { toOption } from "./chartTheme";

echarts.use([BarChart, LineChart, PieChart, ScatterChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

export interface EChartHandle {
  toDataURL: () => string | null;
}

const EChart = forwardRef<EChartHandle, { spec: ChartSpec; height?: number }>(function EChart({ spec, height = 280 }, ref) {
  const { resolvedTheme } = useTheme();
  const inner = useRef<ReactEChartsCore>(null);
  useImperativeHandle(ref, () => ({
    toDataURL: () =>
      inner.current?.getEchartsInstance().getDataURL({ type: "png", pixelRatio: 2, backgroundColor: resolvedTheme === "dark" ? "#121933" : "#fff" }) ?? null,
  }));
  return (
    <div role="img" aria-label={spec.aria_label || spec.title}>
      <ReactEChartsCore
        ref={inner}
        echarts={echarts}
        option={toOption(spec, resolvedTheme !== "light")}
        style={{ height, width: "100%" }}
        notMerge
        lazyUpdate
        opts={{ renderer: "canvas" }}
      />
    </div>
  );
});

export default EChart;
