import { useEffect, useRef, useState } from "react";
import type { UsageBar, UsageSummary } from "../api";

const MIN_H = 210, TOP = 14, BOTTOM = 26, LEFT = 40;

/** Clean, whole-number ticks from 0 to just above the highest day. */
function ticks(max: number): number[] {
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 50000, 100000].find((s) => max / s <= 4) ?? Math.ceil(max / 4);
  return Array.from({ length: Math.max(1, Math.ceil(max / step)) + 1 }, (_, i) => i * step);
}
/** A column with rounded top corners and a square foot. */
const column = (x: number, y: number, w: number, h: number, round: boolean) => {
  const r = round ? Math.min(4, w / 2, h) : 0;
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
};

const when = (t: string, by: UsageSummary["by"]) => new Date(t).toLocaleString(undefined, by === "month" ? { month: "long", year: "numeric" }
  : { weekday: "short", month: "short", day: "numeric", ...(by === "hour" ? { hour: "numeric", minute: "2-digit" } : {}) });

/** Pages for each hour, day or month of a period: read by an engine, and answered from the cache on top. */
export function UsageChart({ bars, by }: { bars: UsageBar[]; by: UsageSummary["by"] }) {
  const box = useRef<HTMLDivElement>(null);
  const [[width, H], setSize] = useState([600, MIN_H]);
  const [on, setOn] = useState<number | null>(null);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setSize([e.contentRect.width, Math.max(MIN_H, Math.min(340, Math.floor(e.contentRect.height)))]));
    if (box.current) o.observe(box.current);
    return () => o.disconnect();
  }, []);
  useEffect(() => setOn(null), [bars]);

  const scale = ticks(Math.max(1, ...bars.map((b) => b.pages + b.cached)));
  const top = scale[scale.length - 1];
  const band = (width - LEFT) / Math.max(1, bars.length), w = Math.min(24, Math.max(2, band * 0.62)), plot = H - TOP - BOTTOM;
  const y = (n: number) => TOP + plot - (n / top) * plot;
  const now = new Date();
  const oneMonth = new Set(bars.map((b) => b.t.slice(0, 7))).size < 2;
  const label = (t: string) => new Date(t).toLocaleString(undefined, by === "hour" ? { hour: "numeric" }
    : by === "month" ? { month: "short", year: "2-digit" } : oneMonth ? { day: "numeric" } : { month: "short", day: "numeric" });
  const room = by === "day" && oneMonth ? 30 : 58;
  const every = (by === "hour" ? [1, 2, 3, 6, 12, 24] : by === "day" ? [1, 2, 5, 7, 14, 28] : [1, 2, 3, 6, 12, 24]).find((n) => n * band >= room) ?? Math.ceil(room / band);
  const shown = on != null ? bars[on] : undefined;

  return (
    <div className="chart" ref={box} onMouseLeave={() => setOn(null)}>
      <svg height={H} role="group" aria-label={`Pages for each ${by}`}>
        {scale.map((t) => (
          <g key={t}>
            <line className={t ? "grid" : "base"} x1={LEFT} x2={width} y1={y(t)} y2={y(t)} />
            <text x={LEFT - 8} y={y(t) + 4} textAnchor="end">{t.toLocaleString()}</text>
          </g>
        ))}
        {bars.map(({ t, pages: read, cached }, i) => {
          const x = LEFT + i * band, cx = x + (band - w) / 2, gap = read && cached ? 2 : 0;
          return (
            <g key={t} className={`day ${on === i ? "on" : ""}`}>
              {new Date(t) <= now && <rect className="hit" x={x} y={TOP} width={band} height={plot} tabIndex={read + cached ? 0 : -1} role="img"
                                           aria-label={`${when(t, by)}: ${read} read by an engine, ${cached} from the cache`}
                                           onMouseEnter={() => setOn(i)} onFocus={() => setOn(i)} onBlur={() => setOn(null)} />}
              <g pointerEvents="none">
                {read > 0 && <path className="col" fill="var(--chart-1)" d={column(cx, y(read), w, y(0) - y(read), !cached)} />}
                {cached > 0 && <path className="col" fill="var(--chart-2)" d={column(cx, y(read + cached), w, Math.max(1, y(read) - y(read + cached) - gap), true)} />}
              </g>
              {i % every === 0 && <text x={x + band / 2} y={H - 6} textAnchor="middle">{label(t)}</text>}
            </g>
          );
        })}
      </svg>
      {shown && on != null && (
        <div className="tip" role="status" style={(on + 0.5) * band + LEFT > width / 2
          ? { right: width - (LEFT + on * band) + 6 } : { left: LEFT + (on + 1) * band + 6 }}>
          <div>{when(shown.t, by)}</div>
          <div><i style={{ background: "var(--chart-1)" }} /><b>{shown.pages.toLocaleString()}</b> read by an engine</div>
          <div><i style={{ background: "var(--chart-2)" }} /><b>{shown.cached.toLocaleString()}</b> from the cache</div>
        </div>
      )}
    </div>
  );
}
