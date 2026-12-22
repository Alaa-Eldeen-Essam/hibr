import { useState } from "react";
import { api, ApiError, formatBytes, type SetupOption, type SetupInfo } from "../api";
import { LangPicker } from "./LangPicker";
import { langName, saveLangs, savedLangs } from "../languages";
import { IconSave, IconX } from "./icons";

const CLOUD = [
  { id: "ocr-space", label: "OCR.space (free key, 500 pages a day)" },
  { id: "gemini", label: "Google Gemini" },
  { id: "openrouter", label: "OpenRouter (hundreds of models)" },
  { id: "openai", label: "OpenAI" },
  { id: "claude", label: "Anthropic Claude" },
  { id: "mistral", label: "Mistral" },
  { id: "groq", label: "Groq" },
  { id: "google-vision", label: "Google Cloud Vision" },
];

const total = (o: SetupOption) => o.downloads.reduce((a, d) => a + (d.bytes ?? 0), 0);

/**
 * First launch: which languages, what this computer has, and the engines that suit them, ranked. Nothing is
 * downloaded until the user ticks a model and clicks Download; Skip (or a cloud key) works too.
 */
export function Welcome({ onDone, toast, onPack }: { onDone: (goTo?: "read" | "settings") => void; toast: (m: string) => void; onPack: (name: string) => void }) {
  const [step, setStep] = useState<"langs" | "pick" | "pulling" | "done">("langs");
  const [langs, setLangs] = useState<string[]>(savedLangs);
  const [info, setInfo] = useState<SetupInfo | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [got, setGot] = useState<Record<string, number>>({});
  const [provider, setProvider] = useState("ocr-space");
  const [key, setKey] = useState("");

  async function next() {
    saveLangs(langs);  // Read, Compare and Batch start with these
    setError(null); setInfo(null); setStep("pick");
    try {
      const i = await api.setup(langs);
      setInfo(i);
      const first = i.options.find((o) => !o.pip && !o.system);
      setChosen(first ? [first.engine] : []);
    } catch (e) { setError((e as ApiError).message); }
  }

  const picked = info?.options.filter((o) => chosen.includes(o.engine)) ?? [];
  const files = [...new Set(picked.flatMap((o) => o.models))];  // llama.cpp is shared: fetch it once
  const sizeOf = (name: string) => info?.options.flatMap((o) => o.downloads).find((d) => d.name === name)?.bytes ?? 0;
  const bytes = files.reduce((a, f) => a + sizeOf(f), 0);
  const done = Object.values(got).reduce((a, b) => a + b, 0);

  async function download() {
    setStep("pulling"); setError(null);
    try {
      for (const name of files) {
        let failed: string | null = null;
        await api.pull(name, (e) => {
          if (e.status === "error") failed = e.error ?? "download failed";
          else if (e.file) setGot((g) => ({ ...g, [`${name}/${e.file}`]: e.completed ?? 0 }));
        });
        if (failed) throw new ApiError(0, `${name}: ${failed}`);
      }
      setStep("done");
    } catch (e) { setError((e as ApiError).message); setStep("pick"); }
  }

  async function saveKey() {
    try {
      await api.setKey(provider, key.trim());
      setKey("");
      toast(`Key saved. Pick ${provider} in Read; choose its model in Settings.`);
      onDone("read");
    } catch (e) { toast((e as ApiError).message); }
  }

  const gpu = info?.gpu;
  return (
    <div className="scrim">
      <div className="modal welcome">
        <div className="modal-head">
          <div style={{ display: "flex", alignItems: "center" }}>
            <h3 style={{ flex: 1 }}>{step === "done" ? "Hibr is ready" : "Welcome to Hibr"}</h3>
            {step !== "pulling" && <button className="btn ghost" title="Skip setup" onClick={() => onDone()}><IconX /></button>}
          </div>
          <div className="hint">
            {step === "langs" && "Hibr reads documents with OCR engines on this computer, or in the cloud with your own key. Which languages are your documents in?"}
            {step === "pick" && "These read your languages. Nothing downloads until you click Download."}
            {step === "pulling" && "Downloading. You can keep this window open; the files are checked after download."}
            {step === "done" && "Drop a document in Read to try it. You can get more engines any time in Models."}
          </div>
        </div>

        <div className="modal-body">
          {error && <div className="banner err">{error}</div>}

          {step === "langs" && (
            <div style={{ padding: "6px 0 120px" }}>
              <LangPicker value={langs} onChange={setLangs} placeholder="Choose languages" />
              <p className="hint">Pick every language that appears in your documents (for example French + English).</p>
            </div>
          )}

          {step === "pick" && !info && !error && <div className="skeleton" />}
          {step === "pick" && info && (
            <>
              <p className="hint" style={{ marginTop: 0 }}>
                {gpu?.kind === "nvidia" ? `Found ${gpu.name}${gpu.memory_mb ? `, ${Math.round(gpu.memory_mb / 1024)} GB` : ""}: the AI models run fast here.`
                  : gpu?.kind === "apple" ? "Apple silicon: the AI models run on its GPU."
                  : "No GPU found: everything still works; the AI models are slower on the processor."}
              </p>
              {info.options.map((o) => {
                const blocked = !!o.pip || !!o.system;
                const on = chosen.includes(o.engine);
                return (
                  <label key={o.engine} className={`setup-opt ${blocked ? "blocked" : ""} ${on ? "on" : ""}`}>
                    <input type="checkbox" disabled={blocked} checked={on}
                           onChange={() => setChosen(on ? chosen.filter((c) => c !== o.engine) : [...chosen, o.engine])} />
                    <div className="grow">
                      <div><b>{o.engine}</b> <span className="hint">· {o.reason}</span></div>
                      <div className="hint">
                        {o.ready ? "Ready to use, nothing to download" : blocked
                          ? (o.pip ? "Needs its engine pack first" : `Needs ${o.system}`)
                          : `Download ${formatBytes(total(o))}`} · {o.hardware} · {o.licence}
                      </div>
                    </div>
                    {o.pip && <button className="btn" onClick={(e) => { e.preventDefault(); onPack(o.pip!); }}>Get engine pack</button>}
                  </label>
                );
              })}
              {!info.options.length && <div className="banner info">No local engine reads {langs.map(langName).join(" + ")} yet. A cloud engine can.</div>}

              <div className="setup-cloud">
                <div><b>Or use a cloud engine</b> <span className="hint">· pages are uploaded to that company; it may cost money</span></div>
                <div style={{ display: "flex", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                  <select className="input" value={provider} onChange={(e) => setProvider(e.target.value)}>
                    {CLOUD.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                  </select>
                  <input className="input" type="password" placeholder="Paste your API key" style={{ flex: 1, minWidth: 200 }}
                         value={key} onChange={(e) => setKey(e.target.value)} />
                  <button className="btn" disabled={!key.trim()} onClick={saveKey}>Save key</button>
                </div>
              </div>
            </>
          )}

          {step === "pulling" && (
            <div style={{ padding: "12px 0" }}>
              {files.map((f) => <div key={f} className="plan-row"><span><code>{f}</code></span><span className="hint">{formatBytes(sizeOf(f))}</span></div>)}
              <div className="bar" style={{ marginTop: 12 }}><i style={{ width: `${bytes ? Math.min(100, (100 * done) / bytes) : 100}%` }} /></div>
              <p className="hint">{formatBytes(done)} of {formatBytes(bytes)}</p>
            </div>
          )}

          {step === "done" && <p>Installed: {picked.map((o) => o.engine).join(", ")}. "auto" uses it for {langs.map(langName).join(" + ")}.</p>}
        </div>

        <div className="modal-foot">
          {step === "langs" && <><button className="btn ghost" onClick={() => onDone()}>Skip</button>
            <button className="btn primary" disabled={!langs.length} onClick={next}>Next</button></>}
          {step === "pick" && <><button className="btn ghost" onClick={() => setStep("langs")}>Back</button>
            <span className="hint">{files.length ? `${formatBytes(bytes)} to download` : "Nothing chosen"}</span>
            <button className="btn primary" disabled={!files.length && !picked.length} onClick={() => (files.length ? download() : onDone("read"))}>
              <IconSave /> {files.length ? "Download" : "Done"}
            </button></>}
          {step === "pulling" && <button className="btn" disabled><span className="spin" /> Downloading …</button>}
          {step === "done" && <button className="btn primary" onClick={() => onDone("read")}>Start reading</button>}
        </div>
      </div>
    </div>
  );
}
