// Client for Hibr's local REST API (hibr serve) plus the few native calls the Tauri shell offers.

export type BBox = [number, number, number, number];
export interface Line { text: string; bbox: BBox | null; confidence: number | null; label: string | null; edited?: boolean }
export interface Page { index: number; width: number; height: number; lines: Line[]; seconds: number; raw?: unknown; cached?: boolean; fallback?: string | null }
export interface FieldValue { value: string | null; page: number | null; box: BBox | null; found: boolean | null; problem: string | null; /** machine form, when a template gives one */ normal: string | null }
export interface FieldsResult { engine: string; values: Record<string, string | null>; fields: Record<string, FieldValue>; note: string | null; /** set by the app */ pageCount: number }
export interface FieldComparison { engines: string[]; errors: Record<string, string>;
  rows: { name: string; verdict: "number" | "missing" | "text" | "same"; values: Record<string, FieldValue> }[] }
/** Corrected lines kept as training data. */
export interface Corrections { enabled: boolean; count: number; folder: string }
export interface UsageRow { engine: string; model: string | null; cloud: boolean; pages: number; cached: number; fields: number; failed: number; seconds: number | null; input_tokens: number; output_tokens: number; cost: number | null; unpriced: number }
export interface UsageSummary { month: string | null; start: string; end: string; spent_this_month: number; months: string[]; limit: number | null; spent: number; unpriced: number; pages: number; cached: number; engines: UsageRow[]; enabled: boolean;
  by: "hour" | "day" | "month"; bars: UsageBar[]; saved_seconds: number; saved_cost: number; insights: { kind: string; text: string }[] }
export interface UsageBar { /** start of the hour, day or month, local time */ t: string; pages: number; cached: number }
export interface WatchState { running: boolean; folder?: string; out?: string; engine?: string; files: { name: string; error: string | null; time: number; saved: string | null }[] }
export interface Choice { name: string; label: string; hint: string | null }
/** What installed add-ons bring. `clean` always holds Hibr's own "basic" too. */
export interface Addons { pages: { title: string; path: string; addon: string }[]; clean: Choice[]; fields: (Choice & { fields: string[] })[] }
export const addonUrl = (path: string) => base + path;
export interface CacheStats { entries: number; bytes: number; folder: string; enabled: boolean }
export interface OcrResult { engine: string; languages: string[]; pages: Page[]; text: string; markdown: string; seconds: number; auto_reason?: string | null }
export interface EngineInfo { name: string; installed: boolean; description: string; licence: string; languages: string[] | "many"; layout: boolean; cloud: boolean; prompt: string | null }
export interface SetupOption {
  engine: string; reason: string; models: string[]; pip: string | null; system: string | null; hardware: string;
  licence: string; ready: boolean; downloads: { name: string; bytes: number | null }[];
}
export interface SetupInfo { gpu: { kind: "nvidia" | "apple" | null; name: string | null; memory_mb: number | null }; options: SetupOption[] }
export interface UpdateInfo { enabled: boolean; current: string; latest: string | null; url: string | null; newer: boolean; checked: number | null }
export interface PackStatus { pack: string; what: string; installed: boolean }
export interface PackPlan {
  pack: string; what: string; requirements: string[]; bundled: boolean; command: string; installed: boolean;
  packages: { name: string; version: string; bytes: number | null }[]; download_bytes: number | null; error?: string;
}
export interface CloudModels {
  provider: string; default: string; saved: string | null; model: string; error: string | null;
  models: { id: string; name: string; vision: boolean | null }[];
}
export interface PromptInfo { engine: string; default: string; saved: string | null; prompt: string }
export interface ModelServer {
  url: string; source: string; reachable: boolean; models: string[]; error: string | null; key_set: boolean;
  /** True when the server is Ollama: Hibr can then tell which models read images and pull new ones. */
  ollama?: boolean;
  /** Per model: true when it reads images, false when text only (Ollama only; missing = unknown). */
  vision?: Record<string, boolean>;
}
export interface ServerSuggestion { model: string; note: string }
export interface KeyStatus { provider: string; name: string; set: boolean; masked: string | null; source: string | null; get_key_url: string }
export interface ModelInfo { name: string; engine: string; size: number; licence: string }
export interface CatalogItem {
  name: string; description: string; size: string; licence: string;
  /** Language codes it reads, a short text when it detects the language itself, or null for helpers. */
  langs: string[] | string | null;
  /** The name needs languages: "one" (paddle:ar) or "many" joined with `join` (easyocr:ar,en). */
  pick: "one" | "many" | null; join: string;
  boxes: boolean; layout: boolean; hardware: string; note: string;
}
export interface PlanFile { file: string; size: number | null; installed: boolean; source: string }
export interface PullPlan { name: string; description: string; licence: string; installed: boolean; download_bytes: number; files: PlanFile[];
  /** The engine pack this model's engine still needs: Pull installs it right after the model. */
  pack?: string | null;
  /** The pack must be installed before the model's files can be listed (paddle, easyocr). */
  pack_first?: boolean }
export interface PreviewPage { /** Which page of the document, counted from 0. */ index: number; width: number; height: number; ocr_width: number; ocr_height: number; png: string }
export interface Preview { /** Set by the app: these pages were cleaned up. */ clean?: string; page_count: number; pages: PreviewPage[] }
export interface CompareRow { engine: string; text?: string; seconds?: number; error?: string; pages?: Page[] }
export interface PullEvent { status: string; file?: string; completed?: number | null; total?: number | null; error?: string; name?: string; size?: number }

export interface Recommendation {
  engine: string; reason: string; models: string[]; pip: string | null; system: string | null;
  hardware: string; licence: string; downloads: { name: string; bytes: number | null }[]; error?: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public info: Record<string, unknown> = {}) { super(message); }
  /** "auto" found no installed engine: the languages to recommend a download for. */
  get noEngine(): string[] | null {
    return this.status === 424 && this.info.no_engine ? (this.info.langs as string[]) : null;
  }
  /** "hibr pull nuqta" -> "nuqta" when the server says a model is missing. */
  get missingModel(): string | null {
    const m = this.status === 424 ? /hibr pull (\S+)/.exec(this.message) : null;
    return m ? m[1] : null;
  }
}

let base = "http://127.0.0.1:8765";
export const setPort = (port: number) => { base = `http://127.0.0.1:${port}`; };

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(base + path, init);
  } catch {
    throw new ApiError(0, "The Hibr engine is not running.");
  }
  if (!r.ok) {
    let detail: unknown = r.statusText;
    try { detail = (await r.json()).detail ?? detail; } catch { /* not JSON */ }
    if (detail && typeof detail === "object" && "message" in detail)
      throw new ApiError(r.status, String((detail as { message: unknown }).message), detail as Record<string, unknown>);
    throw new ApiError(r.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  const type = r.headers.get("content-type") ?? "";
  return (type.includes("json") ? r.json() : r.blob()) as Promise<T>;
}

function form(file: Blob, name: string, fields: Record<string, string | boolean | undefined>) {
  const f = new FormData();
  f.append("file", file, name);
  for (const [k, v] of Object.entries(fields)) if (v !== undefined) f.append(k, String(v));
  return f;
}

export const api = {
  version: () => call<{ version: string; home: string }>("/api/version"),
  engines: () => call<EngineInfo[]>("/api/engines"),
  models: () => call<ModelInfo[]>("/api/models"),
  catalog: () => call<CatalogItem[]>("/api/catalog"),
  update: () => call<UpdateInfo>("/api/update"),
  setUpdateCheck: (enabled: boolean) => call<UpdateInfo>("/api/update", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }) }),
  packs: () => call<{ bundled: boolean; packs: PackStatus[] }>("/api/packs"),
  packPlan: (pack: string) => call<PackPlan>(`/api/packs/plan?pack=${pack}`),
  /** Streams pip's progress: {status: "line", line} ... then {status: "success" | "error"}. */
  async installPack(pack: string, onEvent: (e: { status: string; line?: string; error?: string }) => void) {
    const r = await fetch(base + "/api/packs/install", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pack }) });
    if (!r.ok || !r.body) throw new ApiError(r.status, (await r.json().catch(() => ({}))).detail ?? "install failed");
    const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (line) onEvent(JSON.parse(line)); }
    }
  },
  setup: (langs: string[]) => call<SetupInfo>(`/api/setup?langs=${encodeURIComponent(langs.join(","))}`),
  cloudModels: (provider: string) => call<CloudModels>(`/api/cloud-models?provider=${provider}`),
  setCloudModel: (provider: string, model: string | null) => call<{ provider: string; saved: string | null; model: string }>(`/api/cloud-models?provider=${provider}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model }) }),
  prompt: (engine: string) => call<PromptInfo>(`/api/prompts?engine=${encodeURIComponent(engine)}`),
  setPrompt: (engine: string, prompt: string | null) => call<PromptInfo>(`/api/prompts?engine=${encodeURIComponent(engine)}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt }) }),
  recommend: (langs: string[]) => call<Recommendation>(`/api/recommend?langs=${encodeURIComponent(langs.join(","))}`),
  keys: () => call<KeyStatus[]>("/api/keys"),
  setKey: (provider: string, key: string) => call<{ masked: string }>(`/api/keys/${provider}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key }) }),
  modelServer: () => call<ModelServer>("/api/server"),
  setModelServer: (url: string | null) => call<ModelServer>("/api/server", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) }),
  usage: (start: string, end: string) => call<UsageSummary>(`/api/usage?${new URLSearchParams({ start, end })}`),
  setCloudLimit: (usd: number | null) => call<UsageSummary>("/api/usage/limit", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ usd }) }),
  setPrice: (name: string, price: { input?: number; output?: number; page?: number }) => call<unknown>("/api/usage/price", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, ...price }) }),
  clearUsage: () => call<{ months: number }>("/api/usage", { method: "DELETE" }),
  watch: () => call<WatchState>("/api/watch"),
  startWatch: (o: { folder: string; engine: string; langs: string; format: string }) => call<WatchState>("/api/watch", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }),
  stopWatch: () => call<WatchState>("/api/watch", { method: "DELETE" }),
  addons: () => call<Addons>("/api/addons"),
  corrections: () => call<Corrections>("/api/corrections"),
  keepCorrections: (enabled: boolean) => call<Corrections>("/api/corrections", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }) }),
  addCorrection: (file: Blob, name: string, o: { page: number; box: BBox; text: string; was: string; engine: string; langs: string; clean?: string }) =>
    call<Corrections>("/api/corrections", { method: "POST", body: form(file, name, { ...o, page: String(o.page), box: o.box.join(",") }) }),
  exportCorrections: () => call<Blob>("/api/corrections/export"),
  clearCorrections: () => call<{ removed: number }>("/api/corrections", { method: "DELETE" }),
  /** The same named fields from several engines, disagreements first. */
  compareFields: (file: Blob, name: string, o: { fields: string[]; engines: string[]; langs: string; page: number }) =>
    call<FieldComparison>("/api/fields/compare", { method: "POST", body: form(file, name, {
      fields: JSON.stringify(o.fields), engines: o.engines.join(","), langs: o.langs, pages: String(o.page + 1) }) }),
  cacheStats: () => call<CacheStats>("/api/cache"),
  clearCache: () => call<{ removed: number }>("/api/cache", { method: "DELETE" }),
  serverSuggestions: () => call<ServerSuggestion[]>("/api/server/suggestions"),
  removeKey: (provider: string) => call<{ removed: boolean }>(`/api/keys/${provider}`, { method: "DELETE" }),
  plan: (name: string) => call<PullPlan>(`/api/pull/plan?name=${encodeURIComponent(name)}`),
  remove: (name: string) => call<{ status: string }>(`/api/models/${encodeURIComponent(name)}`, { method: "DELETE" }),
  /** Page images; with clean, the pages as the clean-up leaves them (that is where the boxes are). */
  preview: async (file: Blob, name: string, clean = "", pages?: number[]): Promise<Preview> =>
    ({ ...await call<Preview>("/api/preview", { method: "POST", body: form(file, name, {
      clean: clean || undefined, max_pages: pages ? undefined : "1", pages: pages?.map((n) => n + 1).join(",") }) }), clean }),
  ocr: (file: Blob, name: string, o: { engine: string; langs: string; refine_numbers?: boolean; fix_digits?: boolean; layout?: boolean; pages?: string; cache?: boolean; clean?: string }) =>
    call<OcrResult>("/api/ocr", { method: "POST", body: form(file, name, { ...o, format: "json" }) }),
  /** Re-read one area of one page; box in page pixels (the same space as the line boxes). */
  ocrRegion: (file: Blob, name: string, o: { engine: string; langs: string; page: number; box: BBox; clean?: string }) =>
    call<OcrResult>("/api/ocr", { method: "POST", body: form(file, name, {
      engine: o.engine, langs: o.langs, clean: o.clean, pages: String(o.page), region: o.box.map((v) => v.toFixed(1)).join(","), format: "json" }) }),
  /** Named fields; the values are looked up in the result on screen, so their boxes fit the page shown. */
  fields: async (file: Blob, name: string, o: { fields: string[]; list?: string; engine: string; langs: string; clean?: string; result: OcrResult }): Promise<FieldsResult> =>
    ({ ...await call<FieldsResult>("/api/fields", { method: "POST", body: form(file, name, {
      fields: JSON.stringify(o.fields), list: o.list, pages: o.result.pages.map((p) => p.index + 1).join(","), engine: o.engine, langs: o.langs, clean: o.clean,
      result: JSON.stringify({ engine: o.result.engine, languages: o.result.languages, pages: o.result.pages }) }) }), pageCount: o.result.pages.length }),
  /** This result as it is now, in a standard OCR format (PAGE XML: a zip when there are several pages). */
  exportResult: async (name: string, result: OcrResult, format: "hocr" | "alto" | "page"): Promise<Blob> => {
    const f = new FormData();
    f.append("result", JSON.stringify({ engine: result.engine, languages: result.languages, pages: result.pages }));
    f.append("format", format); f.append("name", name);
    const r = await fetch(base + "/api/export", { method: "POST", body: f });
    if (!r.ok) throw new ApiError(r.status, (await r.json().catch(() => ({}))).detail ?? "export failed");
    return r.blob();
  },
  /** Searchable PDF whose text layer is this result as it is now (edits and replaced areas included). */
  pdfFromResult: (file: Blob, name: string, result: OcrResult, clean?: string) =>
    call<Blob>("/api/pdf", { method: "POST", body: form(file, name, { clean, result: JSON.stringify({ engine: result.engine, languages: result.languages, pages: result.pages }) }) }),
  ocrPdf: (file: Blob, name: string, o: { engine: string; langs: string }) =>
    call<Blob>("/api/ocr", { method: "POST", body: form(file, name, { ...o, format: "pdf" }) }),
  compare: (file: Blob, name: string, engines: string[], langs: string, page = 0) =>
    call<CompareRow[]>("/api/compare", { method: "POST", body: form(file, name, { engines: engines.join(","), langs, pages: String(page + 1) }) }),

  /** Streams NDJSON progress lines from POST /api/pull. */
  pull: (name: string, onEvent: (e: PullEvent) => void) => ndjson("/api/pull", { name }, onEvent),
  /** Pulls a model into the user's Ollama; abort the signal to cancel. */
  serverPull: (model: string, onEvent: (e: PullEvent) => void, signal?: AbortSignal) =>
    ndjson("/api/server/pull", { model }, onEvent, signal),
};

async function ndjson(path: string, body: unknown, onEvent: (e: PullEvent) => void, signal?: AbortSignal) {
    const r = await fetch(base + path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
    });
    if (!r.ok || !r.body) throw new ApiError(r.status, (await r.json().catch(() => ({}))).detail ?? "download failed");
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let nl;
      while ((nl = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, nl).trim();
        buffer = buffer.slice(nl + 1);
        if (line) onEvent(JSON.parse(line));
      }
    }
}

// ---------------------------------------------------------------- native (Tauri) bridge

export const inTauri = () => "__TAURI_INTERNALS__" in window;

/** Open a web page in the user's own browser (the app window never navigates away). */
export async function openLink(url: string) {
  if (!inTauri()) { window.open(url, "_blank", "noopener"); return; }
  const { openUrl } = await import("@tauri-apps/plugin-opener");
  await openUrl(url);
}

export async function native<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  if (!inTauri()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<T>(cmd, args);
}

/** Save bytes through a native "Save as" dialog, or a browser download outside Tauri. */
export async function saveFile(defaultName: string, data: Blob, filterName: string, ext: string) {
  if (inTauri()) {
    const { save } = await import("@tauri-apps/plugin-dialog");
    const path = await save({ defaultPath: defaultName, filters: [{ name: filterName, extensions: [ext] }] });
    if (!path) return false;
    await native("save_bytes", { path, data: Array.from(new Uint8Array(await data.arrayBuffer())) });
    return true;
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(data);
  a.download = defaultName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  return true;
}

export const formatBytes = (n: number | null | undefined) =>
  n == null ? "?" : n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`;

// ---------------------------------------------------------------- shared helpers

const CLOUD_WHO: Record<string, string> = { gemini: "Google", mistral: "Mistral", claude: "Anthropic", openai: "OpenAI", openrouter: "OpenRouter" };

/** Ask once per session before the first page is uploaded to a cloud engine. True when it may run. */
export function cloudConsent(engine: string, engines: EngineInfo[]): boolean {
  const base = engine.split(":")[0];
  if (!engines.find((e) => e.name === base)?.cloud || sessionStorage.getItem("hibr.cloud-ok")) return true;
  const who = CLOUD_WHO[base] ?? base;
  if (!confirm(`${engine} is a cloud engine: the page is uploaded to ${who} and read with your API key (it may cost money). Continue?`)) return false;
  sessionStorage.setItem("hibr.cloud-ok", "1");
  return true;
}

const HEADS: Record<string, string> = { Title: "# ", SectionHeader: "## ", "Section-header": "## " };

/** Recompute text and Markdown after lines were edited or replaced (same rules as the Python Result). */
export function rebuild(result: OcrResult): OcrResult {
  const text = result.pages.map((p) => p.lines.filter((l) => l.text).map((l) => l.text).join("\n")).join("\n\n");
  const markdown = result.pages.map((p) => p.lines.map((l) => (HEADS[l.label ?? ""] ?? "") + l.text).join("\n")).join("\n\n").trim() + "\n";
  return { ...result, text, markdown };
}
