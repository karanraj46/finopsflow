import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts/core";
import { BarChart, LineChart, SankeyChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
echarts.use([BarChart, LineChart, SankeyChart, GridComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

const LIGHT = { surface: "#ffffff", ink: "#191919", ink2: "#666666", grid: "#e7e7e7", axis: "#c2c2c2",
  blue: "#257de0", up: "#dc3c3d", down: "#257de0", total: "#8a8a8a", link: "#b6b6b6" };
const DARK = { surface: "#191919", ink: "#efefef", ink2: "#9c9c9c", grid: "#303030", axis: "#474747",
  blue: "#338ced", up: "#eb6263", down: "#338ced", total: "#8a8a8a", link: "#5c5c5c" };

// `option` is a function of the theme colours and the chart width, so charts work in dark mode and on phones
export default function Chart({ option, height, label }) {
  const el = useRef(null);
  const [dark, setDark] = useState(() => matchMedia("(prefers-color-scheme: dark)").matches);
  const [width, setWidth] = useState(800);
  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const on = (e) => setDark(e.matches);
    mq.addEventListener("change", on);
    const ro = new ResizeObserver(([e]) => setWidth(Math.round(e.contentRect.width)));
    ro.observe(el.current);
    return () => { mq.removeEventListener("change", on); ro.disconnect(); };
  }, []);
  useEffect(() => {
    const c = dark ? DARK : LIGHT;
    const chart = echarts.getInstanceByDom(el.current) || echarts.init(el.current, null, { renderer: "svg" });
    chart.resize();
    chart.setOption({
      animation: false, textStyle: { fontFamily: "system-ui, sans-serif" }, ...option(c, width),
      tooltip: { confine: true, backgroundColor: c.surface, borderColor: c.axis, textStyle: { color: c.ink, fontSize: 13 }, ...option(c, width).tooltip },
    }, true);
  }, [option, dark, width]);
  useEffect(() => () => echarts.getInstanceByDom(el.current)?.dispose(), []);
  return <div ref={el} role="img" aria-label={label} style={{ height, width: "100%" }} />;
}
