import { useState } from "react";
import type { CI, VTGroupRow } from "../api";
import { Icon } from "./ui";

// Single-series charts in the app accent. Sequential cells run accent-soft -> accent-dark.
const ACCENT = "#2453D6";

export const pct = (v: number | null | undefined, d = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);
export const ms = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${Math.round(v)} ms`);
export const ciText = (ci: CI | undefined) => (ci ? `${pct(ci[0])} – ${pct(ci[1])}` : "");
export const signed = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.abs(v * 100).toFixed(1)} pts`);

/** Pass / Fail / no check: icon + word, never colour alone. */
export function CheckChip({ passed }: { passed: boolean | null | undefined }) {
  if (passed === null || passed === undefined) return <span className="chip bg-ground text-muted">No check</span>;
  return passed
    ? <span className="chip bg-ok-soft text-ok-dark"><Icon.check size={12} /> Pass</span>
    : <span className="chip bg-yt-bg text-yt-fg"><Icon.close size={12} /> Fail</span>;
}

/** Headline metric over runs. Hover or focus a point for its run. */
export function TrendLine({ points, lowerIsBetter, label }: {
  points: { value: number | null; label: string; sub?: string }[]; lowerIsBetter: boolean; label: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const pts = points.filter((p) => p.value !== null) as { value: number; label: string; sub?: string }[];
  if (pts.length < 2) return <p className="text-xs text-muted">The trend appears after two runs.</p>;
  const W = 320, H = 96, L = 34, R = 10, T = 10, B = 16;
  const max = lowerIsBetter ? Math.max(...pts.map((p) => p.value)) * 1.25 || 0.1 : 1;
  const min = lowerIsBetter ? 0 : Math.max(0, Math.min(...pts.map((p) => p.value)) - 0.1);
  const x = (i: number) => L + (i * (W - L - R)) / (pts.length - 1);
  const y = (v: number) => T + (1 - (v - min) / (max - min || 1)) * (H - T - B);
  const ticks = [min, (min + max) / 2, max];
  const h = hover !== null ? pts[hover] : null;
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label={`${label} over the last ${pts.length} runs`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="#E3E6EC" strokeWidth={1} />
            <text x={L - 4} y={y(t) + 3} textAnchor="end" fontSize={9} fill="#5B6270">{Math.round(t * 100)}%</text>
          </g>
        ))}
        <polyline fill="none" stroke={ACCENT} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
          points={pts.map((p, i) => `${x(i)},${y(p.value)}`).join(" ")} />
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#5B6270" strokeWidth={1} strokeDasharray="2 2" />}
        {pts.map((p, i) => (
          <g key={i} tabIndex={0} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(i)} onBlur={() => setHover(null)} className="outline-none">
            <circle cx={x(i)} cy={y(p.value)} r={12} fill="transparent" />
            <circle cx={x(i)} cy={y(p.value)} r={4} fill={ACCENT} stroke="#fff" strokeWidth={2} />
          </g>
        ))}
        <text x={x(pts.length - 1)} y={y(pts[pts.length - 1].value) - 8} textAnchor="end" fontSize={10} fontWeight={600} fill="#14171F">
          {pct(pts[pts.length - 1].value)}
        </text>
      </svg>
      {h && hover !== null && (
        <div className="absolute z-10 pointer-events-none bg-ink text-white text-xs rounded-lg px-2.5 py-1.5 shadow-lg whitespace-nowrap"
          style={{ left: `${(x(hover) / W) * 100}%`, top: 0, transform: `translateX(${hover > pts.length / 2 ? "-105%" : "5%"})` }}>
          <div className="font-semibold">{pct(h.value)}</div>
          <div>{h.label}</div>
          {h.sub && <div className="opacity-80">{h.sub}</div>}
        </div>
      )}
    </div>
  );
}

/** Group scores as a table with an inline bar, its 95% interval, and the overall score as a reference line. */
export function GroupBars({ rows, overall, lowerIsBetter, fieldLabel }: {
  rows: VTGroupRow[]; overall: number | null; lowerIsBetter: boolean; fieldLabel: string;
}) {
  const max = Math.max(lowerIsBetter ? 0.05 : 1, ...rows.map((r) => (r.ci ? r.ci[1] : r.score ?? 0)));
  const w = (v: number) => `${Math.min(100, (v / max) * 100)}%`;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-muted border-b border-line">
            <th className="py-2 pr-3 font-semibold">{fieldLabel}</th>
            <th className="py-2 pr-3 font-semibold text-right">Items</th>
            <th className="py-2 pr-3 font-semibold w-[40%] min-w-[160px]">Score · 95% interval</th>
            <th className="py-2 pr-3 font-semibold text-right">Score</th>
            <th className="py-2 font-semibold text-right">vs overall</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const worse = r.delta !== null && (lowerIsBetter ? r.delta > 0.005 : r.delta < -0.005);
            const better = r.delta !== null && (lowerIsBetter ? r.delta < -0.005 : r.delta > 0.005);
            return (
              <tr key={r.value} className={`border-b border-line last:border-0 ${r.low_data ? "text-muted" : ""}`}>
                <td className="py-2 pr-3">
                  <span className="font-medium">{r.value}</span>
                  {r.low_data && <span className="chip bg-ground text-muted ml-2">low data</span>}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">{r.n}{r.speakers ? <span className="text-xs text-muted"> · {r.speakers} spk</span> : null}</td>
                <td className="py-2 pr-3">
                  <div className="relative h-4" title={`${r.value}: ${pct(r.score)} (${ciText(r.ci) || "no interval"})`}>
                    {r.score !== null && (
                      <div className="absolute left-0 top-1 h-2 rounded-r-[4px]" style={{ width: w(r.score), background: r.low_data ? "#A9B6DA" : ACCENT }} />
                    )}
                    {r.ci && (
                      <div className="absolute top-[7px] h-[2px] bg-ink/60" style={{ left: w(r.ci[0]), width: `calc(${w(r.ci[1])} - ${w(r.ci[0])})` }} />
                    )}
                    {overall !== null && <div className="absolute top-0 h-4 w-[2px] bg-ink" style={{ left: w(overall) }} aria-hidden />}
                  </div>
                </td>
                <td className="py-2 pr-3 text-right tabular-nums font-semibold">{pct(r.score)}</td>
                <td className="py-2 text-right tabular-nums whitespace-nowrap">
                  {signed(r.delta)} {worse && !r.low_data ? <span className="text-yt-fg font-semibold">worse</span> : better && !r.low_data ? <span className="text-ok-dark">better</span> : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="text-xs text-muted mt-2">Black line: overall score. Thin line: 95% interval. Groups under 30 items are marked low data and not used for the worst-group check.</p>
    </div>
  );
}

function mix(t: number) {
  // accent-soft (#EAF0FF) -> accent-dark (#1A3FA8)
  const a = [0xea, 0xf0, 0xff], b = [0x1a, 0x3f, 0xa8];
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(",")})`;
}

/** A count grid (coverage, confusion). Darker = more. Empty cells are marked so gaps stand out. */
export function HeatGrid({ rowLabel, colLabel, rows, cols, cells, diagonal = false, lowAt }: {
  rowLabel: string; colLabel: string; rows: string[]; cols: string[]; cells: number[][]; diagonal?: boolean; lowAt?: number;
}) {
  const max = Math.max(1, ...cells.flat());
  return (
    <div className="overflow-x-auto">
      <table className="text-xs border-separate border-spacing-[2px]">
        <thead>
          <tr>
            <th className="text-left text-muted font-semibold pr-2 align-bottom">{rowLabel} ↓ · {colLabel} →</th>
            {cols.map((c) => <th key={c} className="px-1 pb-1 font-semibold text-body max-w-[90px] truncate" title={c}>{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r}>
              <th className="text-left font-semibold text-body pr-2 whitespace-nowrap">{r}</th>
              {cols.map((c, j) => {
                const n = cells[i]?.[j] ?? 0;
                const t = n / max;
                const isDiag = diagonal && r === c;
                return (
                  <td key={c} title={`${r} × ${c}: ${n}`}
                    className={`min-w-[44px] h-8 text-center tabular-nums rounded-[4px] ${n === 0 ? "text-muted border border-dashed border-line2" : ""} ${isDiag ? "outline outline-2 outline-ok -outline-offset-2" : ""}`}
                    style={n ? { background: mix(0.15 + 0.85 * t), color: t > 0.45 ? "#fff" : "#14171F" } : undefined}>
                    {n === 0 ? "0" : n}{lowAt && n > 0 && n < lowAt && !diagonal ? <span className="sr-only"> low</span> : null}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Word-level diff of reference vs output from the alignment ops, readable without colour. */
export function WordDiff({ ops }: { ops: [string, string | null, string | null][] }) {
  if (!ops?.length) return <span className="text-muted">(empty)</span>;
  return (
    <span className="leading-7">
      {ops.map(([op, r, h], i) => {
        if (op === "ok") return <span key={i}>{r} </span>;
        if (op === "sub") return (
          <span key={i} className="inline-flex items-center gap-0.5 mr-1 px-1 rounded bg-pp-bg" title={`substituted: ${r} → ${h}`}>
            <s className="text-yt-fg">{r}</s><span aria-hidden>→</span><span className="text-ok-dark font-semibold">{h}</span>
          </span>
        );
        if (op === "del") return <span key={i} className="mr-1 px-1 rounded bg-yt-bg text-yt-fg" title={`missing: ${r}`}>[−{r}]</span>;
        return <span key={i} className="mr-1 px-1 rounded bg-cs-bg text-cs-fg" title={`inserted: ${h}`}>[+{h}]</span>;
      })}
    </span>
  );
}
