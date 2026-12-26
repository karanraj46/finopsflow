import { useCallback, useMemo, useState } from "react";
import Chart from "./Chart.jsx";
import data from "./data.json";

const usd = (v, d = 0) => (v < 0 ? "−$" : "$") + Math.abs(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(0) + "%";
const day = (s, o = { day: "numeric", month: "short" }) => new Date(s + "T00:00:00Z").toLocaleDateString("en-GB", { ...o, timeZone: "UTC" });
const sum = (a, k) => a.reduce((t, r) => t + r[k], 0);
const cap = (s) => s[0].toUpperCase() + s.slice(1);

const dates = [...new Set(data.unit.map((r) => r.date))];
const FIRST = dates[0], LAST = dates.at(-1);
const lastTuesday = dates.filter((d) => new Date(d + "T00:00:00Z").getUTCDay() === 2).at(-1);

function Table({ head, rows }) {
  return <div className="scroll"><table><thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>;
}
const AsTable = (p) => <details><summary>Show as table</summary><Table {...p} /></details>;

export default function App() {
  const [tier, setTier] = useState("premium");
  const [version, setVersion] = useState(data.releases.at(-1).version);
  const [when, setWhen] = useState(lastTuesday);

  const unit = useMemo(() => data.unit.filter((r) => r.tier === tier), [tier]);
  const release = data.releases.find((r) => r.version === version);
  const impact = useMemo(() => {
    const rows = data.impact.filter((r) => r.version === version && r.tier === tier);
    const big = rows.filter((r) => Math.abs(r.change) >= 0.02 * sum(rows, "cost_per_user_before"));
    const small = rows.filter((r) => !big.includes(r));
    const steps = big.map((r) => ({ name: r.service.replace("Amazon Elastic Compute Cloud", "AWS EC2"), change: r.change }));
    if (small.length) steps.push({ name: big.length ? `${small.length} other services` : `All ${small.length} services`, change: sum(small, "change") });
    const before = sum(rows, "cost_per_user_before"), after = sum(rows, "cost_per_user_after");
    return { before, after, change: after / before - 1, steps, rows, top: rows.reduce((a, b) => (b.change > a.change ? b : a)) };
  }, [version, tier]);

  const usage = sum(data.flow, "cost");
  const untagged = sum(data.untagged, "cost");
  const last14 = unit.slice(-14);
  const users14 = sum(last14, "users");
  const cost14 = sum(last14, "cost") / users14, profit14 = (sum(last14, "revenue") - sum(last14, "cost")) / users14;
  const d = tier === "premium" ? 2 : 4;

  const answer = unit.find((r) => r.date === when);
  const answerParts = data.services.filter((r) => r.date === when && r.tier === tier).slice(0, 4);

  const trend = useCallback((c, w) => ({
    grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", formatter: ([p]) => { const r = unit[p.dataIndex];
      return `${day(r.date, { weekday: "short", day: "numeric", month: "short" })}<br/><b>${usd(r.cost_per_user, 4)}</b> per ${tier} user<br/>${r.users.toLocaleString("en-GB")} active users`; } },
    xAxis: { type: "category", data: unit.map((r) => r.date), boundaryGap: false, axisTick: { show: false }, axisLine: { lineStyle: { color: c.axis } },
      axisLabel: { color: c.ink2, formatter: (v) => day(v), interval: w < 500 ? 29 : 13 } },
    yAxis: { type: "value", min: 0, splitLine: { lineStyle: { color: c.grid } }, axisLabel: { color: c.ink2, formatter: (v) => usd(v, tier === "premium" ? 2 : 3) } },
    series: [{ type: "line", data: unit.map((r) => r.cost_per_user), showSymbol: false, symbolSize: 9, lineStyle: { width: 2, color: c.blue }, itemStyle: { color: c.blue, borderColor: c.surface, borderWidth: 2 },
      markLine: { symbol: "none", silent: true, lineStyle: { color: c.ink2, type: [6, 4], width: 1.5 },
        label: { color: c.ink2, formatter: (p) => p.name }, data: data.releases.map((r) => ({ name: r.version, xAxis: r.date })) } }],
  }), [unit, tier]);

  const waterfall = useCallback((c, w) => {
    let run = impact.before;
    const bars = [{ name: "Before", base: 0, size: impact.before, text: usd(impact.before, d), color: c.total, up: true }];
    for (const s of impact.steps) {
      const next = run + s.change;
      bars.push({ name: s.name, base: Math.min(run, next), size: Math.abs(s.change), text: Math.abs(s.change) < 0.5 * 10 ** -d ? "no change" : (s.change >= 0 ? "+" : "") + usd(s.change, d), color: s.change >= 0 ? c.up : c.down });
      run = next;
    }
    bars.push({ name: "After", base: 0, size: impact.after, text: usd(impact.after, d), color: c.total });
    return {
      grid: { left: 8, right: 8, top: 30, bottom: 8, containLabel: true },
      tooltip: { trigger: "item", formatter: (p) => `${bars[p.dataIndex].name}<br/><b>${bars[p.dataIndex].text}</b> per ${tier} user per day` },
      xAxis: { type: "category", data: bars.map((b) => b.name), axisTick: { show: false }, axisLine: { lineStyle: { color: c.axis } }, axisLabel: { color: c.ink2, interval: 0, width: w / bars.length - 12, overflow: "break" } },
      yAxis: { type: "value", splitLine: { lineStyle: { color: c.grid } }, axisLabel: { color: c.ink2, formatter: (v) => usd(v, tier === "premium" ? 2 : 3) } },
      series: [
        { type: "bar", stack: "a", silent: true, itemStyle: { color: "transparent" }, tooltip: { show: false }, data: bars.map((b) => b.base) },
        { type: "bar", stack: "a", barMaxWidth: 56, label: { show: true, position: "top", color: c.ink, fontWeight: 600, formatter: (p) => bars[p.dataIndex].text },
          data: bars.map((b) => ({ value: b.size, itemStyle: { color: b.color, borderRadius: [4, 4, 0, 0] } })) }],
    };
  }, [impact, tier, d]);

  const sankey = useCallback((c, w) => {
    const names = ["provider", "category", "team", "tier"], links = {}, totals = {};
    for (const r of data.flow) {
      const ids = names.map((n, i) => `${i}|${r[n]}`);
      ids.forEach((id) => (totals[id] = (totals[id] || 0) + r.cost));
      for (let i = 0; i < 3; i++) { const k = ids[i] + ">" + ids[i + 1]; links[k] = (links[k] || 0) + r.cost; }
    }
    const nice = (id) => { const n = id.slice(2); return id[0] === "3" ? `${cap(n)} users` : id[0] === "2" ? (n === "untagged" ? "⚠ Untagged" : n === "ai" ? "AI team" : `${cap(n)} team`) : n; };
    return {
      tooltip: { formatter: (p) => p.dataType === "edge" ? `${nice(p.data.source)} → ${nice(p.data.target)}<br/><b>${usd(p.data.value)}</b>` : `${nice(p.name)}<br/><b>${usd(totals[p.name])}</b> (${(totals[p.name] / usage * 100).toFixed(0)}% of usage cost)` },
      series: [{ type: "sankey", left: 4, right: w < 600 ? 84 : 150, top: 8, bottom: 8, nodeWidth: 12, nodeGap: 16, draggable: false,
        data: Object.keys(totals).map((name) => ({ name, itemStyle: { color: c.blue, borderWidth: 0 } })),
        links: Object.entries(links).map(([k, value]) => { const [source, target] = k.split(">"); return { source, target, value }; }),
        lineStyle: { color: c.link, opacity: 0.35, curveness: 0.5 }, emphasis: { focus: "adjacency", lineStyle: { opacity: 0.6 } },
        label: { color: c.ink, fontSize: w < 600 ? 10 : 12, textBorderWidth: 0, formatter: (p) => w < 600 ? nice(p.name) : `${nice(p.name)}  ${usd(totals[p.name])}` } }],
    };
  }, [usage]);

  return <main>
    <header>
      <div><h1>FinOpsFlow</h1><p>Cloud cost per customer, {day(FIRST)} to {day(LAST, { day: "numeric", month: "short", year: "numeric" })}</p></div>
      <span className="badge">Simulated data</span>
    </header>

    <div className="filters">
      <label>Customer type <select value={tier} onChange={(e) => setTier(e.target.value)}><option value="premium">Premium</option><option value="free">Free</option></select></label>
      <label>Release <select value={version} onChange={(e) => setVersion(e.target.value)}>{data.releases.map((r) => <option key={r.version} value={r.version}>{r.version}, {day(r.date)}</option>)}</select></label>
    </div>

    <section className="tiles">
      <div className="card"><h2>Cost per {tier} user per day</h2><b>{usd(cost14, d)}</b><p>Average of the last 14 days</p></div>
      <div className="card"><h2>Change after {version}</h2><b>{impact.change > 0.1 ? "▲ " : ""}{pct(impact.change)}</b><p>14 days after vs 14 days before</p></div>
      <div className="card"><h2>Profit per {tier} user per day</h2><b>{usd(profit14, d)}</b><p>Revenue minus cloud cost, last 14 days</p></div>
      <div className="card"><h2>Spend with no owner</h2><b>{(untagged / usage * 100).toFixed(0)}%</b><p>{usd(untagged)} of {usd(usage)} has no team tag</p></div>
    </section>

    <section className="card">
      <h2>Cost per {tier} user, by day</h2>
      <p>Dashed lines are software releases. Small weekend bumps are normal, because fewer users share the fixed costs.</p>
      <Chart option={trend} height={280} label={`Daily cost per ${tier} user`} />
      <AsTable head={["Date", "Users", "Cost", "Cost per user"]} rows={unit.map((r) => [day(r.date), r.users.toLocaleString("en-GB"), usd(r.cost, 2), usd(r.cost_per_user, 4)])} />
    </section>

    <div className="two">
      <section className="card">
        <h2>What changed after {version}</h2>
        <p>{release.description}. {impact.change > 0.1 ? `Most of the increase comes from ${impact.top.service}. Timing alone does not prove the release caused it.` : "No large increase after this release."}</p>
        <Chart option={waterfall} height={300} label="Waterfall of cost per user before and after the release" />
        <AsTable head={["Service", "Before", "After", "Change"]} rows={impact.rows.map((r) => [r.service, usd(r.cost_per_user_before, 4), usd(r.cost_per_user_after, 4), usd(r.change, 4)])} />
      </section>
      <section className="card">
        <h2>What did one {tier} user cost on a chosen day?</h2>
        <label className="date">Date <input type="date" min={FIRST} max={LAST} value={when} onChange={(e) => setWhen(e.target.value)} /></label>
        {answer ? <>
          <p className="big"><b>{usd(answer.cost_per_user, 4)}</b> on {day(when, { weekday: "long", day: "numeric", month: "long" })}</p>
          <p>{usd(answer.cost, 2)} of cloud cost ÷ {answer.users.toLocaleString("en-GB")} active users. Each user brought in {usd(answer.revenue / answer.users, 2)}.</p>
          <Table head={["Biggest costs that day", "Per user"]} rows={answerParts.map((r) => [r.service, usd(r.cost / answer.users, 4)])} />
        </> : <p>Pick a date between {day(FIRST)} and {day(LAST)}.</p>}
      </section>
    </div>

    <section className="card">
      <h2>Where the money goes</h2>
      <p>Cloud provider → service type → team → customer type. Usage cost only, without tax and credits.</p>
      <Chart option={sankey} height={380} label="Flow of cloud spend from provider to customer type" />
      <AsTable head={["Provider", "Service type", "Team", "Customer type", "Cost"]} rows={data.flow.map((r) => [r.provider, r.category, r.team, r.tier, usd(r.cost)])} />
    </section>

    <div className="two">
      <section className="card"><h2>Cost alerts</h2><p>Days more than 25% above the average of the previous four same weekdays. An alert ends when costs fall or when the higher level becomes the new normal.</p>
        <Table head={["What", "When", "Peak", "Normal", "Above normal"]} rows={data.alerts.map((a) => { const dp = a.metric.startsWith("Cost") ? 3 : 0;
          return [a.metric, a.days > 1 ? `${day(a.first_day)} – ${day(a.last_day)}` : day(a.first_day), usd(a.peak_value, dp), usd(a.normal_value, dp), pct(a.peak_pct_above_normal)]; })} /></section>
      <section className="card"><h2>Resources with no owner</h2><p>Find who owns these first. They may be waste, but cost data alone cannot prove it.</p>
        <Table head={["Resource", "Service", "3-month cost"]} rows={data.untagged.map((r) => [r.resource, r.service, usd(r.cost)])} />
        <h2 className="gap">Total bill</h2><Table head={["Charge type", "Amount"]} rows={[...data.bill.map((r) => [r.category, usd(r.cost, 2)]), ["Total", usd(sum(data.bill, "cost"), 2)]]} /></section>
    </div>
  </main>;
}
