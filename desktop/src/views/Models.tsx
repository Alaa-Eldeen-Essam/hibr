import { useState } from "react";
import { api, ApiError, formatBytes, type CatalogItem, type PullPlan } from "../api";
import { IconSave, IconTrash, IconX } from "../components/icons";
import type { Ctx } from "../App";

export function Models({ ctx }: { ctx: Ctx }) {
  const [catalog, setCatalog] = useState<CatalogItem[] | null>(null);
  const [langFor, setLangFor] = useState<Record<string, string>>({});
  if (catalog === null) api.catalog().then(setCatalog).catch(() => setCatalog([]));
  const total = ctx.models.reduce((a, m) => a + m.size, 0);

  async function remove(name: string) {
    if (!confirm(`Delete ${name}? You can pull it again later.`)) return;
    try {
      await api.remove(name);
      ctx.toast(`Removed ${name}`);
      ctx.refresh();
    } catch (e) { ctx.toast((e as ApiError).message); }
  }

  return (
    <>
      <div className="topbar">
        <h1>Models</h1>
        <span className="hint">{ctx.models.length} installed · {formatBytes(total)} · {ctx.home}</span>
      </div>
      <div className="content">
        <div className="section-title"><h2>Installed</h2></div>
        <table className="table">
          <thead><tr><th>Model</th><th>Engine</th><th>Size</th><th>Licence</th><th /></tr></thead>
          <tbody>
            {ctx.models.map((m) => (
              <tr key={m.name}>
                <td><code>{m.name}</code></td>
                <td>{m.engine}</td>
                <td className="num">{formatBytes(m.size)}</td>
                <td className="hint">{m.licence}</td>
                <td style={{ textAlign: "end" }}>
                  <button className="btn ghost danger" title={`Delete ${m.name}`} onClick={() => remove(m.name)}><IconTrash /></button>
                </td>
              </tr>
            ))}
            {!ctx.models.length && <tr><td colSpan={5} className="hint">No models yet. Pull one below.</td></tr>}
          </tbody>
        </table>

        <div className="section-title"><h2>Get more models</h2><span className="hint">Hibr shows every file and its size before anything downloads.</span></div>
        <div className="catalog">
          {(catalog ?? []).map((c) => {
            const template = c.name.includes("<");
            const base = c.name.split(":")[0];
            const name = template ? `${base}:${langFor[c.name] ?? ""}` : c.name;
            const installed = ctx.models.some((m) => m.name === c.name);
            return (
              <div key={c.name} className="model-card">
                <span className="name">{c.name}</span>
                <p>{c.description}</p>
                <div className="foot">
                  <span className="size">{c.size}</span>
                  {template && (
                    <input className="input" placeholder={base === "easyocr" ? "ar,en" : "ar"} value={langFor[c.name] ?? ""}
                           onChange={(e) => setLangFor({ ...langFor, [c.name]: e.target.value.trim() })} />
                  )}
                  <button className="btn" disabled={installed || (template && !langFor[c.name])} onClick={() => ctx.pull(name)}>
                    {installed ? "Installed" : <><IconSave /> Pull</>}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
}

/** Pull dialog: shows the plan (files, sizes, sources, licence), asks, then streams progress. */
export function PullDialog({ name, onClose, onDone }: { name: string; onClose: () => void; onDone: () => void }) {
  const [plan, setPlan] = useState<PullPlan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<Record<string, { done: number; total: number | null; status: string }>>({});
  const [state, setState] = useState<"plan" | "pulling" | "done">("plan");
  if (!plan && !error) api.plan(name).then(setPlan).catch((e) => setError((e as ApiError).message));

  async function start() {
    setState("pulling");
    try {
      await api.pull(name, (e) => {
        if (e.status === "error") setError(e.error ?? "failed");
        else if (e.file) setProgress((p) => ({ ...p, [e.file!]: { done: e.completed ?? 0, total: e.total ?? null, status: e.status } }));
        if (e.status === "success") { setState("done"); onDone(); }
      });
    } catch (e) { setError((e as ApiError).message); }
  }

  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && state !== "pulling" && onClose()}>
      <div className="modal">
        <div className="modal-head">
          <div style={{ display: "flex", alignItems: "center" }}>
            <h3 style={{ flex: 1 }}>Pull <code>{plan?.name ?? name}</code></h3>
            {state !== "pulling" && <button className="btn ghost" onClick={onClose}><IconX /></button>}
          </div>
          {plan && <div className="hint">{plan.description}{plan.licence && <> · Licence: {plan.licence}</>}</div>}
        </div>
        <div className="modal-body">
          {error && <div className="banner err">{error}</div>}
          {!plan && !error && <div className="skeleton" />}
          {plan?.files.map((f) => {
            const p = progress[f.file];
            const pct = p ? (p.total ? (100 * p.done) / p.total : 100) : f.installed ? 100 : 0;
            return (
              <div key={f.file} className="plan-row">
                <span>{f.file}</span>
                <span className="hint">{f.installed ? "installed" : p?.status && p.status !== "downloading" ? p.status : formatBytes(f.size)}</span>
                <span className="src">{f.source.startsWith("http") ? f.source : `local copy: ${f.source}`}</span>
                {(state !== "plan" || f.installed) && <div className="bar"><i style={{ width: `${pct}%` }} /></div>}
              </div>
            );
          })}
        </div>
        <div className="modal-foot">
          {plan && <span className="hint">{plan.download_bytes ? `Download ${formatBytes(plan.download_bytes)}` : "Nothing to download: files exist locally"}</span>}
          {state === "plan" && <button className="btn primary" disabled={!plan || plan.installed} onClick={start}>{plan?.installed ? "Installed" : "Pull"}</button>}
          {state === "pulling" && <button className="btn" disabled><span className="spin" /> Pulling …</button>}
          {state === "done" && <button className="btn primary" onClick={onClose}>Done</button>}
        </div>
      </div>
    </div>
  );
}
