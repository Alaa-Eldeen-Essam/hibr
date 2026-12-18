import type { EngineInfo, ModelInfo, ModelServer } from "../api";

// Engine variant -> the model package it needs (shown only when that package is pulled).
const VARIANTS: Record<string, [string, (pulled: Set<string>) => boolean][]> = {
  nuqta: [["nuqta:0.8b-q8", (p) => p.has("nuqta:0.8b-q8")], ["nuqta:4b", (p) => p.has("nuqta:4b")]],
  surya: [["surya:2.5-f16", (p) => p.has("surya:2.5-f16")]],
  paddle: [["paddle:server", (p) => p.has("paddle-server")], ["paddle:fix", (p) => p.has("paddle-fix")],
           ["paddle:v3", (p) => [...p].some((n) => n.startsWith("paddle-v3:"))]],
  // Cloud models: nothing to pull, so always listed. Any other model works from the CLI/API as gemini:<model>.
  gemini: [["gemini:gemini-3-flash-preview", () => true], ["gemini:gemini-4-hydrogen", () => true]],
  mistral: [["mistral:mistral-medium-latest", () => true], ["mistral:mistral-small-latest", () => true],
            ["mistral:ministral-8b-latest", () => true]],
  claude: [["claude:claude-sonnet-5-5", () => true], ["claude:claude-haiku-5-5", () => true]],
  openai: [["openai:gpt-6.3-astra", () => true], ["openai:gpt-6-luna", () => true]],
  openrouter: [["openrouter:x-ai/grok-4.7", () => true], ["openrouter:qwen/qwen4-max", () => true],
               ["openrouter:google/gemini-4-neon", () => true]],
};
// `server` needs a model name, so it is listed once per model the user's server has (server:<model>).
const HIDDEN = new Set(["server"]);

/** Engines whose Python package is installed, plus any extra model sizes that are pulled. */
export function engineOptions(engines: EngineInfo[], models: ModelInfo[], modelServer?: ModelServer | null) {
  const pulled = new Set(models.map((m) => m.name));
  const out: { value: string; label: string }[] = [{ value: "auto", label: "Auto · best for the languages" }];
  for (const e of engines.filter((e) => e.installed && !HIDDEN.has(e.name))) {
    out.push({ value: e.name, label: e.cloud ? `${e.name} · cloud (uploads the page)` : e.name });
    for (const [v, ok] of VARIANTS[e.name] ?? [])
      if (ok(pulled)) out.push({ value: v, label: e.cloud ? `${v} · cloud` : v });
  }
  if (modelServer?.reachable)
    for (const m of modelServer.models) out.push({ value: `server:${m}`, label: `server:${m} · your server` });
  return out;
}

export function EngineSelect({ value, onChange, engines, models, modelServer }: {
  value: string; onChange: (v: string) => void; engines: EngineInfo[]; models: ModelInfo[]; modelServer?: ModelServer | null;
}) {
  return (
    <select className="select" value={value} onChange={(e) => onChange(e.target.value)} title="OCR engine">
      {engineOptions(engines, models, modelServer).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}
