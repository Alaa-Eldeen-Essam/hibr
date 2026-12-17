import { useState } from "react";
import { inTauri, native } from "../api";
import type { Ctx, Settings as S } from "../App";

export function Settings({ ctx }: { ctx: Ctx }) {
  const [draft, setDraft] = useState<S>(ctx.settings);
  const changed = JSON.stringify(draft) !== JSON.stringify(ctx.settings);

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
            <h2>About</h2>
            <span className="hint">Hibr (حبر, “ink”) · Apache-2.0 · Engines and models keep their own licences. Everything runs on this computer.</span>
          </div>
        </div>
      </div>
    </>
  );
}
