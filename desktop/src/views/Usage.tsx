import { useEffect, useRef, useState } from "react";
import { api, ApiError, type UsageRow, type UsageSummary } from "../api";
import type { Ctx } from "../App";
import { UsageChart } from "../components/UsageChart";

const usd = (n: number) => (n > 0 && n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(2)}`);
const count = (n: number) => n.toLocaleString();
const pages = (n: number) => `${count(n)} page${n === 1 ? "" : "s"}`;
const span = (s: number) => (s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`);

const PERIODS = { today: "Today", week: "Last 7 days", month30: "Last 30 days", month: "This month", last: "Last month", all: "All time", custom: "Custom range" };
type Period = keyof typeof PERIODS;
/** Local time as the date-and-time field writes it: 2026-12-22T14:30 */
const local = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
/** The first and last minute of a ready-made period. */
function range(p: Period, oldest?: string): [string, string] {
  const n = new Date(), day = (offset: number) => new Date(n.getFullYear(), n.getMonth(), n.getDate() + offset);
  const from = p === "today" ? day(0) : p === "week" ? day(-6) : p === "month30" ? day(-29)
    : p === "all" && oldest ? new Date(`${oldest}-01T00:00`) : new Date(n.getFullYear(), n.getMonth() - (p === "last" ? 1 : 0), 1);
  const next = p === "last" ? new Date(n.getFullYear(), n.getMonth(), 1) : p === "month" ? new Date(n.getFullYear(), n.getMonth() + 1, 1) : day(1);
  return [local(from), local(new Date(next.getTime() - 60000))];
}
/** "Dec 16 – 22, 2026", with the times when they are not whole days. */
const dates = (a: string, b: string) => {
  const whole = a.slice(11, 16) === "00:00" && b.slice(11, 16) === "23:59";
  return new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric", ...(whole ? {} : { hour: "numeric", minute: "2-digit" }) }).formatRange(new Date(a), new Date(b));
};

/** What was read in a period: how much, when, with which engine, and what the cloud reads cost. */
export function Usage({ ctx }: { ctx: Ctx }) {
  const [u, setU] = useState<UsageSummary | null>(null);
  const [period, setPeriod] = useState<Period>("month");
  const [custom, setCustom] = useState<[string, string]>(() => range("today"));
  const asked = useRef(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [from, to] = period === "custom" ? custom : range(period, u?.months[u.months.length - 1]);
  const wrong = !from || !to || from < "2000" ? "Pick a start and an end." : from > to ? "The start is after the end." : null;
  const load = async () => {
    if (wrong) return;
    const mine = ++asked.current; // a slow answer must not replace a newer one
    setLoading(true);
    try { const got = await api.usage(from, `${to}:59`); if (mine === asked.current) { setU(got); setError(null); } }
    catch (e) { if (mine === asked.current) setError((e as ApiError).message); }
    finally { if (mine === asked.current) setLoading(false); }
  };
  const pick = (p: Period) => { if (p === "custom") setCustom([from, to]); setPeriod(p); }; // start from what is on screen
  useEffect(() => { if (ctx.server === "ok") load(); }, [ctx.server, period, custom]); // eslint-disable-line react-hooks/exhaustive-deps

  const all = u ? u.pages + u.cached : 0;
  const fields = u?.engines.reduce((n, r) => n + r.fields, 0) ?? 0;

  return (
    <>
      <div className="topbar">
        <h1>Usage</h1>
        <select className="select" value={period} aria-label="Period" onChange={(e) => pick(e.target.value as Period)}>
          {Object.entries(PERIODS).map(([k, name]) => <option key={k} value={k}>{name}</option>)}
        </select>
        {period === "custom" ? (
          <div className="range">
            <label>From <input type="datetime-local" className="input" value={from} max={to || undefined} onChange={(e) => setCustom([e.target.value, to])} /></label>
            <label>to <input type="datetime-local" className="input" value={to} min={from || undefined} onChange={(e) => setCustom([from, e.target.value])} /></label>
            {wrong && <span className="hint bad" role="alert">{wrong}</span>}
          </div>
        ) : <span className="hint">{dates(from, to)}</span>}
        <div className="spacer" />
        <button className="btn ghost" onClick={() => load()}>Refresh</button>
      </div>
      <div className="content">
        {error && <div className="banner err"><div className="grow">{error}</div></div>}
        {u && !u.enabled && <div className="banner info"><div className="grow">Counting is off, because HIBR_NO_USAGE is set.</div></div>}
        {u && (
          <div className={`usage ${loading ? "loading" : ""}`}>
            {u.engines.length === 0 ? (
              <div className="panel usage-empty w8">
                <h2>Nothing read in this period</h2>
                <p>Read a document and this page shows how many pages you read and when, how fast each engine is on your computer, and what cloud engines cost.</p>
                <button className="btn primary" onClick={() => ctx.go("read")}>Read a document</button>
              </div>
            ) : (
              <>
                <Tile label="Pages" value={count(all)} sub={fields > 0 ? `and fields from ${pages(fields)}` : "read in this period"} />
                <Tile label="Answered from the cache" value={`${Math.round((100 * u.cached) / Math.max(1, all))}%`}
                      sub={u.cached ? `${pages(u.cached)}, about ${span(u.saved_seconds)} saved` : "pages you read again come from here"} />
                <Tile label="Engines used" value={count(u.engines.length)} sub={top(u)} />
                <Tile label="Cloud cost" value={usd(u.spent)} sub={u.unpriced ? `${count(u.unpriced)} without a known price` : u.engines.some((r) => r.cloud) ? "an estimate" : "everything ran on this computer"} />

                <div className="panel w8">
                  <div className="panel-head"><h2>Pages each {u.by}</h2>
                    <div className="legend"><span><i style={{ background: "var(--chart-1)" }} />Read by an engine</span><span><i style={{ background: "var(--chart-2)" }} />From the cache</span></div></div>
                  <UsageChart bars={u.bars} by={u.by} />
                </div>
                <div className="panel w4">
                  <h2>What stands out</h2>
                  {u.insights.length > 0 ? <ul className="insights">{u.insights.map((i) => <li key={i.kind}>{i.text}</li>)}</ul>
                    : <p className="note" style={{ margin: 0 }}>Not enough pages yet. Once two engines have read a few pages each, Hibr compares their speed here and shows what the cache saved you.</p>}
                </div>
                <div className="panel w8"><h2>Engines</h2><Engines rows={u.engines} onSaved={() => { ctx.toast("Price saved. It counts from now on"); load(); }} onError={setError} /></div>
              </>
            )}
            <Spending key={String(u.limit)} u={u} onError={setError} onSaved={(v) => { ctx.toast(v == null ? "No cloud limit" : `Cloud reads stop at ${usd(v)} a month`); load(); }} />
            <span className="hint w12">These counts stay on this computer and hold no file names or text.{" "}
              {u.engines.length > 0 && <button className="link accent" onClick={async () => {
                if (confirm("Delete the counts of every month? The spending limit starts again from zero.")) { await api.clearUsage(); await load(); }
              }}>Delete all counts</button>}</span>
          </div>
        )}
      </div>
    </>
  );
}

const Tile = ({ label, value, sub }: { label: string; value: string; sub: string }) => (
  <div className="panel tile w3"><span className="label">{label}</span><span className="value">{value}</span><span className="sub">{sub}</span></div>
);
const top = (u: UsageSummary) => {
  const r = [...u.engines].sort((a, b) => b.pages + b.cached - a.pages - a.cached)[0];
  return `most used: ${r.engine}`;
};

/** Every engine in one table; the bars make the two numbers people compare easy to see. */
function Engines({ rows, onSaved, onError }: { rows: UsageRow[]; onSaved: () => void; onError: (m: string) => void }) {
  const cloud = rows.some((r) => r.cloud), fields = rows.some((r) => r.fields > 0);
  const most = Math.max(1, ...rows.map((r) => r.pages)), slowest = Math.max(0.01, ...rows.map((r) => r.seconds ?? 0));
  const sorted = [...rows].sort((a, b) => b.pages + b.cached - a.pages - a.cached);
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="table">
        <thead><tr><th>Engine</th><th>Pages read</th><th>Seconds for a page</th><th>From cache</th>{fields && <th>Fields</th>}{cloud && <th>Cost</th>}</tr></thead>
        <tbody>
          {sorted.map((r) => (
            <tr key={r.engine + r.model}>
              <td><b>{r.engine}</b>{r.model && <div className="hint">{r.model}</div>}{r.failed > 0 && <div className="hint">{r.failed} failed</div>}</td>
              <td><Bar share={r.pages / most} text={count(r.pages)} /></td>
              <td>{r.seconds == null ? <span className="hint">–</span> : <Bar share={r.seconds / slowest} text={r.seconds.toFixed(1)} />}</td>
              <td className="num">{count(r.cached)}</td>{fields && <td className="num">{count(r.fields)}</td>}
              {cloud && <td className="num">{!r.cloud ? "free" : r.unpriced ? <PriceForm row={r} onSaved={onSaved} onError={onError} /> : usd(r.cost ?? 0)}
                {r.input_tokens + r.output_tokens > 0 && <div className="hint">{count(r.input_tokens + r.output_tokens)} tokens</div>}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
const Bar = ({ share, text }: { share: number; text: string }) => <div className="hbar"><i style={{ width: `${100 * share}%`, visibility: share ? "visible" : "hidden" }} /><span>{text}</span></div>;

/** What the cloud reads cost this month (whatever period is on screen), and the limit that stops them. */
function Spending({ u, onSaved, onError }: { u: UsageSummary; onSaved: (v: number | null) => void; onError: (m: string) => void }) {
  const [limit, setLimit] = useState(u.limit == null ? "" : String(u.limit));
  const typed = limit.trim() === "" ? null : Number(limit);
  const share = u.limit ? (100 * u.spent_this_month) / u.limit : u.limit === 0 ? 100 : 0;
  async function save(v: number | null) {
    try { await api.setCloudLimit(v); onSaved(v); } catch (e) { onError((e as ApiError).message); }
  }
  return (
    <div className="panel w4">
      <h2>Cloud spending limit</h2>
      {u.limit != null && (
        <>
          <div>About <b>{usd(u.spent_this_month)}</b> of {usd(u.limit)} this month{share >= 100 ? ": cloud reads are paused" : ""}</div>
          <div className={`bar ${share >= 100 ? "over" : share >= 80 ? "near" : ""}`} role="img" aria-label={`${Math.round(share)}% of the limit`}><i style={{ width: `${Math.min(100, share)}%` }} /></div>
        </>
      )}
      <form className="field" onSubmit={(e) => { e.preventDefault(); if (typed == null || typed >= 0) save(typed); }}>
        <label htmlFor="cloud-limit">Stop cloud reads at, in USD a month</label>
        <div className="row">
          <input id="cloud-limit" className="input" inputMode="decimal" value={limit} placeholder="no limit" style={{ minWidth: 90 }} onChange={(e) => setLimit(e.target.value)} />
          <button className="btn" disabled={(typed != null && !(typed >= 0)) || typed === u.limit}>Save</button>
          {u.limit != null && <button type="button" className="btn ghost" onClick={() => save(null)}>Remove</button>}
        </div>
      </form>
      <span className="hint">Engines on this computer always keep working. Costs come from the providers' published prices, so free tiers and discounts can make your bill lower.
        Only reads made with Hibr here count.</span>
      {u.unpriced > 0 && <span className="hint">{count(u.unpriced)} cloud request{u.unpriced === 1 ? " is" : "s are"} not counted, because Hibr doesn't know the price. Add it in the Engines table.</span>}
    </div>
  );
}

function PriceForm({ row, onSaved, onError }: { row: UsageRow; onSaved: () => void; onError: (m: string) => void }) {
  const [open, setOpen] = useState(false);
  const [per, setPer] = useState<"tokens" | "page">(row.input_tokens ? "tokens" : "page");
  const [a, setA] = useState(""); const [b, setB] = useState("");
  const ok = a !== "" && Number(a) >= 0 && (per === "page" || (b !== "" && Number(b) >= 0));
  if (!open) return <button className="link accent" onClick={() => setOpen(true)}>add price</button>;
  return (
    <form className="price-form" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api.setPrice(`${row.engine}:${row.model}`, per === "page" ? { page: Number(a) } : { input: Number(a), output: Number(b) });
        setOpen(false); onSaved();
      } catch (err) { onError((err as ApiError).message); }
    }}>
      <select className="select" value={per} onChange={(e) => setPer(e.target.value as "tokens" | "page")} aria-label="Price per">
        <option value="tokens">USD per million tokens</option><option value="page">USD per page</option></select>
      <input className="input" inputMode="decimal" autoFocus placeholder={per === "page" ? "per page" : "input"} value={a} onChange={(e) => setA(e.target.value)} />
      {per === "tokens" && <input className="input" inputMode="decimal" placeholder="output" value={b} onChange={(e) => setB(e.target.value)} />}
      <button className="btn" disabled={!ok}>Save</button>
    </form>
  );
}
