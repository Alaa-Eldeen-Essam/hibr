import { useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, inTauri, native, openLink, type KeyStatus, type UpdateInfo, type ModelServer, type ServerSuggestion, type CacheStats, type Corrections, saveFile } from "../api";
import type { Ctx, Settings as S } from "../App";
import { CloudModelPicker } from "../components/CloudModelPicker";

export function Settings({ ctx }: { ctx: Ctx }) {
  const [draft, setDraft] = useState<S>(ctx.settings);
  const changed = JSON.stringify(draft) !== JSON.stringify(ctx.settings);
  const [updates, setUpdates] = useState<UpdateInfo | null>(null);
  useEffect(() => { api.update().then(setUpdates).catch(() => {}); }, []);
  const [keys, setKeys] = useState<KeyStatus[]>([]);
  const [typed, setTyped] = useState<Record<string, string>>({});
  const loadKeys = () => api.keys().then(setKeys).catch(() => {});
  const [srv, setSrv] = useState<ModelServer | null>(null);
  const [srvUrl, setSrvUrl] = useState("");
  const [srvBusy, setSrvBusy] = useState(false);
  const loadServer = async () => {
    setSrvBusy(true);
    try { const s = await api.modelServer(); setSrv(s); setSrvUrl(s.url); } catch { setSrv(null); } finally { setSrvBusy(false); }
  };
  useEffect(() => { if (ctx.server === "ok") { loadKeys(); loadServer(); } }, [ctx.server]);
  async function saveServer(url: string | null) {
    setSrvBusy(true);
    try {
      const s = await api.setModelServer(url);
      setSrv(s); setSrvUrl(s.url); ctx.refresh();
      ctx.toast(s.reachable ? `Connected: ${s.models.length} model(s)` : "Saved, but the server does not answer");
    } catch (e) { ctx.toast((e as ApiError).message); } finally { setSrvBusy(false); }
  }
  const [section, setSection] = useState(() => sessionStorage.getItem("hibr.settings-section") ?? "general");
  const show = (id: string) => { setSection(id); sessionStorage.setItem("hibr.settings-section", id); };
  const ready = keys.filter((k) => k.provider !== "server" && k.set).length;
  const serverKey = keys.find((k) => k.provider === "server");
  const [cacheInfo, setCacheInfo] = useState<CacheStats | null>(null);
  useEffect(() => { if (ctx.server === "ok") api.cacheStats().then(setCacheInfo).catch(() => {}); }, [ctx.server]);

  const [fixed, setFixed] = useState<Corrections | null>(null);
  useEffect(() => { if (ctx.server === "ok") api.corrections().then(setFixed).catch(() => {}); }, [ctx.server]);

  // Get a vision model into Ollama from here (POST /api/server/pull), with progress and cancel.
  const [suggest, setSuggest] = useState<ServerSuggestion[]>([]);
  const [pullName, setPullName] = useState("");
  const [pulling, setPulling] = useState<{ model: string; status: string; done: number; total: number } | null>(null);
  const pullAbort = useRef<AbortController | null>(null);
  const [pullError, setPullError] = useState<string | null>(null);
  useEffect(() => { if (srv?.ollama && !suggest.length) api.serverSuggestions().then(setSuggest).catch(() => {}); }, [srv?.ollama]);
  async function pullModel(model: string) {
    const ctl = new AbortController();
    pullAbort.current = ctl;
    setPulling({ model, status: "starting", done: 0, total: 0 });
    setPullError(null);
    let failed: string | null = null;
    try {
      await api.serverPull(model, (e) => {
        if (e.status === "error") failed = e.error ?? "download failed";
        else setPulling((p) => p && { ...p, status: e.status, done: e.completed ?? p.done, total: e.total ?? p.total });
      }, ctl.signal);
      if (failed) setPullError(failed);
      else { ctx.toast(`${model} is ready: pick server:${model} in any engine menu`); setPullName(""); }
    } catch (e) {
      if (!ctl.signal.aborted) setPullError((e as ApiError).message);
      else ctx.toast("Download stopped");
    } finally {
      setPulling(null); pullAbort.current = null;
      loadServer(); ctx.refresh();
    }
  }
  const mb = (n: number) => `${(n / 1e6).toLocaleString(undefined, { maximumFractionDigits: 0 })} MB`;

  async function saveKey(provider: string) {
    try {
      await api.setKey(provider, typed[provider] ?? "");
      setTyped({ ...typed, [provider]: "" });
      ctx.toast("Key saved");
      loadKeys();
      ctx.refresh();
    } catch (e) { ctx.toast((e as ApiError).message); }
  }

  return (
    <>
      <div className="topbar"><h1>Settings</h1></div>
      <div className="content">
        <div className="settings">
          <nav className="side-nav" aria-label="Settings sections">
            {SECTIONS.map(([id, label]) => (
              <button key={id} className={section === id ? "on" : ""} aria-current={section === id ? "page" : undefined} onClick={() => show(id)}>
                {label}{id === "cloud" && ready > 0 && <small>{ready} ready</small>}{id === "server" && srv?.reachable && <small>connected</small>}
              </button>
            ))}
          </nav>
          <div className={`cards ${section === "general" ? "two" : ""}`}>
            {section === "general" && (<>
              <div className="stack">
                <div className="panel">
                  <h2>Engine</h2>
                  <div className="kv">
                    <span>Status</span><span><span className={`dot ${ctx.server}`} style={{ display: "inline-block", marginInlineEnd: 8 }} />
                      {ctx.server === "ok" ? "Running" : ctx.server === "wait" ? "Starting …" : "Not running"}</span>
                    <span>Version</span><span>{ctx.version ?? "–"}</span>
                    <span>API</span><span><code>http://127.0.0.1:{ctx.settings.port}</code> · <Link url={`http://127.0.0.1:${ctx.settings.port}/docs`}>API docs</Link></span>
                    <span>Help</span><span><Link url={GUIDE}>User guide</Link> · <Link url={`${REPO}/issues`}>Report a problem</Link></span>
                    <span>Models folder</span><span><code>{ctx.home ?? "–"}</code></span>
                  </div>
                  {ctx.serverError && <div className="banner err">{ctx.serverError}</div>}
                </div>
                <div className="panel">
                  <h2>Where Hibr runs</h2>
                  <div className="field">
                    <label>Hibr command</label>
                    <input className="input" value={draft.bin} placeholder={ctx.bundled ? "the one inside the app (recommended)" : "found automatically"} onChange={(e) => setDraft({ ...draft, bin: e.target.value })} />
                    <span className="hint">{ctx.bundled
                      ? <>Leave empty to use the Hibr inside the app. To use one you installed with pip instead (for example with more engines), enter its <code>hibr</code> command.</>
                      : <>The app starts <code>hibr serve</code> with this command. Leave empty to find it on PATH or in a conda env named ocrhub.</>}</span>
                  </div>
                  <div className="field">
                    <label>Models folder (HIBR_HOME)</label>
                    <input className="input" value={draft.home} placeholder="~/.hibr" onChange={(e) => setDraft({ ...draft, home: e.target.value })} />
                  </div>
                  <div className="field">
                    <label>Port</label>
                    <input className="input" type="number" value={draft.port} style={{ width: 120 }} onChange={(e) => setDraft({ ...draft, port: Number(e.target.value) || 8765 })} />
                  </div>
                  <div className="row">
                    <button className="btn primary" disabled={!changed} onClick={() => ctx.saveSettings(draft)}>Save and restart engine</button>
                    {inTauri() && <button className="btn" onClick={async () => { await native("stop_server"); ctx.saveSettings(draft); }}>Restart engine</button>}
                  </div>
                </div>
              </div>
              <div className="stack">
                <div className="panel">
                  <h2>Appearance</h2>
                  <div className="seg" role="group" aria-label="Theme">
                    {([["system", "Same as computer"], ["light", "Light"], ["dark", "Dark"]] as const).map(([t, label]) => (
                      <button key={t} className={ctx.theme === t ? "on" : ""} aria-pressed={ctx.theme === t} onClick={() => ctx.setTheme(t)}>{label}</button>
                    ))}
                  </div>
                </div>
                <div className="panel">
                  <h2>Result cache</h2>
                  <p className="note">
                    A page read again with the same engine and settings comes back at once, and cloud engines are not paid
                    twice. Only the results are kept (no images, no file names), in the models folder; the oldest go first
                    past 200 MB.
                  </p>
                  <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                    <span className="grow">{cacheInfo ? <>{cacheInfo.entries.toLocaleString()} page{cacheInfo.entries === 1 ? "" : "s"} · {(cacheInfo.bytes / 1e6).toFixed(1)} MB
                      {!cacheInfo.enabled && <> · off (HIBR_NO_CACHE is set)</>}</> : "…"}</span>
                    <button className="btn" disabled={!cacheInfo?.entries} onClick={async () => {
                      const r = await api.clearCache(); ctx.toast(`Removed ${r.removed} cached page(s)`); setCacheInfo(await api.cacheStats());
                    }}>Clear cache</button>
                  </div>
                </div>
                <div className="panel">
                  <h2>Corrections as training data</h2>
                  <label className="opt"><input type="checkbox" checked={fixed?.enabled ?? false} disabled={!fixed}
                           onChange={async (e) => setFixed(await api.keepCorrections(e.target.checked).catch(() => fixed))} />
                    <span><b>Keep the lines I correct</b><small>When you fix a line in Read, its picture and right text are saved in the models folder. They never leave this computer.</small></span></label>
                  {!!fixed?.count && <div className="row">
                    <span className="grow">{fixed.count.toLocaleString()} line{fixed.count === 1 ? "" : "s"} kept</span>
                    <button className="btn" title="Pictures and texts, as Hugging Face and PaddleOCR training read them" onClick={async () => {
                      try { if (await saveFile("hibr-corrections.zip", await api.exportCorrections(), "ZIP", "zip")) ctx.toast("Saved"); }
                      catch (e) { ctx.toast((e as ApiError).message); }
                    }}>Export</button>
                    <button className="btn ghost danger" onClick={async () => {
                      if (!confirm(`Delete ${fixed.count} corrected line(s)? This cannot be undone.`)) return;
                      await api.clearCorrections(); setFixed(await api.corrections());
                    }}>Delete</button></div>}
                </div>
              </div>
            </>)}
            {section === "cloud" && (<>
                <p className="cards-note wide">Pages you read with a cloud engine are uploaded to that company and may cost money. Hibr never uses one unless
                  you pick it. Keys stay on this computer (keys.json in the models folder) and are only shown masked. Set a monthly limit
                  in <button className="link accent" onClick={() => ctx.go("usage")}>Usage</button>.</p>
                {[...keys].filter((k) => k.provider !== "server").sort((a, b) => Number(b.set) - Number(a.set)).map((k) => (
                  <div key={k.provider} className="panel">
                    <div className="panel-head"><h2>{k.name}</h2>{k.set ? <span className="badge good">key saved</span> : <span className="badge">no key</span>}</div>
                    <div className="field">
                      <label htmlFor={`key-${k.provider}`}>API key</label>
                      <div className="row">
                        <input id={`key-${k.provider}`} className="input" type="password"
                               placeholder={k.set ? `${k.masked} (${k.source?.startsWith("environment") ? "from environment" : "saved"})` : "Paste your key"}
                               value={typed[k.provider] ?? ""} onChange={(e) => setTyped({ ...typed, [k.provider]: e.target.value })} />
                        <button className="btn" disabled={!typed[k.provider]?.trim()} onClick={() => saveKey(k.provider)}>Save</button>
                        {k.set && !k.source?.startsWith("environment") &&
                          <button className="btn ghost danger" onClick={async () => { await api.removeKey(k.provider); loadKeys(); ctx.refresh(); }}>Remove</button>}
                      </div>
                      {!k.set && <span className="hint">Get a key at <Link url={k.get_key_url}>{k.get_key_url.replace(/^https?:\/\//, "")}</Link></span>}
                    </div>
                    <CloudModelPicker provider={k.provider} keySet={k.set} toast={ctx.toast} />
                  </div>
                ))}
            </>)}
            {section === "server" && (
                <div className="panel wide">
                  <h2>Your own model server</h2>
                  <p className="note">
                    Read pages with a vision model you run yourself in Ollama, LM Studio, vLLM or llama.cpp: anything with an
                    OpenAI-compatible API. Its models appear in the engine menus as <code>server:&lt;model&gt;</code>. Pages go
                    to this address and nowhere else.
                  </p>
                  <div className="field">
                    <label>Server address</label>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <input className="input" style={{ flex: 1, minWidth: 260 }} value={srvUrl} placeholder="http://localhost:11434/v1"
                             onChange={(e) => setSrvUrl(e.target.value)} />
                      <button className="btn primary" disabled={srvBusy || !srvUrl.trim() || srvUrl.trim() === srv?.url} onClick={() => saveServer(srvUrl.trim())}>Save</button>
                      <button className="btn" disabled={srvBusy} onClick={loadServer}>{srvBusy ? <span className="spin" /> : null} Test</button>
                      {srv?.source && !srv.source.startsWith("default") && !srv.source.startsWith("environment") &&
                        <button className="btn ghost" onClick={() => saveServer(null)}>Use default</button>}
                    </div>
                    <span className="hint">Ollama <code>http://localhost:11434/v1</code> · LM Studio <code>http://localhost:1234/v1</code> · vLLM <code>http://localhost:8000/v1</code>
                      {srv?.source.startsWith("environment") && <> · set by HIBR_SERVER_URL</>}</span>
                  </div>
                  {srv && (srv.reachable
                    ? <div className="banner info"><div className="grow">Connected{srv.ollama ? " to Ollama" : ""} · {srv.models.length} model(s)
                        {srv.models.length === 0 && <> · get a vision model below</>}</div>
                        <button className="btn ghost" disabled={srvBusy} onClick={() => { loadServer(); ctx.refresh(); }}>Refresh</button></div>
                    : <div className="banner err"><div className="grow">{srv.error}</div>
                        <button className="btn ghost" disabled={srvBusy} onClick={() => { loadServer(); ctx.refresh(); }}>Try again</button></div>)}
                  {srv?.reachable && srv.models.length > 0 && (
                    <div className="srv-models">
                      {srv.models.map((m) => {
                        const reads = srv.vision?.[m];
                        return (
                          <div key={m} className="srv-model">
                            <code>server:{m}</code>
                            {reads === true && <span className="badge good">reads images</span>}
                            {reads === false && <span className="badge">text only: can't read a page</span>}
                          </div>
                        );
                      })}
                    </div>
                  )}
                  {srv?.reachable && srv.ollama && (
                    <div className="field">
                      <label>Get a vision model into Ollama</label>
                      {pullError && <div className="banner err" role="alert" style={{ margin: 0 }}><div className="grow">{pullError}</div></div>}
                      {pulling ? (
                        <div className="srv-pull">
                          <div className="grow">
                            <div>{pulling.model}: {pulling.status}{pulling.total > 0 && <> · {mb(pulling.done)} of {mb(pulling.total)}</>}</div>
                            <div className="bar"><i className={pulling.total ? "" : "indeterminate"}
                              style={{ width: pulling.total ? `${Math.round((100 * pulling.done) / pulling.total)}%` : undefined }} /></div>
                          </div>
                          <button className="btn ghost danger" onClick={() => pullAbort.current?.abort()}>Stop</button>
                        </div>
                      ) : (
                        <>
                          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                            <input className="input" style={{ flex: 1, minWidth: 220 }} value={pullName} placeholder="model name, e.g. glm-ocr or qwen3-vl:8b"
                                   onChange={(e) => setPullName(e.target.value)}
                                   onKeyDown={(e) => { if (e.key === "Enter" && pullName.trim()) pullModel(pullName.trim()); }} />
                            <button className="btn primary" disabled={!pullName.trim()} onClick={() => pullModel(pullName.trim())}>Download</button>
                          </div>
                          <span className="hint">
                            {suggest.filter((g) => !srv.models.includes(g.model) && !srv.models.includes(`${g.model}:latest`)).map((g, i) => (
                              <span key={g.model}>{i > 0 && " · "}<a href="#" onClick={(e) => { e.preventDefault(); setPullName(g.model); }}>{g.model}</a> ({g.note})</span>
                            ))}
                            {" "}· Ollama shows the size as the download starts; you can stop it. More: <a href="#" onClick={(e) => { e.preventDefault(); openLink("https://ollama.com/search?c=vision"); }}>ollama.com</a>
                          </span>
                        </>
                      )}
                    </div>
                  )}
                  {serverKey && (
                    <div className="field">
                      <label>Server API key (only if your server asks for one)</label>
                      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <input className="input" type="password" style={{ flex: 1, minWidth: 220 }}
                               placeholder={serverKey.set ? `${serverKey.masked} (saved)` : "not needed for Ollama or LM Studio"}
                               value={typed.server ?? ""} onChange={(e) => setTyped({ ...typed, server: e.target.value })} />
                        <button className="btn" disabled={!typed.server?.trim()} onClick={async () => { await saveKey("server"); loadServer(); }}>Save</button>
                        {serverKey.set && !serverKey.source?.startsWith("environment") &&
                          <button className="btn ghost danger" onClick={async () => { await api.removeKey("server"); loadKeys(); loadServer(); }}>Remove</button>}
                      </div>
                    </div>
                  )}
                </div>
            )}
            {section === "about" && (
                <div className="panel wide">
                  <h2>About</h2>
                  <span className="hint">Hibr (حبر, “ink”): like Ollama, but for OCR. Pull, run and compare OCR engines and models locally, in every language. Licence: MITNC-1.1 · Engines and models keep their own licences. Everything runs on this computer unless you pick a cloud engine. Made by <Link url="https://github.com/Alaa-Eldeen-Essam">Alaa Eldeen Essam</Link>.</span>
                  <label className="toggle" style={{ marginTop: 10, display: "flex", gap: 8 }}>
                    <input type="checkbox" checked={updates?.enabled ?? true}
                           onChange={async (e) => setUpdates(await api.setUpdateCheck(e.target.checked).catch(() => updates))} />
                    Tell me when a new version is out
                    <span className="hint">(asks GitHub's release list once a day; nothing about you or your documents is sent)</span>
                  </label>
                  {updates?.newer && updates.url && <div className="hint">Hibr {updates.latest} is out: <Link url={updates.url}>see what's new</Link></div>}
                  <div style={{ marginTop: 10 }}><button className="btn" onClick={ctx.setup}>Run setup again</button>
                    <span className="hint" style={{ marginInlineStart: 10 }}>Choose languages and get the engines that suit them.</span></div>
                </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

const SECTIONS = [["general", "General"], ["cloud", "Cloud engines"], ["server", "Your model server"], ["about", "About and updates"]] as const;
const REPO = "https://github.com/Alaa-Eldeen-Essam/hibr";
const GUIDE = `${REPO}#readme`;

/** A link that opens in the user's browser. */
function Link({ url, children }: { url: string; children: ReactNode }) {
  return (
    <a href={url} style={{ color: "var(--accent)" }} title={url}
       onClick={(e) => { e.preventDefault(); openLink(url).catch(() => navigator.clipboard?.writeText(url)); }}>
      {children}
    </a>
  );
}
