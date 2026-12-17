import { useEffect, useMemo, useState } from "react";
import { api, ApiError, saveFile, type OcrResult, type Preview } from "../api";
import { DropZone, sampleFile, ACCEPT } from "../components/DropZone";
import { EngineSelect } from "../components/EngineSelect";
import { LangPicker } from "../components/LangPicker";
import { IconCopy, IconPlay, IconSave, IconUpload } from "../components/icons";
import { LineText } from "../components/LineText";
import type { Ctx } from "../App";

export interface DocState { file: File | null; preview: Preview | null; result: OcrResult | null }

const LOW = 0.6; // lines below this confidence get an amber marker

export function Read({ ctx, doc, setDoc }: { ctx: Ctx; doc: DocState; setDoc: (d: DocState) => void }) {
  const [engine, setEngine] = useState("auto");
  const [langs, setLangs] = useState<string[]>(["ar", "en"]);
  const [refine, setRefine] = useState(false);
  const [layout, setLayout] = useState(false);
  const hasLayout = ctx.models.some((m) => m.name === "paddle-layout");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [page, setPage] = useState(0);
  const [hot, setHot] = useState<number | null>(null);
  const [tab, setTab] = useState<"lines" | "md" | "json">("lines");

  // Demo mode: #/read?sample=1 opens the bundled sample once the engine is ready (also used for screenshots).
  useEffect(() => {
    if (ctx.server === "ok" && !doc.file && /[?&]sample=1/.test(location.hash)) sampleFile().then(open);
  }, [ctx.server]); // eslint-disable-line react-hooks/exhaustive-deps

  async function open(file: File) {
    setError(null);
    setPage(0);
    setDoc({ file, preview: null, result: null });
    try {
      const preview = await api.preview(file, file.name);
      setDoc({ file, preview, result: null });
      await run(file, preview);
    } catch (e) {
      setError(e as ApiError);
    }
  }

  const cloud = ctx.engines.find((e) => e.name === engine.split(":")[0])?.cloud ?? false;

  async function run(file = doc.file, preview = doc.preview) {
    if (!file) return;
    if (cloud && !sessionStorage.getItem("hibr.cloud-ok")) {
      const who = engine.startsWith("gemini") ? "Google" : "Mistral";
      if (!confirm(`${engine} is a cloud engine: the page is uploaded to ${who} and read with your API key (it may cost money). Continue?`)) return;
      sessionStorage.setItem("hibr.cloud-ok", "1");
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.ocr(file, file.name, { engine, langs: langs.join(","), refine_numbers: refine, layout: layout && hasLayout });
      setDoc({ file, preview, result });
      ctx.toast(`Read ${result.pages.length} page(s) with ${result.engine} in ${result.seconds.toFixed(1)} s`);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  const resultPage = doc.result?.pages[page];
  const shown = doc.preview?.pages[page];
  const stats = useMemo(() => {
    const lines = doc.result?.pages.flatMap((p) => p.lines) ?? [];
    const confs = lines.map((l) => l.confidence).filter((c): c is number => c != null);
    return { lines: lines.length, chars: doc.result?.text.length ?? 0,
             conf: confs.length ? confs.reduce((a, b) => a + b, 0) / confs.length : null,
             low: confs.filter((c) => c < LOW).length };
  }, [doc.result]);

  const stem = doc.file?.name.replace(/\.[^.]+$/, "") ?? "document";
  async function save(kind: "txt" | "md" | "json" | "pdf") {
    if (!doc.result || !doc.file) return;
    let blob: Blob;
    if (kind === "pdf") {
      ctx.toast("Building a searchable PDF …");
      blob = await api.ocrPdf(doc.file, doc.file.name, { engine: doc.result.engine, langs: langs.join(",") });
    } else {
      const body = kind === "txt" ? doc.result.text : kind === "md" ? doc.result.markdown : JSON.stringify(doc.result, null, 2);
      blob = new Blob([body], { type: "text/plain;charset=utf-8" });
    }
    if (await saveFile(`${stem}.${kind === "pdf" ? "ocr.pdf" : kind}`, blob, kind.toUpperCase(), kind)) ctx.toast("Saved");
  }

  return (
    <>
      <div className="topbar">
        <h1>Read</h1>
        {doc.file && (
          <label className="file-chip" title={doc.file.name}>
            <span>{doc.file.name}</span>
            {doc.preview && <small>{doc.preview.page_count} page{doc.preview.page_count > 1 ? "s" : ""}</small>}
            <IconUpload size={15} />
            <input type="file" accept={ACCEPT} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) open(f); }} />
          </label>
        )}
        <EngineSelect value={engine} onChange={setEngine} engines={ctx.engines} models={ctx.models} />
        <LangPicker value={langs} onChange={setLangs} />
        <label className="toggle" title="Re-read lines with numbers from enhanced crops (slower, fixes digits)">
          <input type="checkbox" checked={refine} onChange={(e) => setRefine(e.target.checked)} /> Refine numbers
        </label>
        <label className="toggle" title={hasLayout ? "Label titles, headers and tables, and fix the reading order" : "Pull paddle-layout in Models to enable"}
               style={{ opacity: hasLayout ? 1 : 0.5 }}>
          <input type="checkbox" disabled={!hasLayout} checked={layout && hasLayout} onChange={(e) => setLayout(e.target.checked)} /> Layout
        </label>
        <div className="spacer" />
        {cloud && <span className="badge accent" title="This engine uploads the page to an online service">cloud · page leaves this computer</span>}
        <button className="btn primary" disabled={!doc.file || busy || !langs.length} onClick={() => run()}>
          {busy ? <span className="spin" /> : <IconPlay />} {doc.result ? "Run again" : "Read text"}
        </button>
      </div>

      <div className="content">
        {error && (
          <div className="banner err">
            <div className="grow">{error.message}</div>
            {error.missingModel && <button className="btn" onClick={() => ctx.pull(error.missingModel!)}>Get {error.missingModel}</button>}
          </div>
        )}

        {!doc.file ? (
          <DropZone title="Drop a document to read it" onFile={open} onSample={async () => open(await sampleFile())}
                    text="Hibr finds the text in scans, photos and PDFs with the OCR engine you choose, in any language. Nothing leaves your computer." />
        ) : (
          <div className="split" style={{ height: error ? "calc(100% - 64px)" : "100%" }}>
            <section className="pane">
              <div className="pane-head">
                <span className="title">Document</span>
                {doc.preview && doc.preview.page_count > 1 && (
                  <div className="pager">
                    <button className="btn ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>‹</button>
                    Page {page + 1} of {doc.preview.page_count}
                    <button className="btn ghost" disabled={page + 1 >= doc.preview.pages.length} onClick={() => setPage(page + 1)}>›</button>
                  </div>
                )}
              </div>
              <div className="pane-body doc">
                {shown ? (
                  <div className="doc-page" style={{ width: "100%", maxWidth: shown.width }}>
                    <img src={`data:image/png;base64,${shown.png}`} alt="" />
                    {busy && <div className="scan" />}
                    {!busy && resultPage?.lines.map((l, i) => l.bbox && (
                      <div key={i} className={`box ${hot === i ? "hot" : ""} ${l.confidence != null && l.confidence < LOW ? "low" : ""}`}
                           onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(null)} title={l.text}
                           style={{ left: `${(l.bbox[0] / shown.ocr_width) * 100}%`, top: `${(l.bbox[1] / shown.ocr_height) * 100}%`,
                                    width: `${((l.bbox[2] - l.bbox[0]) / shown.ocr_width) * 100}%`,
                                    height: `${((l.bbox[3] - l.bbox[1]) / shown.ocr_height) * 100}%` }} />
                    ))}
                  </div>
                ) : <div className="skeleton" style={{ width: "60%" }} />}
              </div>
            </section>

            <section className="pane">
              <div className="pane-head">
                <span className="title">Text</span>
                <div className="tabs" style={{ marginInlineStart: 8 }}>
                  {(["lines", "md", "json"] as const).map((t) => (
                    <button key={t} className={`tab ${tab === t ? "on" : ""}`} onClick={() => setTab(t)}>
                      {t === "lines" ? "Lines" : t === "md" ? "Markdown" : "JSON"}
                    </button>
                  ))}
                </div>
                <div className="spacer" style={{ flex: 1 }} />
                <button className="btn ghost" disabled={!doc.result} title="Copy text"
                        onClick={() => { navigator.clipboard.writeText(doc.result!.text); ctx.toast("Copied"); }}><IconCopy /></button>
                <SaveMenu disabled={!doc.result} onSave={save} />
              </div>
              <div className="pane-body">
                {busy && !doc.result && Array.from({ length: 9 }, (_, i) => <div key={i} className="skeleton" style={{ width: `${60 + ((i * 37) % 35)}%` }} />)}
                {doc.result && tab === "lines" && (
                  <div className="lines">
                    {resultPage?.lines.map((l, i) => (
                      <div key={i} className={`ln ${hot === i ? "hot" : ""} ${l.confidence != null && l.confidence < LOW ? "low" : ""}`}
                           onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(null)}>
                        {l.confidence != null && <span className="conf">{Math.round(l.confidence * 100)}%</span>}
                        {l.label && l.label !== "Text" && <span className="tag">{l.label}</span>}
                        <LineText text={l.text} />
                      </div>
                    ))}
                  </div>
                )}
                {doc.result && tab === "md" && <div className="md">{doc.result.markdown}</div>}
                {doc.result && tab === "json" && <pre className="code">{JSON.stringify(doc.result.pages[page], null, 2)}</pre>}
              </div>
              {doc.result && (
                <div className="pane-foot">
                  <span>Engine <b>{doc.result.engine}</b></span>
                  <span><b>{doc.result.seconds.toFixed(1)} s</b></span>
                  <span><b>{stats.lines}</b> lines · <b>{stats.chars.toLocaleString()}</b> characters</span>
                  {stats.conf != null && <span>Confidence <b>{Math.round(stats.conf * 100)}%</b>{stats.low > 0 && <> · <b style={{ color: "var(--warn)" }}>{stats.low}</b> to check</>}</span>}
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </>
  );
}

function SaveMenu({ disabled, onSave }: { disabled: boolean; onSave: (k: "txt" | "md" | "json" | "pdf") => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="pop-wrap">
      <button className="btn" disabled={disabled} onClick={() => setOpen(!open)}><IconSave /> Save</button>
      {open && (
        <div className="pop" style={{ width: 230, left: "auto", right: 0 }} onMouseLeave={() => setOpen(false)}>
          {([["pdf", "Searchable PDF"], ["txt", "Plain text (.txt)"], ["md", "Markdown (.md)"], ["json", "JSON with boxes"]] as const).map(([k, label]) => (
            <div key={k} className="lang-row" onClick={() => { setOpen(false); onSave(k); }}>{label}</div>
          ))}
        </div>
      )}
    </div>
  );
}
