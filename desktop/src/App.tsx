import React, { useCallback, useEffect, useState } from "react";
import { api, native, setPort, type EngineInfo, type ModelInfo, type ModelServer } from "./api";
import { IconBatch, IconCompare, IconModels, IconMoon, IconRead, IconSettings, IconSun } from "./components/icons";
import { Batch } from "./views/Batch";
import { Compare } from "./views/Compare";
import { Models, PullDialog } from "./views/Models";
import { Read, type DocState } from "./views/Read";
import { Settings } from "./views/Settings";

export interface Settings { bin: string; home: string; port: number }
type View = "read" | "compare" | "batch" | "models" | "settings";

export interface Ctx {
  engines: EngineInfo[];
  models: ModelInfo[];
  /** The user's own OpenAI-compatible server (engine "server"), if it answers. */
  modelServer: ModelServer | null;
  settings: Settings;
  server: "ok" | "wait" | "err";
  serverError: string | null;
  version: string | null;
  home: string | null;
  refresh: () => void;
  pull: (name: string) => void;
  /** Switch to another view (Read, Models, ...). */
  go: (view: View) => void;
  toast: (msg: string) => void;
  saveSettings: (s: Settings) => void;
}

const loadSettings = (): Settings => ({ bin: "", home: "", port: 8765, ...JSON.parse(localStorage.getItem("hibr.settings") ?? "{}") });

export default function App() {
  const [view, setView] = useState<View>(() => (location.hash.replace(/^#\/?/, "").split("?")[0] as View) || "read");
  const [theme, setTheme] = useState(/[?&]theme=(light|dark)/.exec(location.hash)?.[1] ?? localStorage.getItem("hibr.theme") ?? "dark");
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [server, setServer] = useState<Ctx["server"]>("wait");
  const [serverError, setServerError] = useState<string | null>(null);
  const [version, setVersion] = useState<string | null>(null);
  const [home, setHome] = useState<string | null>(null);
  const [engines, setEngines] = useState<EngineInfo[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [modelServer, setModelServer] = useState<ModelServer | null>(null);
  const [pulling, setPulling] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [readDoc, setReadDoc] = useState<DocState>({ file: null, preview: null, result: null });
  const [cmpDoc, setCmpDoc] = useState<DocState>({ file: null, preview: null, result: null });

  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem("hibr.theme", theme); }, [theme]);
  useEffect(() => {
    if (location.hash.replace(/^#\/?/, "").split("?")[0] !== view) location.hash = `/${view}`;
  }, [view]);

  const toast = useCallback((msg: string) => { setToastMsg(msg); setTimeout(() => setToastMsg(null), 2600); }, []);
  const refresh = useCallback(() => {
    api.engines().then(setEngines).catch(() => {});
    api.models().then(setModels).catch(() => {});
    api.modelServer().then(setModelServer).catch(() => setModelServer(null));
  }, []);

  // Start the engine (hibr serve) through the native shell, then wait until the API answers.
  const boot = useCallback(async (s: Settings) => {
    setServer("wait");
    setServerError(null);
    setPort(s.port);
    const defaults = await native<{ bin: string | null; home: string | null; start_hash: string | null }>("defaults");
    const info = await native<{ error: string | null }>("start_server", {
      bin: s.bin || defaults?.bin || null, home: s.home || defaults?.home || null, port: s.port });
    if (info?.error) { setServer("err"); setServerError(info.error); return; }
    for (let i = 0; i < 120; i++) {
      try {
        const v = await api.version();
        setVersion(v.version);
        setHome(v.home);
        setServer("ok");
        refresh();
        if (defaults?.start_hash) {
          location.hash = defaults.start_hash;
          const t = /[?&]theme=(light|dark)/.exec(defaults.start_hash)?.[1];
          if (t) setTheme(t);
          setView((defaults.start_hash.replace(/^#?\/?/, "").split("?")[0] as View) || "read");
        }
        return;
      } catch { await new Promise((r) => setTimeout(r, 500)); }
    }
    setServer("err");
    setServerError("The engine did not answer within 60 s. Check the hibr command in Settings.");
  }, [refresh]);

  useEffect(() => { boot(settings); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const ctx: Ctx = {
    engines, models, modelServer, settings, server, serverError, version, home, refresh, toast,
    pull: (name) => setPulling(name),
    go: setView,
    saveSettings: (s) => { localStorage.setItem("hibr.settings", JSON.stringify(s)); setSettings(s); boot(s); },
  };

  const nav: [View, string, () => React.ReactElement][] = [
    ["read", "Read", () => <IconRead />], ["compare", "Compare", () => <IconCompare />], ["batch", "Batch", () => <IconBatch />],
    ["models", "Models", () => <IconModels />], ["settings", "Settings", () => <IconSettings />],
  ];

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><img src="/hibr-icon.svg" alt="" /><b>hibr</b><span>حبر</span></div>
        {nav.map(([id, label, icon]) => (
          <button key={id} className={`nav ${view === id ? "active" : ""}`} onClick={() => setView(id)}>{icon()} {label}</button>
        ))}
        <div className="grow" />
        <button className="nav" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
          {theme === "dark" ? <IconSun /> : <IconMoon />} {theme === "dark" ? "Light theme" : "Dark theme"}
        </button>
        <div className="status" title={serverError ?? ""}>
          <span className={`dot ${server}`} />
          {server === "ok" ? <>Engine ready · {models.length} models</> : server === "wait" ? "Starting engine …" : "Engine not running"}
        </div>
      </aside>
      <main className="main">
        {server === "err" && view !== "settings" && (
          <div className="content" style={{ flex: "none", paddingBottom: 0 }}>
            <div className="banner err"><div className="grow">{serverError}</div><button className="btn" onClick={() => setView("settings")}>Open settings</button></div>
          </div>
        )}
        {view === "read" && <Read ctx={ctx} doc={readDoc} setDoc={setReadDoc} />}
        {view === "compare" && <Compare ctx={ctx} doc={cmpDoc} setDoc={setCmpDoc} />}
        {view === "batch" && <Batch ctx={ctx} />}
        {view === "models" && <Models ctx={ctx} />}
        {view === "settings" && <Settings ctx={ctx} />}
      </main>
      {pulling && <PullDialog name={pulling} onClose={() => setPulling(null)} onDone={refresh} />}
      {toastMsg && <div className="toast">{toastMsg}</div>}
    </div>
  );
}
