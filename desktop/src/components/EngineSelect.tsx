import type { EngineInfo, ModelInfo } from "../api";

const VARIANTS: Record<string, string[]> = { nuqta: ["nuqta:0.8b-q8", "nuqta:4b"], surya: ["surya:2.5-f16"] };

/** Engines whose Python package is installed, plus any extra model sizes that are pulled. */
export function engineOptions(engines: EngineInfo[], models: ModelInfo[]) {
  const pulled = new Set(models.map((m) => m.name));
  const out: { value: string; label: string }[] = [{ value: "auto", label: "Auto · best for the languages" }];
  for (const e of engines.filter((e) => e.installed)) {
    out.push({ value: e.name, label: e.name });
    for (const v of VARIANTS[e.name] ?? []) if (pulled.has(v)) out.push({ value: v, label: v });
  }
  return out;
}

export function EngineSelect({ value, onChange, engines, models }: {
  value: string; onChange: (v: string) => void; engines: EngineInfo[]; models: ModelInfo[];
}) {
  return (
    <select className="select" value={value} onChange={(e) => onChange(e.target.value)} title="OCR engine">
      {engineOptions(engines, models).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}
