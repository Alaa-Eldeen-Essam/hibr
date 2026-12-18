import { useState } from "react";
import { api, ApiError, formatBytes, type Recommendation } from "../api";
import { langName } from "../languages";
import { IconSave, IconX } from "./icons";

/**
 * Shown when "auto" finds no installed engine for the chosen languages: the recommended model, what it downloads
 * (with sizes), what else it needs, and a button that downloads it (only after the user clicks) and reads the file.
 */
export function RecommendDialog({ langs, onClose, onReady, onBrowse }: {
  langs: string[]; onClose: () => void; onReady: () => void; onBrowse: () => void;
}) {
  const [rec, setRec] = useState<Recommendation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [state, setState] = useState<"ask" | "pulling" | "done">("ask");
  const [done, setDone] = useState<Record<string, number>>({});
  const [loaded, setLoaded] = useState(false);
  if (!loaded) {
    setLoaded(true);
    api.recommend(langs).then(setRec).catch((e) => setError((e as ApiError).message));
  }

  const total = rec?.downloads.reduce((a, d) => a + (d.bytes ?? 0), 0) ?? 0;
  const got = Object.values(done).reduce((a, b) => a + b, 0);
  const blocked = !!rec && (!!rec.pip || !!rec.system);
  const names = langs.map(langName).join(" + ");

  async function start() {
    if (!rec) return;
    setState("pulling");
    try {
      for (const name of rec.models) {
        let failed: string | null = null;
        await api.pull(name, (e) => {
          if (e.status === "error") failed = e.error ?? "download failed";
          else if (e.file) setDone((d) => ({ ...d, [`${name}/${e.file}`]: e.completed ?? 0 }));
        });
        if (failed) throw new ApiError(0, `${name}: ${failed}`);
      }
      setState("done");
      onReady();
    } catch (e) {
      setError((e as ApiError).message);
      setState("ask");
    }
  }

  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && state !== "pulling" && onClose()}>
      <div className="modal">
        <div className="modal-head">
          <div style={{ display: "flex", alignItems: "center" }}>
            <h3 style={{ flex: 1 }}>Get an engine for {names}</h3>
            {state !== "pulling" && <button className="btn ghost" onClick={onClose}><IconX /></button>}
          </div>
          <div className="hint">No installed engine reads {names} yet. Nothing downloads until you click the button.</div>
        </div>
        <div className="modal-body">
          {error && <div className="banner err">{error}</div>}
          {!rec && !error && <div className="skeleton" />}
          {rec && (
            <>
              <p style={{ marginTop: 0 }}>Recommended: <b><code>{rec.engine}</code></b>, {rec.reason}.</p>
              <div className="kv">
                <span>Runs on</span><span>{rec.hardware}</span>
                <span>Licence</span><span>{rec.licence}</span>
                {rec.pip && <><span>Needs first</span><span>its Python package. In a terminal run <code>pip install "hibr[{rec.pip}]"</code>, then restart Hibr.</span></>}
                {rec.system && <><span>Needs first</span><span>the program {rec.system}</span></>}
              </div>
              {rec.downloads.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  {rec.downloads.map((d) => (
                    <div key={d.name} className="plan-row">
                      <span><code>{d.name}</code></span>
                      <span className="hint">{d.bytes === null ? "size unknown (offline?)" : d.bytes ? formatBytes(d.bytes) : "already on disk"}</span>
                    </div>
                  ))}
                  {state !== "ask" && <div className="bar" style={{ marginTop: 10 }}><i style={{ width: `${total ? Math.min(100, (100 * got) / total) : 100}%` }} /></div>}
                </div>
              )}
            </>
          )}
        </div>
        <div className="modal-foot">
          {rec && <span className="hint">{rec.models.length ? `Download ${formatBytes(total)} in all` : "Nothing to download"}</span>}
          <button className="btn" disabled={state === "pulling"} onClick={onBrowse}>Choose another model</button>
          {state === "ask" && (
            <button className="btn primary" disabled={!rec || blocked} onClick={start}>
              <IconSave /> {rec?.models.length ? "Download and read" : "Read"}
            </button>
          )}
          {state === "pulling" && <button className="btn" disabled><span className="spin" /> Downloading …</button>}
        </div>
      </div>
    </div>
  );
}
