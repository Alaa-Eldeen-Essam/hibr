import { useEffect, useState } from "react";
import { api, ApiError, inTauri, native, type KeyStatus } from "../api";
import type { Ctx, Settings as S } from "../App";

export function Settings({ ctx }: { ctx: Ctx }) {
  const [draft, setDraft] = useState<S>(ctx.settings);
  const changed = JSON.stringify(draft) !== JSON.stringify(ctx.settings);
  const [keys, setKeys] = useState<KeyStatus[]>([]);
  const [typed, setTyped] = useState<Record<string, string>>({});
  const loadKeys = () => api.keys().then(setKeys).catch(() => {});
  useEffect(() => { if (ctx.server === "ok") loadKeys(); }, [ctx.server]);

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
              <span>API</span><span><code>http://127.0.0.1:{ctx.settings.port}</code> · <a href={`http://127.0.0.1:${ctx.settings.port}/docs`} target="_blank" rel="noreferrer" style={{ color: "var(--accent)" }}>docs</a></span>
              <span>Models folder</span><span><code>{ctx.home ?? "–"}</code></span>
            </div>
            {ctx.serverError && <div className="banner err">{ctx.serverError}</div>}
          </div>

          <div className="panel">
            <h2>Where Hibr runs</h2>
            <div className="field">
              <label>hibr command</label>
              <input className="input" value={draft.bin} placeholder="found automatically" onChange={(e) => setDraft({ ...draft, bin: e.target.value })} />
              <span className="hint">The app starts <code>hibr serve</code> with this command. Leave empty to find it on PATH or in a conda env named ocrhub.</span>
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
            <h2>Cloud engines (optional)</h2>
            <span className="hint">
              Gemini, Mistral, Claude, OpenAI and OpenRouter use your own API key. Pages you read with them are uploaded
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
                {!k.set && <span className="hint">Get a key: <a href={k.get_key_url} target="_blank" rel="noreferrer" style={{ color: "var(--accent)" }}>{k.get_key_url}</a></span>}
              </div>
            ))}
          </div>

          <div className="panel">
            <h2>About</h2>
            <span className="hint">Hibr (حبر, “ink”) · Apache-2.0 · Engines and models keep their own licences. Everything runs on this computer unless you pick a cloud engine.</span>
          </div>
        </div>
      </div>
    </>
  );
}
