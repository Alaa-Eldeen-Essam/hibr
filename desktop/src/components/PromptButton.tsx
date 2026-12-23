import { fitPop } from "./fitPop";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type EngineInfo } from "../api";

/** "Prompt" button for engines that read with a prompt: shows the default, lets the user edit and save their own. */
export function PromptButton({ engine, engines, toast }: { engine: string; engines: EngineInfo[]; toast: (m: string) => void }) {
  const info = engines.find((e) => e.name === engine.split(":")[0]);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [def, setDef] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => setOpen(false), [engine]);  // never show one model's prompt under another
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  if (!info || info.prompt === null || engine === "auto") return null;

  async function show() {
    if (open) { setOpen(false); return; }
    try {
      const p = await api.prompt(engine);
      setDef(p.default); setSaved(p.saved); setText(p.prompt); setOpen(true);
    } catch (e) { toast((e as ApiError).message); }
  }
  async function save(value: string | null) {
    try {
      const p = await api.setPrompt(engine, value);
      setSaved(p.saved); setText(p.prompt);
      toast(value ? `Saved your prompt for ${p.engine}` : `${p.engine} uses its default prompt again`);
    } catch (e) { toast((e as ApiError).message); }
  }

  return (
    <div className="pop-wrap" ref={ref}>
      <button className="btn" onClick={show} title="The instruction this model reads the page with">
        Prompt{saved ? " ·  yours" : ""}
      </button>
      {open && (
        <div className="pop prompt-pop" ref={fitPop}>
          <textarea className="input" rows={7} value={text} onChange={(e) => setText(e.target.value)}
                    placeholder="(none: the model reads the image alone)" />
          <div className="hint" style={{ padding: "6px 2px" }}>
            {info.cloud
              ? "Say what you want in your own words. Hibr adds the part that asks for each line's place on the page, so you keep the boxes."
              : "The default comes from the model's makers. Saved prompts apply in the app, the CLI and the API."}
          </div>
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <button className="btn" disabled={!saved && text === def} onClick={() => save(null)}>Use default</button>
            <button className="btn primary" disabled={text === (saved ?? def)} onClick={() => save(text)}>Save</button>
          </div>
        </div>
      )}
    </div>
  );
}
