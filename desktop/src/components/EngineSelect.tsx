import type { EngineInfo, ModelInfo, ModelServer } from "../api";

// Engine variant -> the model package it needs (shown only when that package is pulled).
const VARIANTS: Record<string, [string, (pulled: Set<string>) => boolean][]> = {
  nuqta: [["nuqta:0.8b-q8", (p) => p.has("nuqta:0.8b-q8")], ["nuqta:4b", (p) => p.has("nuqta:4b")]],
  surya: [["surya:2.5-f16", (p) => p.has("surya:2.5-f16")]],
  paddle: [["paddle:server", (p) => p.has("paddle-server")], ["paddle:fix", (p) => p.has("paddle-fix")],
           ["paddle:v3", (p) => [...p].some((n) => n.startsWith("paddle-v3:"))]],
  "minicpm-ocr": [["minicpm-ocr:q8", (p) => p.has("minicpm-ocr:q8")]],
  "typhoon-ocr": [["typhoon-ocr:q8", (p) => p.has("typhoon-ocr:q8")]],
};
// `server` and `hf` need a model name: they are listed once per model (server:<model>, hf:<org>/<repo>).
const HIDDEN = new Set(["server", "hf"]);
// Engines that read without a downloaded model (their models ship inside their package).
const NO_MODEL = new Set(["rapidocr"]);

/** Note on engines whose Python package is not installed (the model may already be on disk). */
export const PACK_MISSING = "engine pack not installed";

export type EngineGroup = "ready" | "cloud" | "download";
export interface EngineOption { value: string; label: string; group: EngineGroup; note?: string }

/** Is this engine's model on disk (or does it need none)? */
export function engineReady(name: string, e: EngineInfo | undefined, models: ModelInfo[]) {
  if (!e?.installed) return false;
  if (e.cloud || NO_MODEL.has(name)) return true;
  return models.some((m) => m.engine === name);
}

/**
 * Every engine the user can pick, in three groups: ready on this computer (model downloaded, or none needed; also each
 * pulled hf: model and each model of the user's own server), cloud engines with a key, and engines that still need
 * a download (their model, or their engine pack: the Python package that runs them).
 */
export function engineOptions(engines: EngineInfo[], models: ModelInfo[], modelServer?: ModelServer | null): EngineOption[] {
  const pulled = new Set(models.map((m) => m.name));
  const out: EngineOption[] = [{ value: "auto", label: "Auto · best for the languages", group: "ready" }];
  for (const e of engines.filter((e) => !HIDDEN.has(e.name) && (e.installed || !e.cloud))) {
    if (!e.installed) {  // its Python package (engine pack) is missing: listed, so the user can see what to get
      const model = NO_MODEL.has(e.name) || models.some((m) => m.engine === e.name);
      out.push({ value: e.name, label: e.name, group: "download", note: model ? PACK_MISSING : `${PACK_MISSING}, no model` });
      continue;
    }
    if (e.cloud) {
      out.push({ value: e.name, label: `${e.name} · cloud`, group: "cloud", note: "uploads the page" });
      continue;
    }
    const ready = engineReady(e.name, e, models);
    out.push({ value: e.name, label: e.name, group: ready ? "ready" : "download", note: ready ? undefined : "model not downloaded" });
    for (const [v, ok] of VARIANTS[e.name] ?? []) if (ok(pulled)) out.push({ value: v, label: v, group: "ready" });
  }
  for (const m of models.filter((m) => m.name.startsWith("hf:")))
    out.push({ value: m.name, label: m.name, group: "ready", note: "Hugging Face model" });
  if (modelServer?.reachable)
    for (const m of modelServer.models)  // text-only models can't read a page: Settings lists them, the menus don't
      if (modelServer.vision?.[m] !== false) out.push({ value: `server:${m}`, label: `server:${m}`, group: "ready", note: "your server" });
  return out;
}

export const GROUP_LABEL: Record<EngineGroup, string> = {
  ready: "Ready on this computer", cloud: "Cloud (your key; uploads the page)", download: "Needs a download first",
};

export function EngineSelect({ value, onChange, engines, models, modelServer, onPack }: {
  value: string; onChange: (v: string) => void; engines: EngineInfo[]; models: ModelInfo[]; modelServer?: ModelServer | null;
  /** Install an engine pack: called when the user picks an engine whose model is here but whose pack is not. */
  onPack?: (pack: string) => void;
}) {
  const options = engineOptions(engines, models, modelServer);
  function pick(v: string) {
    onChange(v);
    if (options.find((o) => o.value === v)?.note === PACK_MISSING) onPack?.(v.split(":")[0].split("-")[0]);
  }
  return (
    <select className="select" value={value} onChange={(e) => pick(e.target.value)} title="OCR engine">
      {(["ready", "cloud", "download"] as const).map((g) => {
        const items = options.filter((o) => o.group === g);
        return items.length ? (
          <optgroup key={g} label={GROUP_LABEL[g]}>
            {items.map((o) => <option key={o.value} value={o.value}>{o.label}{o.note && g !== "cloud" ? ` · ${o.note}` : ""}</option>)}
          </optgroup>
        ) : null;
      })}
    </select>
  );
}
