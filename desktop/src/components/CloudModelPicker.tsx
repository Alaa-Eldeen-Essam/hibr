import { useEffect, useRef, useState } from "react";
import { api, ApiError, type CloudModels } from "../api";
import { IconChevron } from "./icons";

const PROVIDERS = ["gemini", "mistral", "claude", "openai", "openrouter", "groq"];
// Models that cannot read a page (speech, embeddings, image or video generation, agents): listed last.
const NOT_OCR = /(tts|speech|embed|imagen|veo|lyria|antigravity|deep-research|whisper|transcri|moderation|dall-e|sora|audio|realtime|guard)/i;

/**
 * The model a cloud provider uses. A searchable list in the app's own style: the provider's models (from its own
 * model list), Hibr's default and the current choice first; or type any name and press Enter.
 */
export function CloudModelPicker({ provider, keySet, toast }: { provider: string; keySet: boolean; toast: (m: string) => void }) {
  const [info, setInfo] = useState<CloudModels | null>(null);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const listed = provider === "openrouter" || keySet;  // OpenRouter's list is public

  useEffect(() => {
    if (!PROVIDERS.includes(provider)) return;
    setLoading(listed);
    api.cloudModels(provider).then(setInfo).catch(() => setInfo(null)).finally(() => setLoading(false));
  }, [provider, keySet]);

  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  if (!PROVIDERS.includes(provider) || !info) return null;

  async function use(model: string | null) {
    try {
      const r = await api.setCloudModel(provider, model);
      setInfo({ ...info!, saved: r.saved, model: r.model });
      setOpen(false); setQ("");
      toast(`${provider} now uses ${r.model}`);
    } catch (e) { toast((e as ApiError).message); }
  }

  const query = q.trim().toLowerCase();
  const pinned = [info.model, info.default].filter((v, i, a) => a.indexOf(v) === i);
  const rows = [
    ...pinned.map((id) => info.models.find((m) => m.id === id) ?? { id, name: id, vision: null }),
    ...info.models.filter((m) => !pinned.includes(m.id) && !NOT_OCR.test(m.id)),
    ...info.models.filter((m) => !pinned.includes(m.id) && NOT_OCR.test(m.id)),
  ].filter((m) => !query || m.id.toLowerCase().includes(query) || m.name.toLowerCase().includes(query));
  const typed = q.trim() && !info.models.some((m) => m.id === q.trim()) ? q.trim() : null;

  return (
    <div className="model-pick" ref={ref}>
      <span className="hint" style={{ minWidth: 48 }}>Model</span>
      <div className="pop-wrap" style={{ flex: 1 }}>
        <button className="btn model-btn" onClick={() => setOpen(!open)} title="The model this provider reads with">
          <span className="model-id">{info.model}</span>
          {!info.saved && <span className="hint">Hibr's default</span>}
          <IconChevron />
        </button>
        {open && (
          <div className="pop model-pop">
            <input className="input" autoFocus placeholder="Search, or type any model name and press Enter" value={q}
                   onChange={(e) => setQ(e.target.value)}
                   onKeyDown={(e) => { if (e.key === "Enter" && q.trim()) use(rows[0]?.id ?? q.trim()); }} />
            {rows.map((m) => (
              <div key={m.id} className={`lang-row ${m.id === info.model ? "on" : ""}`} onClick={() => use(m.id === info.default ? null : m.id)}>
                <div className="model-row">
                  <span className="model-name">{m.name !== m.id ? m.name : m.id}</span>
                  <code className="model-sub">{m.id}</code>
                </div>
                {m.id === info.model && <span className="tag">in use</span>}
                {m.id === info.default && <span className="tag">default</span>}
              </div>
            ))}
            {typed && (
              <div className="lang-row" onClick={() => use(typed)}>
                <div className="model-row"><span className="model-name">Use “{typed}”</span>
                  <span className="model-sub">a model name that is not in the list</span></div>
              </div>
            )}
            <div className="hint" style={{ padding: "8px 10px 2px" }}>
              {loading ? "Loading the model list …"
                : info.error ? `${info.error}. You can still type a model name.`
                : `${info.models.length} models from ${provider}'s list${info.models.some((m) => m.vision === null) ? " (it does not say which read images)" : " that read images"}.`}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
