import { useEffect, useState } from "react";
import { api, ApiError, cloudConsent, inTauri, type WatchState } from "../api";
import type { Ctx } from "../App";

/** Watch one folder: files that arrive are read with the engine, languages and format chosen for the batch. */
export function WatchPanel({ ctx, engine, langs, format }: { ctx: Ctx; engine: string; langs: string[]; format: string }) {
  const [state, setState] = useState<WatchState | null>(null);
  const [folder, setFolder] = useState(() => localStorage.getItem("hibr.watch") ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (ctx.server !== "ok") return;
    const look = () => api.watch().then(setState).catch(() => {});
    look();
    const t = setInterval(look, 2000);
    return () => clearInterval(t);
  }, [ctx.server]);

  async function pick() {
    const { open } = await import("@tauri-apps/plugin-dialog");
    const dir = await open({ directory: true, title: "Watch this folder" });
    if (typeof dir === "string") setFolder(dir);
  }
  async function start() {
    if (!folder.trim() || !cloudConsent(engine, ctx.engines)) return;
    setBusy(true); setError(null);
    try {
      setState(await api.startWatch({ folder: folder.trim(), engine, langs: langs.join(","), format: format === "txt" ? "text" : format }));
      localStorage.setItem("hibr.watch", folder.trim());
    } catch (e) { setError(e as ApiError); } finally { setBusy(false); }
  }
  const failed = state?.files.filter((f) => f.error).length ?? 0;

  return (
    <section className="panel watch">
      <h2>Watch a folder</h2>
      {state?.running ? (
        <div className="watch-row">
          <span className="dot ok" />
          <div className="grow">Reading what arrives in <b>{state.folder}</b> with <b>{state.engine}</b>
            <div className="hint">Results go to {state.out}. It runs while Hibr is open.</div></div>
          <button className="btn" onClick={async () => setState(await api.stopWatch())}>Stop watching</button>
        </div>
      ) : (
        <>
          <span className="hint">Drop scans into a folder and Hibr reads them as they arrive, for as long as it is open.
            Files already in the folder are read too. Results go to a <code>hibr-out</code> folder inside it.</span>
          <form className="watch-row" onSubmit={(e) => { e.preventDefault(); start(); }}>
            <input className="input" style={{ flex: 1, minWidth: 220 }} value={folder} placeholder="Folder to watch" aria-label="Folder to watch" onChange={(e) => setFolder(e.target.value)} />
            {inTauri() && <button type="button" className="btn" onClick={pick}>Choose …</button>}
            <button className="btn primary" disabled={!folder.trim() || busy || !langs.length}>{busy && <span className="spin" />} Start watching</button>
          </form>
        </>
      )}
      {error && <div className="banner err"><div className="grow">{error.message}</div>
        {error.missingModel && <button className="btn" onClick={() => ctx.pull(error.missingModel!)}>Get {error.missingModel}</button>}</div>}
      {!!state?.files.length && (
        <div className="batch-rows">
          <div className="hint" style={{ padding: "0 8px 6px" }}>Last {state.files.length} file{state.files.length === 1 ? "" : "s"}{failed > 0 && <> · <b className="bad">{failed} failed</b></>}</div>
          {state.files.map((f) => (
            <div key={f.name + f.time} className={`batch-row ${f.error ? "error" : "done"}`}>
              <span className={`dot ${f.error ? "err" : "ok"}`} /><span className="name">{f.name}</span>
              <span className="note" title={f.error ?? f.saved ?? ""}>{f.error ?? new Date(f.time * 1000).toLocaleTimeString()}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
