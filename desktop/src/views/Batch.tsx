import { useEffect, useRef, useState } from "react";
import { saveLangs, savedLangs } from "../languages";
import { api, ApiError, cloudConsent, inTauri, native, saveFile } from "../api";
import { ACCEPT } from "../components/DropZone";
import { EngineSelect } from "../components/EngineSelect";
import { LangPicker } from "../components/LangPicker";
import { WatchPanel } from "../components/WatchPanel";
import { IconPlay, IconUpload, IconX } from "../components/icons";
import type { Ctx } from "../App";

type Format = "md" | "txt" | "json" | "pdf";
const EXT: Record<Format, string> = { md: "md", txt: "txt", json: "json", pdf: "ocr.pdf" };
interface Item { file: File; state: "waiting" | "reading" | "done" | "error"; note?: string }

/** The name of a file's result, without its ending. Files that would share one keep their own ending (scan.pdf and
 *  scan.png), and files with the very same name get a number, so no result replaces another. */
function resultName(names: string[], i: number): string {
  const stem = (n: string) => n.replace(/\.[^.]+$/, "").toLowerCase();
  if (names.filter((n) => stem(n) === stem(names[i])).length === 1) return names[i].replace(/\.[^.]+$/, "");
  const before = names.slice(0, i).filter((n) => n.toLowerCase() === names[i].toLowerCase()).length;
  return before ? `${names[i]} (${before + 1})` : names[i];
}

/** Read many files with one engine and save each result next to the others in one folder. Files go through the
 *  same /api/ocr call as the Read view; the engine never reads or writes folders by path. */
export function Batch({ ctx, active }: { ctx: Ctx; active: boolean }) {
  const [items, setItems] = useState<Item[]>([]);
  const [engine, setEngine] = useState("auto");
  const [langs, setLangs] = useState<string[]>(savedLangs);
  const [format, setFormat] = useState<Format>("md");
  const [folder, setFolder] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [over, setOver] = useState(false);
  useEffect(() => { if (active && !running) setLangs(savedLangs()); }, [active]); // eslint-disable-line react-hooks/exhaustive-deps -- chosen on another page
  const stop = useRef(false);

  const add = (files: FileList | File[]) => {
    const picked = [...files];  // now: the browser empties its list before React asks for the new state
    setItems((old) => [...old, ...picked.filter((f) => !old.some((o) => o.file.name === f.name && o.file.size === f.size && o.file.lastModified === f.lastModified))
      .map((file) => ({ file, state: "waiting" as const }))]);
  };

  async function pickFolder() {
    const { open } = await import("@tauri-apps/plugin-dialog");
    const dir = await open({ directory: true, title: "Save the results in …" });
    if (typeof dir === "string") setFolder(dir);
  }

  async function write(name: string, blob: Blob) {
    if (folder) {
      const sep = folder.includes("\\") ? "\\" : "/";
      await native("save_bytes", { path: `${folder}${sep}${name}`, data: Array.from(new Uint8Array(await blob.arrayBuffer())) });
    } else {
      await saveFile(name, blob, format.toUpperCase(), EXT[format].split(".").pop()!);
    }
  }

  async function run() {
    if (!cloudConsent(engine, ctx.engines)) return;
    setRunning(true);
    stop.current = false;
    const l = langs.join(",");
    for (let i = 0; i < items.length; i++) {
      if (stop.current) break;
      if (items[i].state === "done") continue;
      setItems((s) => s.map((it, j) => (j === i ? { ...it, state: "reading", note: undefined } : it)));
      const { file } = items[i];
      const stem = resultName(items.map((it) => it.file.name), i);
      try {
        const t = performance.now();
        let blob: Blob;
        if (format === "pdf") blob = await api.ocrPdf(file, file.name, { engine, langs: l });
        else {
          const r = await api.ocr(file, file.name, { engine, langs: l });
          const body = format === "md" ? r.markdown : format === "txt" ? r.text : JSON.stringify(r, null, 2);
          blob = new Blob([body], { type: "text/plain;charset=utf-8" });
        }
        await write(`${stem}.${EXT[format]}`, blob);
        const note = `${((performance.now() - t) / 1000).toFixed(1)} s`;
        setItems((s) => s.map((it, j) => (j === i ? { ...it, state: "done", note } : it)));
      } catch (e) {
        setItems((s) => s.map((it, j) => (j === i ? { ...it, state: "error", note: (e as ApiError).message ?? String(e) } : it)));
      }
    }
    setRunning(false);
    ctx.toast(stop.current ? "Stopped" : "Batch finished");
  }

  const done = items.filter((i) => i.state === "done").length;
  const failed = items.filter((i) => i.state === "error").length;
  const left = items.length - done;
  const blocked = !items.length ? "Add files first" : !left ? "All files are read" : !langs.length ? "Choose a language" : inTauri() && !folder ? "Choose where to save the results" : null;
  const input = <input type="file" multiple accept={ACCEPT} hidden onChange={(e) => { if (e.target.files) add(e.target.files); e.target.value = ""; }} />;

  return (
    <>
      <div className="topbar">
        <h1>Batch</h1>
        <span className="hint">{items.length ? <>{items.length} file{items.length === 1 ? "" : "s"} · {done} done{failed > 0 && <> · <b className="bad">{failed} failed</b></>}</>
          : "Read many files in one go"}</span>
        <div className="spacer" />
        {!running && blocked && items.length > 0 && <span className="hint">{blocked}</span>}
        {running
          ? <button className="btn" onClick={() => { stop.current = true; }}><IconX /> Stop after this file</button>
          : <button className="btn primary" disabled={!!blocked} onClick={run}><IconPlay /> {left ? `Read ${left} file${left === 1 ? "" : "s"}` : "Read files"}</button>}
      </div>
      <div className="content">
        <div className="work">
          <div className="stack">
            <section className="panel files" onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
                     onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}>
              <div className="panel-head"><h2>Files</h2>
                {items.length > 0 && <div className="row">
                  {!running && <button className="btn ghost" onClick={() => setItems([])}>Clear list</button>}
                  <label className="btn" tabIndex={0}><IconUpload /> Add more{input}</label></div>}
              </div>
              {running && <div className="bar" role="progressbar" aria-valuenow={done + failed} aria-valuemax={items.length}><i style={{ width: `${(100 * (done + failed)) / items.length}%` }} /></div>}
              {items.length === 0 ? (
                <label className={`drop batch-drop ${over ? "over" : ""}`}>
                  <IconUpload size={26} />
                  <b>Drop images and PDFs here</b>
                  <span className="hint">or click to choose them. Each result is saved as its own file.</span>
                  {input}
                </label>
              ) : (
                <div className={`batch-rows ${over ? "over" : ""}`}>
                  {items.map((it, i) => (
                    <div key={i} className={`batch-row ${it.state}`}>
                      <span className={`dot ${it.state === "done" ? "ok" : it.state === "error" ? "err" : it.state === "reading" ? "wait" : ""}`} />
                      <span className="name">{it.file.name}</span>
                      <span className="note" title={it.note}>{it.state === "reading" ? "reading …" : it.note ?? (it.state === "waiting" ? "waiting" : "")}</span>
                      {!running && <button className="btn ghost" title={`Remove ${it.file.name}`} onClick={() => setItems((s) => s.filter((_, j) => j !== i))}><IconX /></button>}
                    </div>
                  ))}
                </div>
              )}
            </section>
            <WatchPanel ctx={ctx} engine={engine} langs={langs} format={format} />
          </div>
          <aside className="panel opts">
            <h2>How to read them</h2>
            <div className="field"><label>Engine</label>
              <EngineSelect value={engine} onChange={setEngine} engines={ctx.engines} models={ctx.models} modelServer={ctx.modelServer} onPack={ctx.pack} /></div>
            <div className="field"><label>Languages in the documents</label>
              <LangPicker value={langs} onChange={(v) => { setLangs(v); saveLangs(v); }} /></div>
            <div className="field"><label htmlFor="batch-format">Save each result as</label>
              <select id="batch-format" className="select" value={format} onChange={(e) => setFormat(e.target.value as Format)}>
                <option value="md">Markdown</option><option value="txt">Plain text</option>
                <option value="json">JSON with boxes</option><option value="pdf">Searchable PDF</option>
              </select></div>
            {inTauri() && <div className="field"><label>Save the results in</label>
              <button className="btn" onClick={pickFolder} title={folder ?? undefined}><span className="ellipsis">{folder ?? "Choose a folder"}</span></button></div>}
            <span className="hint">The watched folder uses the same engine, languages and format, and keeps its results in a folder of its own.</span>
          </aside>
        </div>
      </div>
    </>
  );
}
