import { useState } from "react";
import { api, ApiError, formatBytes, type PackPlan } from "../api";
import { IconSave, IconX } from "./icons";

/**
 * Install an engine pack (the Python packages an engine needs). Shows what pip will download and its size first;
 * nothing is installed until the user clicks Install. Each pack gets its own environment, so no other engine changes.
 */
export function PackDialog({ pack, auto, onClose, onInstalled }: {
  pack: string; onClose: () => void; onInstalled: () => Promise<void> | void;
  /** Start installing as soon as the plan is known (the Pull dialog already showed its size). */
  auto?: boolean;
}) {
  const [plan, setPlan] = useState<PackPlan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [state, setState] = useState<"plan" | "installing" | "restarting" | "done">("plan");
  const [last, setLast] = useState("");
  const [count, setCount] = useState(0);
  const [loaded, setLoaded] = useState(false);
  if (!loaded) {
    setLoaded(true);
    api.packPlan(pack).then((p) => { setPlan(p); if (auto && p.bundled && !p.installed && !p.error) install(); })
      .catch((e) => setError((e as ApiError).message));
  }

  async function install() {
    setState("installing"); setError(null);
    let failed: string | null = null;
    try {
      await api.installPack(pack, (e) => {
        if (e.status === "line" && e.line) { setLast(e.line); setCount((c) => c + 1); }
        if (e.status === "error") failed = e.error ?? "install failed";
      });
      if (failed) throw new ApiError(0, failed);
      setState("restarting");
      await onInstalled();
      setState("done");
    } catch (e) { setError((e as ApiError).message); setState("plan"); }
  }

  const sizes = [...(plan?.packages ?? [])].sort((a, b) => (b.bytes ?? 0) - (a.bytes ?? 0));
  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && state === "plan" && onClose()}>
      <div className="modal">
        <div className="modal-head">
          <div style={{ display: "flex", alignItems: "center" }}>
            <h3 style={{ flex: 1 }}>Engine pack: <code>{pack}</code></h3>
            {(state === "plan" || state === "done") && <button className="btn ghost" onClick={onClose}><IconX /></button>}
          </div>
          <div className="hint">{plan?.what ?? "Checking what it needs …"}</div>
        </div>
        <div className="modal-body">
          {error && <div className="banner err">{error}</div>}
          {!plan && !error && <div className="skeleton" />}
          {plan?.installed && <div className="banner info">Already installed.</div>}
          {plan && !plan.bundled && !plan.installed && (
            <div className="banner info"><div className="grow">Hibr here was installed with pip, so the app does not change that Python. Run in a terminal: <code>{plan.command}</code>, then restart Hibr.</div></div>
          )}
          {plan?.error && <div className="banner err">{plan.error}</div>}
          {state === "plan" && plan && !plan.installed && sizes.map((p) => (
            <div key={p.name} className="plan-row"><span>{p.name} <span className="hint">{p.version}</span></span><span className="hint">{p.bytes ? formatBytes(p.bytes) : "–"}</span></div>
          ))}
          {state === "installing" && <div style={{ padding: "10px 0" }}><div className="bar"><i className="indeterminate" /></div>
            <p className="hint" style={{ wordBreak: "break-all" }}>{count} steps · {last}</p></div>}
          {state === "restarting" && <p className="hint">Installed. Loading the engine list again …</p>}
          {state === "done" && <p>Ready: <b>{pack}</b> now shows in every engine menu. Get its models in Models (if it needs any).</p>}
        </div>
        <div className="modal-foot">
          {plan && plan.download_bytes != null && state === "plan" && !plan.installed && <span className="hint">Download {formatBytes(plan.download_bytes)} · {plan.packages.length} packages</span>}
          {state === "plan" && plan?.bundled && !plan.installed && (
            <button className="btn primary" disabled={!!plan.error} onClick={install}><IconSave /> Install</button>
          )}
          {(state === "installing" || state === "restarting") && <button className="btn" disabled><span className="spin" /> {state === "installing" ? "Installing …" : "Restarting …"}</button>}
          {state === "done" && <button className="btn primary" onClick={onClose}>Done</button>}
        </div>
      </div>
    </div>
  );
}
