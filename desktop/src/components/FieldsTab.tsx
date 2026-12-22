import { useEffect, useState } from "react";
import { api, ApiError, cloudConsent, saveFile, type BBox, type FieldsResult, type OcrResult } from "../api";
import type { Ctx } from "../App";

const SAVED = "hibr.fields";
const EXAMPLE = "invoice number, date, total";
/** Cloud engines that follow instructions with their default model (Mistral's default only transcribes). */
const CLOUD = ["gemini", "openai", "claude", "openrouter", "groq"];

export const splitNames = (text: string) => [...new Set(text.split(/[,،、\n]/).map((s) => s.trim()).filter(Boolean))];

/** Name the fields you want, get their values, and see on the page where each one is printed. */
export function FieldsTab({ ctx, file, result, langs, clean, onShow }: {
  ctx: Ctx; file: File; result: OcrResult; langs: string[]; clean?: string;
  /** Point at a value on the page (null: stop pointing). go: also turn to that page. */
  onShow: (at: { page: number; box: BBox } | null, go?: boolean) => void;
}) {
  const [text, setText] = useState(() => localStorage.getItem(SAVED) ?? "");
  const [engine, setEngine] = useState("auto");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [got, setGot] = useState<FieldsResult | null>(null);
  const [list, setList] = useState(() => localStorage.getItem("hibr.fields-list") ?? "");
  const template = ctx.addons.fields.find((l) => l.name === list);
  const names = splitNames(text);
  const ready = !!template || names.length > 0;
  useEffect(() => { setGot(null); setError(null); return () => onShow(null); }, [file]); // eslint-disable-line react-hooks/exhaustive-deps

  const options = [
    ...ctx.models.filter((m) => m.name.startsWith("hf:")).map((m) => m.name),
    ...(ctx.modelServer?.reachable ? ctx.modelServer.models.filter((m) => ctx.modelServer!.vision?.[m] !== false).map((m) => `server:${m}`) : []),
  ];
  const clouds = ctx.engines.filter((e) => CLOUD.includes(e.name) && e.installed).map((e) => e.name);

  async function find() {
    if (!ready || busy || !cloudConsent(engine, ctx.engines)) return;
    localStorage.setItem(SAVED, text);
    localStorage.setItem("hibr.fields-list", template ? list : "");
    setBusy(true); setError(null); onShow(null);
    try { setGot(await api.fields(file, file.name, { fields: template ? [] : names, list: template?.name, engine, langs: langs.join(","), clean, result })); }
    catch (e) { setError(e as ApiError); }
    finally { setBusy(false); }
  }
  const values = got ? JSON.stringify(got.values, null, 2) : "";

  return (
    <div className="fields">
      <form onSubmit={(e) => { e.preventDefault(); find(); }}>
        {ctx.addons.fields.length > 0 && (
          <select className="select" value={template ? list : ""} aria-label="Template" onChange={(e) => { setList(e.target.value); setGot(null); }}>
            <option value="">Fields I name myself</option>
            {ctx.addons.fields.map((l) => <option key={l.name} value={l.name}>{l.label}</option>)}
          </select>
        )}
        {!template && <textarea className="input" dir="auto" rows={2} value={text} placeholder={EXAMPLE} aria-label="Fields to find"
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); find(); } }} />}
        <div className="fields-bar">
          <select className="select" value={engine} title="The model that picks out the fields" onChange={(e) => setEngine(e.target.value)}>
            <option value="auto">GLM-OCR · on this computer</option>
            {options.map((o) => <option key={o} value={o}>{o}</option>)}
            {clouds.map((c) => <option key={c} value={c}>{c} · cloud, uploads the page</option>)}
          </select>
          <button className="btn primary" disabled={!ready || busy}>{busy && <span className="spin" />} Find fields</button>
        </div>
        <span className="hint">{template ? template.hint ?? `Finds: ${template.fields.join(", ")}` : "Separate names with commas. The words printed on the document work best."}</span>
      </form>
      {error && (
        <div className="banner err"><div className="grow">{error.missingModel ? "Finding fields needs the GLM-OCR model." : error.message}</div>
          {error.missingModel && <button className="btn" onClick={() => ctx.pull(error.missingModel!)}>Get {error.missingModel}</button>}</div>
      )}
      {got && (
        <>
          <table>
            <tbody>
              {Object.entries(got.fields).map(([name, f]) => {
                const at = f.box && f.page != null ? { page: f.page, box: f.box } : null;
                return (
                  <tr key={name} className={at ? "at" : ""} onMouseEnter={() => onShow(at)} onMouseLeave={() => onShow(null)}
                      onClick={() => at && onShow(at, true)}>
                    <th dir="auto">{template ? name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()).replace(/^Iban$/, "IBAN") : name}</th>
                    <td dir="auto">{f.value ?? <span className="none">not in the document</span>}{f.normal && f.normal !== f.value && <div className="hint">{f.normal}</div>}{f.problem && <div className="why">{f.problem}</div>}</td>
                    <td className="state">
                      {f.problem ? <span className="badge warn" title={f.problem}>check this</span>
                        : f.found === false ? <span className="badge warn" title="The text on the page, as OCR read it, does not contain this value">check this</span>
                        : f.found ? <span className="badge good" title="The same text is printed on the page. Check it is the one you meant">on the page</span> : null}
                      {f.page != null && (got.pageCount > 1 || f.page > 0) && <span className="badge">page {f.page + 1}</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {got.note && <div className="banner info"><div className="grow">{got.note}</div></div>}
          <div className="fields-bar">
            <button className="btn" onClick={() => { navigator.clipboard.writeText(values); ctx.toast("Copied"); }}>Copy JSON</button>
            <button className="btn" onClick={async () => {
              if (await saveFile(`${file.name.replace(/\.[^.]+$/, "")}.fields.json`, new Blob([values], { type: "application/json" }), "JSON", "json")) ctx.toast("Saved");
            }}>Save JSON</button>
            <span className="hint">Models can pick the wrong text, another date for example. Check the values that matter.</span>
          </div>
        </>
      )}
    </div>
  );
}
