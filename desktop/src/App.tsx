import React, { useCallback, useEffect, useState } from "react";
import { api, native, openLink, setPort, type UpdateInfo, type EngineInfo, type ModelInfo, type ModelServer, type Addons } from "./api";
import { IconBatch, IconCompare, IconModels, IconMoon, IconRead, IconSettings, IconSun, IconUsage, IconAddon } from "./components/icons";
import { Batch } from "./views/Batch";
import { Compare } from "./views/Compare";
import { Models, PullDialog } from "./views/Models";
import { Welcome } from "./components/Welcome";
import { PackDialog } from "./components/PackDialog";
import { Read, type DocState } from "./views/Read";
import { Settings } from "./views/Settings";
import { Usage } from "./views/Usage";
import { AddonPage } from "./components/AddonPage";

export interface Settings { bin: string; home: string; port: number }
type View = "read" | "compare" | "batch" | "models" | "usage" | "settings" | `/${string}`;  // "/addons/...": a page an add-on brings

export interface Ctx {
  engines: EngineInfo[];
  models: ModelInfo[];
  /** The user's own OpenAI-compatible server (engine "server"), if it answers. */
  modelServer: ModelServer | null;
  addons: Addons;
  settings: Settings;
  server: "ok" | "wait" | "err";
  serverError: string | null;
  /** The Python bundled in the app, when this build has one (it runs Hibr unless Settings names another). */
  bundled: string | null;
  version: string | null;
  home: string | null;
  refresh: () => void;
  pull: (name: string) => void;
  /** Install an engine pack (opens the pack dialog). */
  pack: (name: string) => void;
  /** Open the first-launch setup again (Settings). */
  setup: () => void;
  /** Switch to another view (Read, Models, ...). */
  go: (view: View) => void;
  toast: (msg: string) => void;
  /** "light", "dark" or "system" (follow the computer). */
  theme: string;
  setTheme: (t: string) => void;
  saveSettings: (s: Settings) => void;
}

const loadSettings = (): Settings => ({ bin: "", home: "", port: 8765, ...JSON.parse(localStorage.getItem("hibr.settings") ?? "{}") });

/** The developer's GitHub profile, shown under the logo. */
const AUTHOR = "https://github.com/Alaa-Eldeen-Essam";

export default function App() {
  const [view, setView] = useState<View>(() => (location.hash.replace(/^#\/?/, "").split("?")[0] as View) || "read");
  const [opened, setOpened] = useState<Set<View>>(() => new Set([view]));
  if (!opened.has(view)) setOpened(new Set([...opened, view]));
  const [theme, setTheme] = useState(/[?&]theme=(light|dark)/.exec(location.hash)?.[1] ?? localStorage.getItem("hibr.theme") ?? "system");
  const [osDark, setOsDark] = useState(() => matchMedia("(prefers-color-scheme: dark)").matches);
  const shownTheme = theme === "system" ? (osDark ? "dark" : "light") : theme;
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [server, setServer] = useState<Ctx["server"]>("wait");
  const [serverError, setServerError] = useState<string | null>(null);
  const [bundled, setBundled] = useState<string | null>(null);
  const [welcome, setWelcome] = useState(false);
  const [update, setUpdate] = useState<UpdateInfo | null>(null);
  const [packing, setPacking] = useState<string | null>(null);
  const [autoPack, setAutoPack] = useState(false);  // the pack dialog starts installing at once (after a pull)
  const [afterPack, setAfterPack] = useState<string | null>(null);  // a model to pull once its pack is in
  const [packsDone, setPacksDone] = useState(0);
  const [setups, setSetups] = useState(0);  // bumps when setup ends, so the views start with its languages  // bumps after a pack install, so open views reload
  const [modelsLoaded, setModelsLoaded] = useState(false);
  const [version, setVersion] = useState<string | null>(null);
  const [home, setHome] = useState<string | null>(null);
  const [engines, setEngines] = useState<EngineInfo[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [modelServer, setModelServer] = useState<ModelServer | null>(null);
  const [addons, setAddons] = useState<Addons>({ pages: [], clean: [], fields: [] });
  const [pulling, setPulling] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [readDoc, setReadDoc] = useState<DocState>({ file: null, preview: null, result: null });
  const [cmpDoc, setCmpDoc] = useState<DocState>({ file: null, preview: null, result: null });

  useEffect(() => { document.documentElement.dataset.theme = shownTheme; }, [shownTheme]);
  useEffect(() => { localStorage.setItem("hibr.theme", theme); }, [theme]);
  useEffect(() => {
    const q = matchMedia("(prefers-color-scheme: dark)"), on = () => setOsDark(q.matches);
    q.addEventListener("change", on);
    return () => q.removeEventListener("change", on);
  }, []);
  useEffect(() => {
    if (view.startsWith("/")) return;  // an add-on's page: not kept in the address
    if (location.hash.replace(/^#\/?/, "").split("?")[0] !== view) location.hash = `/${view}`;
  }, [view]);

  // Once the engine runs: is a newer release out? (asks GitHub at most once a day; off in Settings)
  useEffect(() => { if (server === "ok") api.update().then(setUpdate).catch(() => {}); }, [server]);
  // First launch: the engine answers, no model is installed and setup was never shown (or skipped).
  useEffect(() => {
    if (server === "ok" && modelsLoaded && !models.length && !localStorage.getItem("hibr.welcomed")
        && !/sample=1/.test(location.hash)) setWelcome(true);
  }, [server, modelsLoaded, models.length]);
  const toast = useCallback((msg: string) => { setToastMsg(msg); setTimeout(() => setToastMsg(null), 2600); }, []);
  const refresh = useCallback(() => {
    api.addons().then(setAddons).catch(() => {});
    api.engines().then(setEngines).catch(() => {});
    api.models().then((m) => { setModels(m); setModelsLoaded(true); }).catch(() => {});
    api.modelServer().then(setModelServer).catch(() => setModelServer(null));
  }, []);
  // Ollama may start, or get a new model, while Hibr is open: look again when the window gets focus.
  useEffect(() => {
    if (server !== "ok") return;
    const again = () => api.modelServer().then(setModelServer).catch(() => setModelServer(null));
    window.addEventListener("focus", again);
    return () => window.removeEventListener("focus", again);
  }, [server]);

  // Start the engine (hibr serve) through the native shell, then wait until the API answers.
  const boot = useCallback(async (s: Settings) => {
    setServer("wait");
    setServerError(null);
    setPort(s.port);
    const defaults = await native<{ bin: string | null; bundled: string | null; home: string | null; start_hash: string | null }>("defaults");
    setBundled(defaults?.bundled ?? null);
    // A path set in Settings wins; else the Python inside the app (the native side picks it when bin is empty);
    // else a hibr command installed with pip.
    const info = await native<{ error: string | null }>("start_server", {
      bin: s.bin || (defaults?.bundled ? null : defaults?.bin) || null, home: s.home || defaults?.home || null, port: s.port });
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
    engines, models, modelServer, addons, settings, server, serverError, bundled, version, home, refresh, toast,
    theme, setTheme,
    pull: (name) => setPulling(name),
    setup: () => setWelcome(true),
    pack: (name) => { setAutoPack(true); setPacking(name); },  // the user asked for it: install at once
    go: setView,
    saveSettings: (s) => { localStorage.setItem("hibr.settings", JSON.stringify(s)); setSettings(s); boot(s); },
  };

  const nav: [View, string, () => React.ReactElement][] = [
    ["read", "Read", () => <IconRead />], ["compare", "Compare", () => <IconCompare />], ["batch", "Batch", () => <IconBatch />],
    ...addons.pages.map((p) => [p.path, p.title, () => <IconAddon />] as [View, string, () => React.ReactElement]),
    ["models", "Models", () => <IconModels />], ["usage", "Usage", () => <IconUsage />], ["settings", "Settings", () => <IconSettings />],
  ];

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><img src="/hibr-icon.svg" alt="" /><b>hibr</b><span>حبر</span></div>
        <a className="by" href={AUTHOR} title={AUTHOR}
           onClick={(e) => { e.preventDefault(); openLink(AUTHOR).catch(() => {}); }}>by Alaa Eldeen Essam</a>
        {nav.map(([id, label, icon]) => (
          <button key={id} className={`nav ${view === id ? "active" : ""}`} onClick={() => setView(id)}>{icon()} {label}</button>
        ))}
        <div className="grow" />
        {update?.newer && update.url && (
          <a className="update" href={update.url} title="See what is new and download it"
             onClick={(e) => { e.preventDefault(); openLink(update.url!).catch(() => {}); }}>
            <b>Update available</b><span>Hibr {update.latest} · see what's new</span></a>
        )}
        <button className="nav" onClick={() => setTheme(shownTheme === "dark" ? "light" : "dark")}>
          {shownTheme === "dark" ? <IconSun /> : <IconMoon />} {shownTheme === "dark" ? "Light theme" : "Dark theme"}
        </button>
        <div className="status" title={serverError ?? ""}>
          <span className={`dot ${server}`} />
          {server === "ok" ? <>Engine ready · {modelsLoaded ? `${models.length} models` : "finding models …"}</> : server === "wait" ? "Starting engine …" : "Engine not running"}
        </div>
      </aside>
      <main className="main">
        {server === "err" && view !== "settings" && (
          <div className="content" style={{ flex: "none", paddingBottom: 0 }}>
            <div className="banner err"><div className="grow">{serverError}</div><button className="btn" onClick={() => setView("settings")}>Open settings</button></div>
          </div>
        )}
        {/* These stay as they are while another page is open: a batch goes on, and choices and results are kept. */}
        {opened.has("read") && <div className="keep" hidden={view !== "read"}><Read key={`r${setups}`} ctx={ctx} active={view === "read"} doc={readDoc} setDoc={setReadDoc} /></div>}
        {opened.has("compare") && <div className="keep" hidden={view !== "compare"}><Compare key={`c${setups}`} ctx={ctx} active={view === "compare"} doc={cmpDoc} setDoc={setCmpDoc} /></div>}
        {opened.has("batch") && <div className="keep" hidden={view !== "batch"}><Batch key={`b${setups}`} ctx={ctx} active={view === "batch"} /></div>}
        {view === "models" && <Models ctx={ctx} />}
        {view === "usage" && <Usage ctx={ctx} />}
        {addons.pages.filter((p) => p.path === view).map((p) => <AddonPage key={p.path} title={p.title} path={p.path} theme={shownTheme} />)}
        {view === "settings" && <Settings ctx={ctx} />}
      </main>
      {pulling && <PullDialog name={pulling} onClose={() => setPulling(null)} onDone={refresh}
                              onPack={(p, then) => { setAutoPack(true); setAfterPack(then ?? null); setPacking(p); }} />}
      {packing && <PackDialog pack={packing} auto={autoPack} onClose={() => { setPacking(null); setAutoPack(false); }} onInstalled={async () => {
        // the pack has its own environment (HIBR_HOME/packs/<pack>): the running engine finds it, so just reload
        await refresh();
        setPacksDone((n) => n + 1);
        if (afterPack) { setPacking(null); setPulling(afterPack); setAfterPack(null); }  // now its files can be listed
      }} />}
      {welcome && <Welcome key={packsDone} toast={toast} onPack={(name) => setPacking(name)} onDone={(goTo) => {
        localStorage.setItem("hibr.welcomed", "1"); setWelcome(false); setSetups((n) => n + 1); refresh(); if (goTo) setView(goTo);
      }} />}
      {toastMsg && <div className="toast">{toastMsg}</div>}
    </div>
  );
}
