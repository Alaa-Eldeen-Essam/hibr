import { useEffect, useState } from "react";
import { api, ApiError, type UsageRow, type UsageSummary } from "../api";
import type { Ctx } from "../App";

const usd = (n: number) => (n > 0 && n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(2)}`);
const count = (n: number) => n.toLocaleString();
const monthName = (m: string) => new Date(`${m}-02T00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });

/** What was read this month, with which engine, and what the cloud reads cost. Counted on this computer only. */
export function Usage({ ctx }: { ctx: Ctx }) {
  const [u, setU] = useState<UsageSummary | null>(null);
  const [month, setMonth] = useState<string | undefined>();
  const [limit, setLimit] = useState("");
  const [error, setError] = useState<string | null>(null);
  const load = async (m = month) => {
    try { const s = await api.usage(m); setU(s); setLimit(s.limit == null ? "" : String(s.limit)); setError(null); }
    catch (e) { setError((e as ApiError).message); }
  };
  useEffect(() => { if (ctx.server === "ok") load(); }, [ctx.server, month]); // eslint-disable-line react-hooks/exhaustive-deps

  async function saveLimit(value: number | null) {
    try { await api.setCloudLimit(value); ctx.toast(value == null ? "No cloud limit" : `Cloud reads stop at $${value} a month`); load(); }
    catch (e) { setError((e as ApiError).message); }
  }
  const typed = limit.trim() === "" ? null : Number(limit);
  const current = !!u && u.month === u.months[0];
  const share = u?.limit ? Math.min(100, (100 * u.spent) / u.limit) : 0;

  return (
    <>
      <div className="topbar">
        <h1>Usage</h1>
        {u && u.months.length > 1 && (
          <select className="select" value={u.month} aria-label="Month" onChange={(e) => setMonth(e.target.value)}>
            {u.months.map((m) => <option key={m} value={m}>{monthName(m)}</option>)}
          </select>
        )}
        <div className="spacer" />
        <button className="btn ghost" onClick={() => load()}>Refresh</button>
      </div>
      <div className="content">
        {error && <div className="banner err"><div className="grow">{error}</div></div>}
        {u && (
          <div className="usage">
            <div className="settings">
              <div className="panel">
                <h2>Cloud spending in {monthName(u.month)}</h2>
                <div><b>About {usd(u.spent)}</b>{u.limit != null && current && <> of your {usd(u.limit)} limit</>}</div>
                {u.limit != null && current && <div className="bar" role="img" aria-label={`${Math.round(share)}% of the limit`}><i style={{ width: `${share}%` }} /></div>}
                {u.unpriced > 0 && <div className="banner info"><div className="grow">{count(u.unpriced)} cloud request(s) are not in this sum, because Hibr doesn't know
                  their price. Add it in the table below; it counts from then on.</div></div>}
                <form className="usage-limit" onSubmit={(e) => { e.preventDefault(); if (typed == null || typed >= 0) saveLimit(typed); }}>
                  <label htmlFor="cloud-limit">Monthly limit in USD</label>
                  <input id="cloud-limit" className="input" inputMode="decimal" value={limit} placeholder="no limit" onChange={(e) => setLimit(e.target.value)} />
                  <button className="btn" disabled={(typed != null && !(typed >= 0)) || typed === u.limit}>Save</button>
                  {u.limit != null && <button type="button" className="btn ghost" onClick={() => saveLimit(null)}>Remove limit</button>}
                </form>
                <span className="hint">Cloud reads stop once this estimate reaches the limit; local engines keep working. It uses the providers'
                  published prices, so free tiers and discounts can make your real bill lower. Only reads made with Hibr on this computer count.</span>
              </div>
            </div>
            {u.engines.length === 0 ? <p className="hint">Nothing read in {monthName(u.month)} yet.</p> : (
              <>
                <h2>{count(u.pages)} page{u.pages === 1 ? "" : "s"} read{u.cached > 0 && <>, {count(u.cached)} more from the cache</>}</h2>
                <div style={{ overflowX: "auto" }}>
                  <table className="table">
                    <thead><tr><th>Engine</th><th>Pages</th><th>From cache</th><th>Fields</th><th>Seconds a page</th><th>Tokens in / out</th><th>Cost</th></tr></thead>
                    <tbody>
                      {u.engines.map((r) => (
                        <tr key={r.engine + r.model}>
                          <td><b>{r.engine}</b>{r.model && <div className="hint">{r.model}</div>}{r.failed > 0 && <div className="hint">{r.failed} failed</div>}</td>
                          <td className="num">{count(r.pages)}</td><td className="num">{count(r.cached)}</td><td className="num">{count(r.fields)}</td>
                          <td className="num">{r.seconds == null ? "" : r.seconds.toFixed(1)}</td>
                          <td className="num">{r.cloud ? `${count(r.input_tokens)} / ${count(r.output_tokens)}` : ""}</td>
                          <td className="num">{!r.cloud ? (r.pages || r.fields ? "free" : "") : r.unpriced ? <PriceForm row={r} onSaved={() => { ctx.toast("Price saved"); load(); }} onError={setError} />
                            : usd(r.cost ?? 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            <span className="hint">These counts stay on this computer and hold no file names or text.{" "}
              {u.engines.length > 0 && <button className="link" onClick={async () => { if (confirm("Delete the counts of every month? The spending limit starts again from zero.")) { await api.clearUsage(); setMonth(undefined); load(undefined); } }}>Delete all counts</button>}</span>
          </div>
        )}
      </div>
    </>
  );
}

function PriceForm({ row, onSaved, onError }: { row: UsageRow; onSaved: () => void; onError: (m: string) => void }) {
  const [open, setOpen] = useState(false);
  const [per, setPer] = useState<"tokens" | "page">(row.input_tokens ? "tokens" : "page");
  const [a, setA] = useState(""); const [b, setB] = useState("");
  const ok = a !== "" && Number(a) >= 0 && (per === "page" || (b !== "" && Number(b) >= 0));
  if (!open) return <button className="link" onClick={() => setOpen(true)}>unknown: add price</button>;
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
