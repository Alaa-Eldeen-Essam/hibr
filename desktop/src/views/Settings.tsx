import { useEffect, useState, type ReactNode } from "react";
import { api, ApiError, inTauri, native, openLink, type KeyStatus, type UpdateInfo, type ModelServer } from "../api";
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
  const serverKey = keys.find((k) => k.provider === "server");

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
              <label>hibr command</label>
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
            <div style={{ display: "flex", gap: 10 }}>
              <button className="btn primary" disabled={!changed} onClick={() => ctx.saveSettings(draft)}>Save and restart engine</button>
              {inTauri() && <button className="btn" onClick={async () => { await native("stop_server"); ctx.saveSettings(draft); }}>Restart engine</button>}
            </div>
          </div>

          <div className="panel">
            <h2>Your own model server (optional)</h2>
            <span className="hint">
              Read pages with a vision model you run yourself in Ollama, LM Studio, vLLM or llama.cpp: anything with an
              OpenAI-compatible API. Its models appear in the engine menus as <code>server:&lt;model&gt;</code>. Pages go
              to this address and nowhere else.
            </span>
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
              ? <div className="banner info"><div className="grow">Connected · {srv.models.length} model(s){srv.models.length > 0 && <>: <code>{srv.models.slice(0, 8).join(", ")}{srv.models.length > 8 ? " …" : ""}</code></>}
                  {srv.models.length === 0 && <> · add a vision model first, e.g. <code>ollama pull qwen3-vl:8b</code></>}</div></div>
              : <div className="banner err"><div className="grow">{srv.error}</div></div>)}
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

          <div className="panel">
            <h2>Cloud engines (optional)</h2>
            <span className="hint">
              Gemini, Mistral, Claude, OpenAI, OpenRouter, Groq, Google Cloud Vision and OCR.space use your own API key. Pages you read with them are uploaded
              to that company and may cost money. Hibr never uses them unless you pick them. Keys are stored in the
              models folder (keys.json) and only shown masked.
            </span>
            {keys.filter((k) => k.provider !== "server").map((k) => (
              <div key={k.provider} className="field">
                <label>{k.name}</label>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <input className="input" type="password" style={{ flex: 1, minWidth: 220 }}
                         placeholder={k.set ? `${k.masked} (${k.source?.startsWith("environment") ? "from environment" : "saved"})` : "Paste your API key"}
                         value={typed[k.provider] ?? ""} onChange={(e) => setTyped({ ...typed, [k.provider]: e.target.value })} />
                  <button className="btn" disabled={!typed[k.provider]?.trim()} onClick={() => saveKey(k.provider)}>Save</button>
                  {k.set && !k.source?.startsWith("environment") &&
                    <button className="btn ghost danger" onClick={async () => { await api.removeKey(k.provider); loadKeys(); ctx.refresh(); }}>Remove</button>}
                </div>
                {!k.set && <span className="hint">Get a key: <Link url={k.get_key_url}>{k.get_key_url}</Link></span>}
                <CloudModelPicker provider={k.provider} keySet={k.set} toast={ctx.toast} />
              </div>
            ))}
          </div>

          <div className="panel">
            <h2>About</h2>
            <span className="hint">Hibr (حبر, “ink”): like Ollama, but for OCR. Pull, run and compare OCR engines and models locally, in every language. Apache-2.0 · Engines and models keep their own licences. Everything runs on this computer unless you pick a cloud engine. Made by <Link url="https://github.com/Alaa-Eldeen-Essam">Alaa Eldeen Essam</Link>.</span>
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
        </div>
      </div>
    </>
  );
}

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
