import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, cloudConsent, rebuild, saveFile, type BBox, type EngineInfo, type Line, type OcrResult, type Preview } from "../api";
import { DropZone, sampleFile, ACCEPT } from "../components/DropZone";
import { EngineSelect } from "../components/EngineSelect";
import { LangPicker } from "../components/LangPicker";
import { IconCopy, IconPlay, IconSave, IconUpload } from "../components/icons";
import { LineText } from "../components/LineText";
import { RecommendDialog } from "../components/RecommendDialog";
import { PromptButton } from "../components/PromptButton";
import type { Ctx } from "../App";
import { FieldsTab } from "../components/FieldsTab";
import { langName, saveLangs, savedLangs } from "../languages";

export interface DocState { file: File | null; preview: Preview | null; result: OcrResult | null }

const LOW = 0.6; // lines below this confidence get an amber marker
const isLow = (l: Line) => l.confidence != null && l.confidence < LOW;

/** An area of the page being re-read with another engine. box is in page pixels. */
interface Area { box: BBox; engine: string; busy: boolean; lines: Line[] | null; text?: string; error?: string;
  /** For lines without boxes: which old line the new text replaces (-1: matching lines, -2: none, add). */
  target?: number; picked?: boolean }
/** A line is covered by an area when at least half of its box lies inside it. */
const inside = (l: Line, b: BBox) => {
  if (!l.bbox) return false;
  const w = Math.max(0, Math.min(l.bbox[2], b[2]) - Math.max(l.bbox[0], b[0]));
  const h = Math.max(0, Math.min(l.bbox[3], b[3]) - Math.max(l.bbox[1], b[1]));
  const own = Math.max(1, (l.bbox[2] - l.bbox[0]) * (l.bbox[3] - l.bbox[1]));
  return (w * h) / own >= 0.5;
};
const words = (t: string) => new Set(t.toLowerCase().normalize("NFKC").split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 1));
/** For lines without a box (engines that return text only): the new text covers it when most of its words are in it. */
const similar = (l: Line, fresh: Set<string>) => {
  const own = words(l.text);
  if (!own.size || !fresh.size) return false;
  let hit = 0;
  own.forEach((w) => { if (fresh.has(w)) hit++; });
  return hit / own.size >= 0.6;
};
/** Letters and digits only, with Arabic-Indic and Persian digits as 0-9, so "٢٩٩ ٠٩" and "29909" compare equal. */
const bare = (t: string) => t.normalize("NFKC").toLowerCase()
  .replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x0660))
  .replace(/[\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) - 0x06F0))
  .replace(/[^\p{L}\p{N}]+/gu, "");
/** Longest common subsequence over the longer length: 1 is the same text, 0 shares nothing. */
const closeness = (a: string, b: string) => {
  if (!a || !b) return 0;
  let prev = new Array(b.length + 1).fill(0);
  for (const ca of a) {
    const cur = [0];
    for (let j = 0; j < b.length; j++) cur.push(ca === b[j] ? prev[j] + 1 : Math.max(prev[j + 1], cur[j]));
    prev = cur;
  }
  return prev[b.length] / Math.max(a.length, b.length);
};
/** The run of words in a line that is closest to the new text: engines without boxes may return a whole block as one line. */
const bestSpan = (line: string, text: string) => {
  const toks = line.split(/\s+/).filter(Boolean), want = bare(text), n = text.split(/\s+/).filter(Boolean).length;
  let best = { start: 0, end: toks.length, score: closeness(bare(line), want) };
  for (let k = Math.max(1, n - 3); k <= Math.min(toks.length - 1, n + 3); k++)
    for (let i = 0; i + k <= toks.length; i++) {
      const c = closeness(bare(toks.slice(i, i + k).join(" ")), want);
      if (c > best.score) best = { start: i, end: i + k, score: c };
    }
  return { ...best, toks, whole: best.start === 0 && best.end === toks.length };
};
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));

export function Read({ ctx, doc, setDoc }: { ctx: Ctx; doc: DocState; setDoc: (d: DocState) => void }) {
  const [engine, setEngine] = useState("auto");
  /** Languages no installed engine reads: shows what to download. */
  const [need, setNeed] = useState<string[] | null>(null);
  const [langs, setLangs] = useState<string[]>(savedLangs);
  const [refine, setRefine] = useState(false);
  const [layout, setLayout] = useState(false);
  const [clean, setClean] = useState(doc.preview?.clean ?? "");
  /** The clean-up the page on screen went through: re-reads and exports must use the same page the boxes are on. */
  const shownClean = doc.preview?.clean || undefined;
  const hasLayout = ctx.models.some((m) => m.name === "paddle-layout");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [page, setPage] = useState(0);
  const [hot, setHot] = useState<number | null>(null);
  const [tab, setTab] = useState<"lines" | "md" | "json" | "fields">("lines");
  /** The field value pointed at in the Fields tab. */
  const [pointed, setPointed] = useState<{ page: number; box: BBox } | null>(null);
  const pageRef = useRef<HTMLDivElement>(null);
  const [picking, setPicking] = useState(false);
  const [drag, setDrag] = useState<[number, number, number, number] | null>(null); // fractions of the page
  const [area, setArea] = useState<Area | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState("");

  // Demo mode: #/read?sample=1 opens the bundled sample once the engine is ready (also used for screenshots).
  useEffect(() => {
    if (ctx.server === "ok" && !doc.file && /[?&]sample=1/.test(location.hash)) sampleFile().then(open);
  }, [ctx.server]); // eslint-disable-line react-hooks/exhaustive-deps

  async function open(file: File) {
    setError(null);
    setPage(0);
    setArea(null);
    setEditing(null);
    setDoc({ file, preview: null, result: null });
    try {
      const preview = await api.preview(file, file.name, clean);
      setDoc({ file, preview, result: null });
      await run(file, preview);
    } catch (e) {
      setError(e as ApiError);
    }
  }

  const cloud = ctx.engines.find((e) => e.name === engine.split(":")[0])?.cloud ?? false;
  const unread = unreadLangs(engine, langs, ctx.engines);

  // "Run again" with nothing changed means a real new read; after a change, a cached result is what the user wants.
  const settingsNow = JSON.stringify([engine, langs, refine, layout, clean]);
  const shownWith = useRef<string | null>(null);
  async function run(file = doc.file, preview = doc.preview, fresh = false) {
    if (!file || !cloudConsent(engine, ctx.engines)) return;
    if (doc.result?.pages.some((p) => p.lines.some((l) => l.edited)) && !confirm("Reading again replaces the lines you edited. Continue?")) return;
    setArea(null);
    setEditing(null);
    setBusy(true);
    setError(null);
    try {
      if ((preview?.clean ?? "") !== clean) preview = await api.preview(file, file.name, clean);
      const result = await api.ocr(file, file.name, { clean: clean || undefined, engine, langs: langs.join(","), refine_numbers: refine, layout: layout && hasLayout,
                                                      cache: fresh ? false : undefined });
      setDoc({ file, preview, result });
      shownWith.current = settingsNow;
      const cached = result.pages.length > 0 && result.pages.every((p) => p.cached);
      const stood = result.pages.filter((p) => p.fallback);
      ctx.toast(stood.length ? `${result.engine} failed on ${stood.length} page(s): ${stood[0].fallback!.split(" (")[0]} read ${stood.length > 1 ? "them" : "it"} instead`
        : cached ? `Read before with ${result.engine}: shown from the cache`
        : `Read ${result.pages.length} page(s) with ${result.engine} in ${result.seconds.toFixed(1)} s`);
    } catch (e) {
      const noEngine = (e as ApiError).noEngine;
      if (noEngine) setNeed(noEngine);
      else setError(e as ApiError);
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

  // ---- edit a line: double-click or ✎; Enter saves, Shift+Enter adds a line break, Esc cancels, empty deletes
  function startEdit(i: number) {
    if (!resultPage) return;
    setEditing(i);
    setDraft(resultPage.lines[i].text);
  }
  function saveEdit() {
    if (editing == null || !doc.result) return;
    const i = editing;
    setEditing(null);
    const line = doc.result.pages[page].lines[i];
    const text = draft.trim();
    if (text === line.text) return;
    const lines = text
      ? doc.result.pages[page].lines.map((l, j) => (j === i ? { ...l, text, edited: true, confidence: null } : l))
      : doc.result.pages[page].lines.filter((_, j) => j !== i);
    const pages = doc.result.pages.map((p, k) => (k === page ? { ...p, lines } : p));
    setDoc({ ...doc, result: rebuild({ ...doc.result, pages }) });
    ctx.toast(text ? "Line edited" : "Line deleted");
  }

  /** Jump to the next line that needs checking, across pages. */
  function nextLow() {
    const pages = doc.result?.pages ?? [];
    for (let k = 0; k <= pages.length; k++) {
      const p = (page + k) % pages.length;
      const from = k === 0 && hot != null ? hot + 1 : 0;
      const i = pages[p].lines.findIndex((l, j) => j >= from && isLow(l));
      if (i >= 0) {
        setPage(p);
        setHot(i);
        setTab("lines");
        setTimeout(() => document.getElementById(`ln-${i}`)?.scrollIntoView({ block: "center", behavior: "smooth" }), 50);
        return;
      }
    }
  }

  // ---- re-read one area: drag on the page (or click ↻ on a line), pick an engine, replace the lines
  const fracAt = (e: React.MouseEvent): [number, number] => {
    const r = pageRef.current!.getBoundingClientRect();
    return [clamp01((e.clientX - r.left) / r.width), clamp01((e.clientY - r.top) / r.height)];
  };
  function endDrag() {
    if (!drag || !shown) return setDrag(null);
    const [x0, y0, x1, y1] = drag;
    setDrag(null);
    setPicking(false);
    if (Math.abs(x1 - x0) < 0.01 || Math.abs(y1 - y0) < 0.005) return;
    setArea({ box: [Math.min(x0, x1) * shown.ocr_width, Math.min(y0, y1) * shown.ocr_height,
                    Math.max(x0, x1) * shown.ocr_width, Math.max(y0, y1) * shown.ocr_height],
              engine, busy: false, lines: null });
  }
  async function readArea() {
    if (!area || !doc.file || !cloudConsent(area.engine, ctx.engines)) return;
    setArea({ ...area, busy: true, error: undefined });
    try {
      const r = await api.ocrRegion(doc.file, doc.file.name, { engine: area.engine, langs: langs.join(","), page: page + 1, box: area.box, clean: shownClean });
      const lines = r.pages[0]?.lines ?? [];
      const text = lines.map((l) => l.text).join("\n");
      setArea({ ...area, busy: false, lines, text, target: guessTarget(text) });
    } catch (e) {
      setArea({ ...area, busy: false, error: (e as ApiError).message });
    }
  }
  /** The lines to put in: as read, or as the user edited them (same number of lines keeps each box). */
  function areaLines(a: Area): Line[] {
    const read = a.lines ?? [];
    const text = (a.text ?? "").trim();
    if (text === read.map((l) => l.text).join("\n").trim()) return read;
    const parts = text.split("\n").map((s) => s.trim()).filter(Boolean);
    if (parts.length === read.length) return read.map((l, i) => ({ ...l, text: parts[i], edited: l.text !== parts[i] || l.edited, confidence: l.text !== parts[i] ? null : l.confidence }));
    return parts.map((p) => ({ text: p, bbox: parts.length === 1 ? a.box : null, confidence: null, label: null, edited: true }));
  }
  /** Box-less lines on this page: Replace can't place them on the page, so the user confirms which one the new text replaces. */
  const loose = () => (doc.result?.pages[page].lines ?? []).map((l, i) => ({ l, i })).filter(({ l }) => !l.bbox);
  function guessTarget(text: string): number {
    const fresh = words(text);
    if (loose().some(({ l }) => similar(l, fresh))) return -1;
    let best = -2, score = 0.4;
    loose().forEach(({ l, i }) => { const c = bestSpan(l.text, text).score; if (c > score) { score = c; best = i; } });
    return best;
  }
  function replaceArea() {
    if (!area?.lines || !doc.result) return;
    const fresh = areaLines(area);
    const old = doc.result.pages[page].lines;
    const freshWords = words(fresh.map((l) => l.text).join(" "));
    const target = area.target ?? -1;
    if (target >= 0 && old[target]) {
      const freshText = fresh.map((l) => l.text).join(" ");
      const span = bestSpan(old[target].text, freshText);
      if (!span.whole) {  // only part of this line: swap those words, keep the rest of the line
        const text = [...span.toks.slice(0, span.start), freshText, ...span.toks.slice(span.end)].join(" ");
        const lines = old.map((l, i) => (i === target ? { ...l, text, edited: true, confidence: null } : l));
        const pages = doc.result.pages.map((p, i) => (i === page ? { ...p, lines } : p));
        setDoc({ ...doc, result: rebuild({ ...doc.result, pages }) });
        ctx.toast(`Replaced "${span.toks.slice(span.start, span.end).join(" ")}" with the text from ${area.engine}`);
        setArea(null);
        return;
      }
    }
    const covered = (l: Line) => (l.bbox ? inside(l, area.box)
      : target === -1 ? similar(l, freshWords) : old.indexOf(l) === target);
    const first = old.findIndex(covered);
    const kept = old.filter((l) => !covered(l));
    let at = first >= 0 ? first : kept.findIndex((l) => l.bbox != null && l.bbox[1] > area.box[1]);
    if (at < 0) at = kept.length;
    const lines = [...kept.slice(0, at), ...fresh, ...kept.slice(at)];
    const pages = doc.result.pages.map((p, i) => (i === page ? { ...p, lines } : p));
    setDoc({ ...doc, result: rebuild({ ...doc.result, pages }) });
    const gone = old.length - kept.length;
    ctx.toast(gone ? `Replaced ${gone} line(s) with ${fresh.length} from ${area.engine}`
      : `Added ${fresh.length} line(s): no existing line matched this area, so nothing was removed (edit or delete lines by double-clicking them)`);
    setArea(null);
  }
  const areaRect = drag ? [Math.min(drag[0], drag[2]), Math.min(drag[1], drag[3]), Math.abs(drag[2] - drag[0]), Math.abs(drag[3] - drag[1])]
    : area && shown ? [area.box[0] / shown.ocr_width, area.box[1] / shown.ocr_height,
                       (area.box[2] - area.box[0]) / shown.ocr_width, (area.box[3] - area.box[1]) / shown.ocr_height] : null;

  const stem = doc.file?.name.replace(/\.[^.]+$/, "") ?? "document";
  async function save(kind: SaveKind) {
    if (!doc.result || !doc.file) return;
    try {
      let blob: Blob;
      if (kind === "pdf") {
        ctx.toast("Building a searchable PDF …");
        blob = await api.pdfFromResult(doc.file, doc.file.name, doc.result, shownClean);
      } else if (kind === "hocr" || kind === "alto" || kind === "page") {
        blob = await api.exportResult(doc.file.name, doc.result, kind);
        const ext = kind === "hocr" ? "hocr" : kind === "page" && doc.result.pages.length > 1 ? "zip" : "xml";
        const name = `${stem}.${kind === "hocr" ? "hocr" : `${kind}.${ext}`}`;
        if (await saveFile(name, blob, ext.toUpperCase(), ext))
          ctx.toast(shownClean ? "Saved. Its boxes fit the cleaned-up page, not the original file" : "Saved");
        return;
      } else {
        const body = kind === "txt" ? doc.result.text : kind === "md" ? doc.result.markdown : JSON.stringify(doc.result, null, 2);
        blob = new Blob([body], { type: "text/plain;charset=utf-8" });
      }
      if (await saveFile(`${stem}.${kind === "pdf" ? "ocr.pdf" : kind}`, blob, kind.toUpperCase(), kind)) ctx.toast("Saved");
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, `Could not save: ${e}`));
    }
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
        <EngineSelect value={engine} onChange={setEngine} engines={ctx.engines} models={ctx.models} modelServer={ctx.modelServer} onPack={ctx.pack} />
        <PromptButton engine={engine} engines={ctx.engines} toast={ctx.toast} />
        <LangPicker value={langs} onChange={(v) => { setLangs(v); saveLangs(v); }} />
        <label className="toggle" title="Re-read lines with numbers from enhanced crops (slower, fixes digits)">
          <input type="checkbox" checked={refine} onChange={(e) => setRefine(e.target.checked)} /> Refine numbers
        </label>
        <label className="toggle" title={hasLayout ? "Label titles, headers and tables, and fix the reading order" : "Pull paddle-layout in Models to enable"}
               style={{ opacity: hasLayout ? 1 : 0.5 }}>
          <input type="checkbox" disabled={!hasLayout} checked={layout && hasLayout} onChange={(e) => setLayout(e.target.checked)} /> Layout
        </label>
        {ctx.addons.clean.length > 1 ? (
          <select className="select" value={clean} aria-label="Clean up" title={ctx.addons.clean.find((c) => c.name === clean)?.hint ?? "Clean the page up before reading"}
                  onChange={(e) => setClean(e.target.value)}>
            <option value="">No clean-up</option>
            {ctx.addons.clean.map((c) => <option key={c.name} value={c.name}>Clean up: {c.label}</option>)}
          </select>
        ) : (
          <label className="toggle" title="Straighten a crooked scan and darken a faint one before reading">
            <input type="checkbox" checked={!!clean} onChange={(e) => setClean(e.target.checked ? "basic" : "")} /> Clean up
          </label>
        )}
        <div className="spacer" />
        {cloud && <span className="badge accent" title="This engine uploads the page to an online service">cloud · page leaves this computer</span>}
        <button className="btn primary" disabled={!doc.file || busy || !langs.length}
                onClick={() => run(doc.file, doc.preview, !!doc.result && shownWith.current === settingsNow)}>
          {busy ? <span className="spin" /> : <IconPlay />} {doc.result ? "Run again" : "Read text"}
        </button>
      </div>

      {need && (
        <RecommendDialog langs={need} onClose={() => setNeed(null)} onBrowse={() => { setNeed(null); ctx.go("models"); }}
                         onReady={async () => { setNeed(null); await ctx.refresh(); run(); }} />
      )}
      <div className="content">
        {unread.length > 0 && (
          <div className="banner info">
            <div className="grow">
              <b>{engine}</b> can't read {unread.map(langName).join(", ")}. Pick another engine, or <b>auto</b> to let Hibr choose.
              Models lists what each engine reads.
            </div>
            <button className="btn" onClick={() => setEngine("auto")}>Use auto</button>
          </div>
        )}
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
                <button className={`btn ghost ${picking ? "on" : ""}`} disabled={!doc.result || busy}
                        title="Drag a box around text to read just that area again, with any engine"
                        onClick={() => { setPicking(!picking); setArea(null); }}>
                  {picking ? "Drag over the text …" : "Re-read area"}
                </button>
                {doc.preview && doc.preview.page_count > 1 && (
                  <div className="pager">
                    <button className="btn ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>‹</button>
                    Page {page + 1} of {doc.preview.page_count}
                    <button className="btn ghost" disabled={page + 1 >= doc.preview.pages.length} onClick={() => setPage(page + 1)}>›</button>
                  </div>
                )}
              </div>
              {area && (
                <div className="area-bar">
                  <span>Re-read with</span>
                  <EngineSelect value={area.engine} onChange={(v) => setArea({ ...area, engine: v, lines: null })} engines={ctx.engines} models={ctx.models} modelServer={ctx.modelServer} onPack={ctx.pack} />
                  <button className="btn primary" disabled={area.busy} onClick={readArea}>{area.busy ? <span className="spin" /> : <IconPlay />} Read</button>
                  {area.lines && <button className="btn" onClick={replaceArea} disabled={!area.text?.trim()}>Replace</button>}
                  {area.lines && loose().length > 0 && (
                    <label className="area-target" title="The engine gave no line positions, so pick what the new text replaces">
                      <span>Replaces</span>
                      <select value={area.target ?? -1} onChange={(e) => setArea({ ...area, target: Number(e.target.value), picked: true })}>
                        {loose().some(({ l }) => similar(l, words(area.text ?? ""))) && <option value={-1}>the lines with the same words</option>}
                        {loose().map(({ l, i }) => {
                          const sp = bestSpan(l.text, area.text ?? ""), part = sp.toks.slice(sp.start, sp.end).join(" ");
                          const label = sp.whole ? l.text : `part of a line: ${part}`;
                          return <option key={i} value={i}>{label.length > 48 ? label.slice(0, 48) + "…" : label}</option>;
                        })}
                        <option value={-2}>nothing: add as new line(s)</option>
                      </select>
                    </label>)}
                  <button className="btn ghost" onClick={() => setArea(null)}>Cancel</button>
                  {area.error && <div className="area-out err">{area.error}</div>}
                  {area.lines && (area.lines.length || area.text
                    ? <textarea className="area-out area-edit" dir="auto" value={area.text ?? ""} title="Fix the text here before you replace"
                                rows={Math.min(8, (area.text ?? "").split("\n").length + 1)}
                                onChange={(e) => setArea({ ...area, text: e.target.value, target: area.picked ? area.target : guessTarget(e.target.value) })} />
                    : <div className="area-out">No text found in this area. Try another engine or a larger box, or type the text:
                        <button className="link" style={{ color: "var(--accent)", marginInlineStart: 6 }}
                                onClick={() => setArea({ ...area, text: " " })}>type it</button></div>)}
                </div>
              )}
              <div className="pane-body doc">
                {shown ? (
                  <div className="doc-page" ref={pageRef} style={{ width: "100%", maxWidth: shown.width }}>
                    <img src={`data:image/png;base64,${shown.png}`} alt="" />
                    {busy && <div className="scan" />}
                    {!busy && resultPage?.lines.map((l, i) => l.bbox && (
                      <div key={i} className={`box ${hot === i ? "hot" : ""} ${isLow(l) ? "low" : ""}`}
                           onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(null)} title={l.text}
                           style={{ left: `${(l.bbox[0] / shown.ocr_width) * 100}%`, top: `${(l.bbox[1] / shown.ocr_height) * 100}%`,
                                    width: `${((l.bbox[2] - l.bbox[0]) / shown.ocr_width) * 100}%`,
                                    height: `${((l.bbox[3] - l.bbox[1]) / shown.ocr_height) * 100}%` }} />
                    ))}
                    {pointed && pointed.page === page && (
                      <div className="box hot" ref={(el) => el?.scrollIntoView({ block: "nearest" })}
                           style={{ pointerEvents: "none", left: `${(pointed.box[0] / shown.ocr_width) * 100}%`, top: `${(pointed.box[1] / shown.ocr_height) * 100}%`,
                                    width: `${((pointed.box[2] - pointed.box[0]) / shown.ocr_width) * 100}%`,
                                    height: `${((pointed.box[3] - pointed.box[1]) / shown.ocr_height) * 100}%` }} />
                    )}
                    {areaRect && <div className="area" style={{ left: `${areaRect[0] * 100}%`, top: `${areaRect[1] * 100}%`,
                                                               width: `${areaRect[2] * 100}%`, height: `${areaRect[3] * 100}%` }} />}
                    {picking && <div className="picker"
                                     onMouseDown={(e) => { const [x, y] = fracAt(e); setDrag([x, y, x, y]); }}
                                     onMouseMove={(e) => { if (drag) { const [x, y] = fracAt(e); setDrag([drag[0], drag[1], x, y]); } }}
                                     onMouseUp={endDrag} onMouseLeave={() => drag && endDrag()} />}
                  </div>
                ) : <div className="skeleton" style={{ width: "60%" }} />}
              </div>
            </section>

            <section className="pane">
              <div className="pane-head">
                <span className="title">Text</span>
                <div className="tabs" style={{ marginInlineStart: 8 }}>
                  {(["lines", "md", "json", "fields"] as const).map((t) => (
                    <button key={t} className={`tab ${tab === t ? "on" : ""}`} onClick={() => setTab(t)}>
                      {t === "lines" ? "Lines" : t === "md" ? "Markdown" : t === "json" ? "JSON" : "Fields"}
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
                      <div key={i} id={`ln-${i}`} className={`ln ${hot === i ? "hot" : ""} ${isLow(l) ? "low" : ""} ${l.edited ? "edited" : ""}`}
                           onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(null)}
                           onDoubleClick={() => editing !== i && startEdit(i)}>
                        {editing === i ? (
                          <textarea className="ln-edit" autoFocus dir="auto" value={draft} rows={Math.min(12, draft.split("\n").length + 1)}
                                    onChange={(e) => setDraft(e.target.value)} onBlur={saveEdit}
                                    onKeyDown={(e) => {
                                      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); saveEdit(); }
                                      if (e.key === "Escape") setEditing(null);
                                    }} />
                        ) : (
                          <>
                            {l.bbox && <button className="redo" title="Read this line again with another engine"
                                               onClick={() => setArea({ box: l.bbox!, engine, busy: false, lines: null })}>↻</button>}
                            <button className="redo" title="Edit this line (or double-click it)" onClick={() => startEdit(i)}>✎</button>
                            {l.confidence != null && <span className="conf">{Math.round(l.confidence * 100)}%</span>}
                            {l.edited && <span className="conf">edited</span>}
                            {l.label && l.label !== "Text" && <span className="tag">{l.label}</span>}
                            <LineText text={l.text} />
                          </>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {doc.result && tab === "md" && <div className="md">{doc.result.markdown}</div>}
                {doc.result && doc.file && tab === "fields" && (
                  <FieldsTab ctx={ctx} file={doc.file} result={doc.result} langs={langs} clean={shownClean}
                             onShow={(at, go) => { setPointed(at); if (at && go) setPage(at.page); }} />
                )}
                {doc.result && tab === "json" && <pre className="code">{JSON.stringify(doc.result.pages[page], null, 2)}</pre>}
              </div>
              {doc.result && (
                <div className="pane-foot">
                  <span title={doc.result.auto_reason ? `auto chose ${doc.result.engine}: ${doc.result.auto_reason}` : undefined}>
                    Engine <b>{doc.result.engine}</b>{doc.result.auto_reason && <> (auto)</>}</span>
                  {doc.result.pages.length > 0 && doc.result.pages.every((p) => p.cached)
                    ? <span title="This page was read before with the same engine and settings">From cache · <button className="link" disabled={busy}
                        onClick={() => run(doc.file, doc.preview, true)}>read again</button></span>
                    : <span><b>{doc.result.seconds.toFixed(1)} s</b></span>}
                  <span><b>{stats.lines}</b> lines · <b>{stats.chars.toLocaleString()}</b> characters</span>
                  {stats.conf != null && <span>Confidence <b>{Math.round(stats.conf * 100)}%</b>{stats.low > 0 && <> · <button className="link warn" onClick={nextLow}
                    title="Jump to the next line with low confidence"><b>{stats.low}</b> to check ›</button></>}</span>}
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </>
  );
}

type SaveKind = "txt" | "md" | "json" | "pdf" | "hocr" | "alto" | "page";

function SaveMenu({ disabled, onSave }: { disabled: boolean; onSave: (k: SaveKind) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="pop-wrap">
      <button className="btn" disabled={disabled} onClick={() => setOpen(!open)}><IconSave /> Save</button>
      {open && (
        <div className="pop" style={{ width: 230, left: "auto", right: 0 }} onMouseLeave={() => setOpen(false)}>
          {([["pdf", "Searchable PDF"], ["txt", "Plain text (.txt)"], ["md", "Markdown (.md)"], ["json", "JSON with boxes"],
             ["hocr", "hOCR (.hocr)"], ["alto", "ALTO XML"], ["page", "PAGE XML"]] as const).map(([k, label]) => (
            <div key={k} className="lang-row" onClick={() => { setOpen(false); onSave(k); }}>{label}</div>
          ))}
        </div>
      )}
    </div>
  );
}

/** The chosen languages this engine has no model for (empty for auto, cloud and multi-language engines). */
export function unreadLangs(engine: string, langs: string[], engines: EngineInfo[]): string[] {
  const [base, variant] = engine.split(":");
  const known = base === "paddle" && variant?.split("+").includes("server") ? ["en", "zh", "zh-tw", "ja"]
    : engines.find((e) => e.name === base)?.languages;
  return Array.isArray(known) ? langs.filter((l) => !known.includes(l)) : [];
}
