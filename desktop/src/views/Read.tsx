import { fitPop } from "../components/fitPop";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError, cloudConsent, rebuild, saveFile, type BBox, type EngineInfo, type Line, type OcrResult, type Preview, type PreviewPage } from "../api";
import { DropZone, sampleFile, ACCEPT } from "../components/DropZone";
import { EngineSelect } from "../components/EngineSelect";
import { LangPicker } from "../components/LangPicker";
import { IconChevron, IconCopy, IconPlay, IconSave, IconUpload, IconX } from "../components/icons";
import { LineText } from "../components/LineText";
import { RecommendDialog } from "../components/RecommendDialog";
import { Pager, parsePages } from "../components/Pager";
import { PromptButton } from "../components/PromptButton";
import type { Ctx } from "../App";
import { FieldsTab } from "../components/FieldsTab";
import { langName, saveLangs, savedLangs } from "../languages";

export interface DocState { file: File | null; preview: Preview | null; result: OcrResult | null }

/** Longer documents wait for a click, so nobody starts an hour of reading by dropping a book. */
const ASK_FIRST = 10;
/** The read that may still change the screen: a newer one, or another file, ends it at the next page. */
let job = 0;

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

export function Read({ ctx, active, doc, setDoc }: { ctx: Ctx; active: boolean; doc: DocState; setDoc: (d: DocState) => void }) {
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
  const [page, setPage] = useState(0); // of the document, counted from 0
  const [pick, setPick] = useState("");
  const [progress, setProgress] = useState<{ at: number; done: number; total: number } | null>(null);
  /** Page images fetched as they are looked at, by clean-up and page. */
  const [seen, setSeen] = useState<Record<string, PreviewPage>>({});
  const asked = useRef(new Set<string>());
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

  /** Keep corrected lines as training data (Settings, off by default). */
  const [keep, setKeep] = useState(false);
  useEffect(() => {
    if (!active) return;
    if (!busy) setLangs(savedLangs());  // chosen on another page
    if (ctx.server === "ok") api.corrections().then((c) => setKeep(c.enabled)).catch(() => {});
  }, [active, ctx.server]); // eslint-disable-line react-hooks/exhaustive-deps
  function learn(line: Line, was: string) {
    if (!keep || !doc.file || !line.bbox || line.text === was) return;
    api.addCorrection(doc.file, doc.file.name, { page: page + 1, box: line.bbox, text: line.text, was, engine: doc.result?.engine ?? "", langs: langs.join(","), clean: shownClean })
      .catch((e) => ctx.toast(`The correction was not kept: ${(e as ApiError).message}`));
  }

  // Demo mode: #/read?sample=1 opens the bundled sample once the engine is ready (also used for screenshots).
  useEffect(() => {
    if (ctx.server === "ok" && !doc.file && /^#\/?(read)?\?(.*&)?sample=1/.test(location.hash)) sampleFile().then(open);
  }, [ctx.server]); // eslint-disable-line react-hooks/exhaustive-deps

  async function open(file: File) {
    const mine = ++job;
    setError(null);
    setPage(0);
    setPick("");
    setProgress(null);
    setBusy(false);
    setSeen({});
    asked.current = new Set();
    setArea(null);
    setEditing(null);
    setDoc({ file, preview: null, result: null });
    try {
      const preview = await api.preview(file, file.name, clean);
      if (mine !== job) return;  // another file was opened meanwhile
      setDoc({ file, preview, result: null });
      if (preview.page_count <= ASK_FIRST) await run(file, preview, false, parsePages("", preview.page_count)!);
    } catch (e) {
      if (mine === job) setError(e as ApiError);
    }
  }

  const cloud = ctx.engines.find((e) => e.name === engine.split(":")[0])?.cloud ?? false;
  const unread = unreadLangs(engine, langs, ctx.engines);

  // "Run again" with nothing changed means a real new read; after a change, a cached result is what the user wants.
  const settingsNow = JSON.stringify([engine, langs, refine, layout, clean, pick]);
  const shownWith = useRef<string | null>(null);
  const stop = useRef(false);
  const count = doc.preview?.page_count ?? 1;
  const chosen = parsePages(pick, count);
  /** Reads page by page, so results show as they come and Stop keeps what is there. add: keep the pages already read. */
  async function run(file = doc.file, preview = doc.preview, fresh = false, todo = chosen, add = false) {
    if (!file || !todo?.length || !cloudConsent(engine, ctx.engines)) return;
    if (!add && doc.result?.pages.some((p) => p.lines.some((l) => l.edited)) && !confirm("Reading again replaces the lines you edited. Continue?")) return;
    setArea(null);
    setEditing(null);
    setBusy(true);
    setError(null);
    const mine = ++job;
    stop.current = false;
    try {
      if ((preview?.clean ?? "") !== clean) preview = await api.preview(file, file.name, clean);
      let all: OcrResult | null = add ? doc.result : null;
      if (!add) setPage(todo.includes(page) ? page : todo[0]);
      if (!add && todo.length > 1) setDoc({ file, preview, result: null });
      const read: OcrResult["pages"] = [];
      let seconds = 0;
      for (const [i, n] of todo.entries()) {
        if (todo.length > 1) setProgress({ at: n, done: i, total: todo.length });
        const r = await api.ocr(file, file.name, { clean: clean || undefined, engine, langs: langs.join(","), refine_numbers: refine, layout: layout && hasLayout,
                                                   cache: fresh ? false : undefined, pages: String(n + 1) });
        if (mine !== job) return;
        read.push(...r.pages);
        seconds += r.seconds;
        all = !all ? r : rebuild({ ...all, engine: all.engine === r.engine ? r.engine : `${all.engine} + ${r.engine}`, seconds: all.seconds + r.seconds,
                                   pages: [...all.pages.filter((p) => p.index !== n), ...r.pages].sort((a, b) => a.index - b.index) });
        setDoc({ file, preview, result: all });
        if (stop.current) break;
      }
      const result = { ...all!, pages: read, seconds };
      shownWith.current = stop.current ? null : settingsNow;
      const cached = result.pages.length > 0 && result.pages.every((p) => p.cached);
      const stood = result.pages.filter((p) => p.fallback);
      ctx.toast(stood.length ? `${result.engine} failed on ${stood.length} page(s): ${stood[0].fallback!.split(" (")[0]} read ${stood.length > 1 ? "them" : "it"} instead`
        : cached ? `Read before with ${result.engine}: shown from the cache`
        : `Read ${result.pages.length} page(s) with ${result.engine} in ${result.seconds.toFixed(1)} s`);
    } catch (e) {
      if (mine !== job) return;
      const noEngine = (e as ApiError).noEngine;
      if (noEngine) setNeed(noEngine);
      else setError(e as ApiError);
    } finally {
      if (mine === job) { setBusy(false); setProgress(null); }
    }
  }

  const resultPage = doc.result?.pages.find((p) => p.index === page);
  const picture = (n: number) => seen[`${shownClean ?? ""}|${n}`] ?? doc.preview?.pages.find((p) => p.index === n);
  const shown = picture(page);
  // Fetch the page on screen and the next one when they are not here yet.
  useEffect(() => {
    const file = doc.file, preview = doc.preview;
    if (!file || !preview) return;
    for (const n of [page, page + 1]) {
      const key = `${preview.clean ?? ""}|${n}`;
      if (n >= preview.page_count || picture(n) || asked.current.has(key)) continue;
      asked.current.add(key);
      const at = asked.current;
      api.preview(file, file.name, preview.clean, [n]).then((r) => {
        if (at !== asked.current || !r.pages[0]) return; // another file is open now
        setSeen((s) => Object.fromEntries([...Object.entries(s).slice(-23), [key, r.pages[0]]]));
      }).catch((e) => setError(e as ApiError)).finally(() => at.delete(key));
    }
  }, [page, doc.file, doc.preview, seen]); // eslint-disable-line react-hooks/exhaustive-deps
  const stats = useMemo(() => {
    const lines = doc.result?.pages.flatMap((p) => p.lines) ?? [];
    const confs = lines.map((l) => l.confidence).filter((c): c is number => c != null);
    return { lines: lines.length, chars: doc.result?.text.length ?? 0,
             conf: confs.length ? confs.reduce((a, b) => a + b, 0) / confs.length : null,
             low: confs.filter((c) => c < LOW).length };
  }, [doc.result]);

  // ---- edit a line: double-click or ✎; Enter saves, Shift+Enter adds a line break, Esc cancels, empty deletes
  function startEdit(i: number) {
    if (!resultPage || busy) return;
    cancelled.current = false;
    setEditing(i);
    setDraft(resultPage.lines[i].text);
  }
  const cancelled = useRef(false);  // Esc removes the box, and the browser then reports that it lost the focus
  function saveEdit() {
    if (editing == null || !doc.result || cancelled.current) return;
    const i = editing;
    setEditing(null);
    const mineNow = resultPage?.lines ?? [];
    const line = mineNow[i];
    if (!line) return;
    const text = draft.trim();
    if (text === line.text) return;
    const lines = text
      ? mineNow.map((l, j) => (j === i ? { ...l, text, edited: true, confidence: null } : l))
      : mineNow.filter((_, j) => j !== i);
    const pages = doc.result.pages.map((p) => (p.index === page ? { ...p, lines } : p));
    setDoc({ ...doc, result: rebuild({ ...doc.result, pages }) });
    if (text) learn({ ...line, text }, line.text);
    ctx.toast(text ? "Line edited" : "Line deleted");
  }

  /** Jump to the next line that needs checking, across pages. */
  function nextLow() {
    const pages = doc.result?.pages ?? [];
    const start = Math.max(0, pages.findIndex((p) => p.index >= page));
    for (let k = 0; k <= pages.length; k++) {
      const p = (start + k) % pages.length;
      const from = k === 0 && hot != null ? hot + 1 : 0;
      const i = pages[p].lines.findIndex((l, j) => j >= from && isLow(l));
      if (i >= 0) {
        setPage(pages[p].index);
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
    const asked = { ...area, busy: true, error: undefined };
    setArea(asked);
    // The answer belongs to this box: not to another one, another page or another file chosen while it was read.
    const answer = (a: Partial<Area>) => setArea((now) => (now === asked ? { ...asked, busy: false, ...a } : now));
    try {
      const r = await api.ocrRegion(doc.file, doc.file.name, { engine: area.engine, langs: langs.join(","), page: page + 1, box: area.box, clean: shownClean });
      const lines = r.pages[0]?.lines ?? [];
      const text = lines.map((l) => l.text).join("\n");
      answer({ lines, text, target: guessTarget(text) });
    } catch (e) {
      answer({ error: (e as ApiError).message });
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
  const loose = () => (resultPage?.lines ?? []).map((l, i) => ({ l, i })).filter(({ l }) => !l.bbox);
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
    if (fresh.length === area.lines.length) fresh.forEach((l, i) => l.edited && learn(l, area.lines![i].text));
    const old = resultPage?.lines ?? [];
    const freshWords = words(fresh.map((l) => l.text).join(" "));
    const target = area.target ?? -1;
    if (target >= 0 && old[target]) {
      const freshText = fresh.map((l) => l.text).join(" ");
      const span = bestSpan(old[target].text, freshText);
      if (!span.whole) {  // only part of this line: swap those words, keep the rest of the line
        const text = [...span.toks.slice(0, span.start), freshText, ...span.toks.slice(span.end)].join(" ");
        const lines = old.map((l, i) => (i === target ? { ...l, text, edited: true, confidence: null } : l));
        const pages = doc.result.pages.map((p) => (p.index === page ? { ...p, lines } : p));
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
    const pages = doc.result.pages.map((p) => (p.index === page ? { ...p, lines } : p));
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
            <input type="file" accept={ACCEPT} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) open(f); e.target.value = ""; }} />
          </label>
        )}
        <EngineSelect value={engine} onChange={setEngine} engines={ctx.engines} models={ctx.models} modelServer={ctx.modelServer} onPack={ctx.pack} />
        <PromptButton engine={engine} engines={ctx.engines} toast={ctx.toast} />
        <LangPicker value={langs} onChange={(v) => { setLangs(v); saveLangs(v); }} />
        <OptionsMenu on={Number(refine) + Number(layout && hasLayout) + Number(!!clean)}>
          <label className="opt"><input type="checkbox" checked={refine} onChange={(e) => setRefine(e.target.checked)} />
            <span><b>Refine numbers</b><small>Reads lines with numbers a second time, enlarged. Slower, fixes digits.</small></span></label>
          <label className={`opt ${hasLayout ? "" : "off"}`}><input type="checkbox" disabled={!hasLayout} checked={layout && hasLayout} onChange={(e) => setLayout(e.target.checked)} />
            <span><b>Layout</b><small>{hasLayout ? "Labels titles, headers and tables, and fixes the reading order." : "Get paddle-layout in Models to use this."}</small></span></label>
          {ctx.addons.clean.length > 1 ? (
            <div className="opt"><span><b>Clean up the page first</b>
              <select className="select" value={clean} aria-label="Clean up" onChange={(e) => setClean(e.target.value)}>
                <option value="">No clean-up</option>
                {ctx.addons.clean.map((c) => <option key={c.name} value={c.name}>{c.label}</option>)}
              </select>
              <small>{ctx.addons.clean.find((c) => c.name === clean)?.hint}</small></span></div>
          ) : (
            <label className="opt"><input type="checkbox" checked={!!clean} onChange={(e) => setClean(e.target.checked ? "basic" : "")} />
              <span><b>Clean up</b><small>Straightens a crooked scan and darkens a faint one before reading.</small></span></label>
          )}
        </OptionsMenu>
        {count > 1 && <input className={`input pages ${chosen ? "" : "bad"}`} value={pick} disabled={busy} placeholder={`All ${count} pages`} aria-label="Pages to read"
                             title={`Pages to read, such as 1-3,5. Empty: all ${count}`} onChange={(e) => setPick(e.target.value)} />}
        <div className="spacer" />
        {cloud && <span className="badge accent" title="This engine uploads the page to an online service">cloud · page leaves this computer</span>}
        {progress && <button className="btn" onClick={() => { stop.current = true; setProgress({ ...progress, total: -1 }); }} disabled={progress.total < 0}><IconX /> {progress.total < 0 ? "Stopping …" : "Stop"}</button>}
        {!progress && <button className="btn primary" disabled={!doc.file || busy || !langs.length || !chosen}
                onClick={() => run(doc.file, doc.preview, !!doc.result && shownWith.current === settingsNow)}>
          {busy ? <span className="spin" /> : <IconPlay />} {doc.result ? "Run again" : count > 1 && chosen ? `Read ${chosen.length} page${chosen.length === 1 ? "" : "s"}` : "Read text"}
        </button>}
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
                <button className={`btn ghost ${picking ? "on" : ""}`} disabled={!resultPage || busy}
                        title="Drag a box around text to read just that area again, with any engine"
                        onClick={() => { setPicking(!picking); setArea(null); }}>
                  {picking ? "Drag over the text …" : "Re-read area"}
                </button>
                {doc.preview && doc.preview.page_count > 1 && (
                  <Pager page={page} count={doc.preview.page_count} onPage={(n) => { setPage(n); setHot(null); setArea(null); setEditing(null); }} />
                )}
              </div>
              {area && (
                <div className="area-bar">
                  <span>Re-read with</span>
                  <EngineSelect value={area.engine} onChange={(v) => setArea({ ...area, engine: v, busy: false, lines: null })} engines={ctx.engines} models={ctx.models} modelServer={ctx.modelServer} onPack={ctx.pack} />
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
                {progress && progress.total > 0 && (
                  <div className="reading"><span className="hint">Reading page {progress.at + 1} · {progress.done} of {progress.total} done</span>
                    <div className="bar" role="progressbar" aria-valuenow={progress.done} aria-valuemax={progress.total}><i style={{ width: `${(100 * progress.done) / progress.total}%` }} /></div></div>)}
                {!busy && doc.preview && count > 1 && !resultPage && (!doc.result || tab === "lines" || tab === "json") && (
                  <div className="unread"><b>{doc.result ? `Page ${page + 1} is not read yet` : `This document has ${count} pages`}</b>
                    <span className="hint">{doc.result ? "Read it on its own; the pages you have stay as they are." : "Read them all, or type the ones you need at the top, such as 1-3,5."}</span>
                    <div className="row"><button className="btn" onClick={() => run(doc.file, doc.preview, false, [page], !!doc.result)}>Read page {page + 1}</button></div></div>)}
                {busy && !resultPage && (!doc.result || progress) && Array.from({ length: 9 }, (_, i) => <div key={i} className="skeleton" style={{ width: `${60 + ((i * 37) % 35)}%` }} />)}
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
                                      if (e.key === "Escape") { cancelled.current = true; setEditing(null); }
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
                {doc.result && tab === "json" && <pre className="code">{JSON.stringify(resultPage ?? null, null, 2)}</pre>}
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

/** The switches most pages don't need, with room to say what each one does. The button counts the ones that are on. */
function OptionsMenu({ on, children }: { on: number; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => { if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close); document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  return (
    <div className="pop-wrap" ref={ref}>
      <button className={`btn ${on ? "on" : ""}`} aria-expanded={open} onClick={() => setOpen(!open)}>Options{on > 0 && ` · ${on} on`} <IconChevron /></button>
      {open && <div className="pop opt-pop" ref={fitPop}>{children}</div>}
    </div>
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
