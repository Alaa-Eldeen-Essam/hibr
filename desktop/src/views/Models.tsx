import { useEffect, useState } from "react";
import { api, ApiError, formatBytes, openLink, type CatalogItem, type PackPlan, type PackStatus, type PullPlan } from "../api";
import { IconSave, IconTrash, IconX } from "../components/icons";
import { LangPicker } from "../components/LangPicker";
import { langName } from "../languages";
import type { Ctx } from "../App";

export function Models({ ctx }: { ctx: Ctx }) {
  const [catalog, setCatalog] = useState<CatalogItem[] | null>(null);
  const [langFor, setLangFor] = useState<Record<string, string[]>>({});
  const [openList, setOpenList] = useState<string | null>(null);
  const [hf, setHf] = useState("");
  const hfRepo = hfName(hf);
  const [section, setSection] = useState("get");
  const [find, setFind] = useState("");
  const [packs, setPacks] = useState<{ bundled: boolean; packs: PackStatus[] } | null>(null);
  useEffect(() => {  // again after a pack install: the engine restarts and the engine list changes
    api.packs().then(setPacks).catch(() => setPacks({ bundled: false, packs: [] }));
    api.catalog().then(setCatalog).catch(() => {});  // not up yet: asked again when the engine list arrives
  }, [ctx.engines]);
  const words = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const shown = (catalog ?? []).filter((c) => {
    const text = [c.name, c.note, c.description, c.hardware, ...(Array.isArray(c.langs) ? c.langs.map(langName) : [c.langs])].join(" ").toLowerCase();
    return words.every((w) => text.includes(w));
  });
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
        <div className="settings">
        <nav className="side-nav" aria-label="Models sections">
          {([["get", "Get models", null], ["hf", "From Hugging Face", null], ["installed", "Installed", ctx.models.length], ...(packs?.packs.length ? [["packs", "Engine packs", `${packs.packs.filter((p) => p.installed).length} of ${packs.packs.length}`]] : [])] as [string, string, string | number | null][])
            .map(([k, label, n]) => <button key={k} className={section === k ? "on" : ""} aria-current={section === k ? "page" : undefined} onClick={() => setSection(k)}>{label}{n != null && <small>{n}</small>}</button>)}
        </nav>
        <div>
        {section === "installed" && <table className="table">
          <thead><tr><th>Model</th><th>Engine</th><th>Size</th><th>Licence</th><th /></tr></thead>
          <tbody>
            {ctx.models.map((m) => (
              <tr key={m.name}>
                <td><code>{m.name}</code></td>
                <td>{m.engine}{ctx.engines.some((e) => e.name === m.engine && !e.installed)
                  && <> <span className="hint"> · engine pack not installed</span>{" "}
                    <button className="link" title="Install the program that runs this model" onClick={() => ctx.pack(m.engine.split("-")[0])}>Install</button></>}</td>
                <td className="num">{formatBytes(m.size)}</td>
                <td className="hint">{m.licence}</td>
                <td style={{ textAlign: "end" }}>
                  <button className="btn ghost danger" title={`Delete ${m.name}`} onClick={() => remove(m.name)}><IconTrash /></button>
                </td>
              </tr>
            ))}
            {!ctx.models.length && <tr><td colSpan={5} className="hint">No models yet. <button className="link accent" onClick={() => setSection("get")}>Get one</button></td></tr>}
          </tbody>
        </table>}

        {section === "packs" && packs && (
          <>
            <p className="cards-note" style={{ marginBottom: 16 }}>The program an engine needs, installed once. Its size is shown before anything installs.</p>
            <div className="catalog">
              {packs.packs.map((p) => (
                <div key={p.pack} className="model-card">
                  <span className="name">{p.pack}</span>
                  <p>{p.what}</p>
                  <div className="foot">
                    <span className="size">{p.installed ? "Installed" : packs.bundled ? "Not installed" : `pip install "hibr[${p.pack}]"`}</span>
                    {!p.installed && <button className="btn" onClick={() => ctx.pack(p.pack)}>{packs.bundled ? "Install" : "How"}</button>}
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {section === "get" && <>
        <div className="find">
          <input className="input" type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Search by name or language, e.g. Hindi" aria-label="Search models" />
          <span className="hint">Hibr shows every file and its size before anything downloads.</span>
        </div>
        <div className="catalog">
          {shown.map((c) => {
            const base = c.name.split(":")[0];
            const chosen = langFor[c.name] ?? [];
            const name = c.pick ? `${base}:${chosen.join(c.join || ",")}` : c.name;
            const installed = ctx.models.some((m) => m.name === name);
            const list = Array.isArray(c.langs) ? c.langs : null;
            return (
              <div key={c.name} className="model-card">
                <span className="name">{c.name}</span>
                <p>{c.note || c.description}</p>
                <div className="facts">
                  {list && list.length <= 4 && <span className="fact">Reads {list.map(langName).join(", ")}</span>}
                  {list && list.length > 4 && (
                    <button className="fact link" onClick={() => setOpenList(openList === c.name ? null : c.name)}>
                      {list.length} languages · {openList === c.name ? "hide" : "see all"}
                    </button>
                  )}
                  {typeof c.langs === "string" && <span className="fact">{c.langs}</span>}
                  {c.langs !== null && <span className="fact">{c.boxes ? (c.layout ? "Boxes + layout" : "Boxes") : "Plain text, no boxes"}</span>}
                  <span className="fact">{c.hardware}</span>
                  {c.licence && <span className="fact" title="Licence">{c.licence}</span>}
                </div>
                {list && openList === c.name && (
                  <div className="lang-list">{list.map((code) => langName(code)).sort().join(" · ")}</div>
                )}
                {c.pick && list && (
                  <div className="pick">
                    <LangPicker value={chosen} allowed={list} single={c.pick === "one"}
                                onChange={(v) => setLangFor({ ...langFor, [c.name]: v })}
                                placeholder={c.pick === "one" ? "Choose a language" : "Choose languages"}
                                hint={c.pick === "one" ? "One language per download." : "Pick every language in your documents."} />
                  </div>
                )}
                <div className="foot">
                  <span className="size">{c.size}</span>
                  {installed && ctx.engines.some((e) => e.name === base && !e.installed) ? (
                    <button className="btn" title="The model is here; the program that runs it is not"
                            onClick={() => ctx.pack(base.split("-")[0])}><IconSave /> Install engine</button>
                  ) : (
                    <button className="btn" disabled={installed || (!!c.pick && !chosen.length)} onClick={() => ctx.pull(name)}>
                      {installed ? "Installed" : <><IconSave /> Pull</>}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        {catalog === null && <div className="skeleton" style={{ width: "40%" }} />}
        {catalog !== null && !shown.length && <p className="cards-note">Nothing matches “{find}”. Try another name or language, or <button className="link accent" onClick={() => setSection("hf")}>get a model from Hugging Face</button>.</p>}
        </>}
        {section === "hf" && <>
        <form className="panel hf-add" onSubmit={(e) => { e.preventDefault(); if (hfRepo) ctx.pull(`hf:${hfRepo}`); }}>
          <label htmlFor="hf-repo"><b>Any OCR model from Hugging Face</b>
            <span className="hint"> · a GGUF vision model: its repo has a model file and an mmproj file</span></label>
          <div className="hf-row">
            <input id="hf-repo" className="input" value={hf} onChange={(e) => setHf(e.target.value)} spellCheck={false}
                   placeholder="org/repo or a huggingface.co link, e.g. prithivMLmods/Xiaomi-OCR-0-GGUF" />
            <button className="btn" disabled={!hfRepo}>Pull</button>
            <a className="link" href="https://huggingface.co/models?search=ocr%20gguf" target="_blank" rel="noreferrer"
               onClick={(e) => { e.preventDefault(); openLink("https://huggingface.co/models?search=ocr%20gguf").catch(() => {}); }}>Find models</a>
          </div>
        </form>
        </>}
        </div>
        </div>
      </div>
    </>
  );
}

/** Pull dialog: shows the plan (files, sizes, sources, licence), asks, then streams progress. */
export function PullDialog({ name, onClose, onDone, onPack }: {
  name: string; onClose: () => void; onDone: () => void;
  /** Install the engine pack the model needs, right away (its size was shown here); `then`: pull this model after. */
  onPack: (pack: string, then?: string) => void;
}) {
  const [plan, setPlan] = useState<PullPlan | null>(null);
  const [pack, setPack] = useState<PackPlan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<Record<string, { done: number; total: number | null; status: string }>>({});
  const [state, setState] = useState<"plan" | "pulling" | "done">("plan");
  if (!plan && !error) api.plan(name).then((p) => {
    setPlan(p);
    if (p.pack) api.packPlan(p.pack).then(setPack).catch(() => {});
  }).catch((e) => setError((e as ApiError).message));
  const withPack = !!plan?.pack && pack?.bundled !== false;  // the app installs packs; pip users get the command
  function next() {  // after the model: its engine pack, so the model can run
    if (plan?.pack && pack?.bundled) { onClose(); onPack(plan.pack); } else onClose();
  }

  async function start() {
    setState("pulling");
    try {
      await api.pull(name, (e) => {
        if (e.status === "error") setError(e.error ?? "failed");
        else if (e.file) setProgress((p) => ({ ...p, [e.file!]: { done: e.completed ?? 0, total: e.total ?? null, status: e.status } }));
        if (e.status === "success") { setState("done"); onDone(); if (plan?.pack && pack?.bundled) next(); }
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
          {plan?.pack && (
            <div className="plan-row">
              <span>Engine pack <b>{plan.pack}</b>: the program that runs this model</span>
              <span className="hint">{pack?.download_bytes ? formatBytes(pack.download_bytes) : pack ? "–" : "checking …"}</span>
              <span className="src">{pack && !pack.bundled ? <>run <code>{pack.command}</code> yourself</>
                : plan.pack_first ? "installed first; then Hibr lists this model's files and sizes" : "installed right after the model"}</span>
            </div>
          )}
        </div>
        <div className="modal-foot">
          {plan && <span className="hint">{plan.download_bytes ? `Download ${formatBytes(plan.download_bytes + (withPack ? pack?.download_bytes ?? 0 : 0))}`
            : plan.pack_first ? `Engine pack ${pack?.download_bytes ? formatBytes(pack.download_bytes) : ""} first, then the model`
            : plan.pack ? "The model is here; its engine pack is not" : "Nothing to download: files exist locally"}</span>}
          {state === "plan" && plan?.installed && plan.pack && pack?.bundled
            && <button className="btn primary" onClick={next}>Install engine pack</button>}
          {state === "plan" && plan?.pack_first && pack?.bundled
            && <button className="btn primary" onClick={() => { onClose(); onPack(plan.pack!, name); }}>Install engine, then pull</button>}
          {state === "plan" && !(plan?.installed && plan.pack && pack?.bundled) && !plan?.pack_first
            && <button className="btn primary" disabled={!plan || plan.installed} onClick={start}>{plan?.installed ? "Installed" : "Pull"}</button>}
          {state === "pulling" && <button className="btn" disabled><span className="spin" /> Pulling …</button>}
          {state === "done" && <button className="btn primary" onClick={onClose}>Done</button>}
        </div>
      </div>
    </div>
  );
}

/** "org/repo" from what the user typed: org/repo, hf:org/repo, or a huggingface.co link (any page of the repo). */
export function hfName(text: string): string | null {
  const t = text.trim().replace(/^hf:/, "").replace(/^https?:\/\/(www\.)?(huggingface\.co|hf\.co)\//, "");
  const m = t.match(/^([\w.-]+)\/([\w.-]+)/);
  return m ? `${m[1]}/${m[2]}` : null;
}
