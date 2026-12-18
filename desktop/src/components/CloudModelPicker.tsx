import { useEffect, useState } from "react";
import { api, ApiError, type CloudModels } from "../api";

const PROVIDERS = ["gemini", "mistral", "claude", "openai", "openrouter", "groq"];

/** The model a cloud provider uses: suggestions from the provider's own list, or any name typed in. */
export function CloudModelPicker({ provider, keySet, toast }: { provider: string; keySet: boolean; toast: (m: string) => void }) {
  const [info, setInfo] = useState<CloudModels | null>(null);
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(false);
  const listed = provider === "openrouter" || keySet;  // OpenRouter's list is public

  useEffect(() => {
    if (!PROVIDERS.includes(provider)) return;
    setLoading(listed);
    api.cloudModels(provider).then((i) => { setInfo(i); setText(i.saved ?? ""); })
      .catch(() => setInfo(null)).finally(() => setLoading(false));
  }, [provider, keySet]);

  if (!PROVIDERS.includes(provider) || !info) return null;
  const changed = text.trim() !== (info.saved ?? "");

  async function save(model: string | null) {
    try {
      const r = await api.setCloudModel(provider, model);
      setInfo({ ...info!, saved: r.saved, model: r.model });
      setText(r.saved ?? "");
      toast(`${provider} now uses ${r.model}`);
    } catch (e) { toast((e as ApiError).message); }
  }

  return (
    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 6 }}>
      <span className="hint" style={{ minWidth: 48 }}>Model</span>
      <input className="input" list={`models-${provider}`} style={{ flex: 1, minWidth: 220 }} value={text}
             placeholder={`${info.default} (Hibr's default)`} onChange={(e) => setText(e.target.value)} />
      <datalist id={`models-${provider}`}>
        {info.models.map((m) => <option key={m.id} value={m.id}>{m.name !== m.id ? m.name : ""}</option>)}
      </datalist>
      <button className="btn" disabled={!changed || !text.trim()} onClick={() => save(text)}>Use</button>
      {info.saved && <button className="btn ghost" onClick={() => save(null)}>Default</button>}
      <span className="hint" style={{ flexBasis: "100%" }}>
        {loading ? "Loading the model list …"
          : info.error ? `${info.error}. You can still type a model name.`
          : `${info.models.length} models from ${provider}'s list${info.models.some((m) => m.vision === null) ? " (it does not say which read images)" : " that read images"}; or type any name. In use: ${info.model}`}
      </span>
    </div>
  );
}
