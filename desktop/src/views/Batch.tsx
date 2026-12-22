import { useRef, useState } from "react";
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

/** Read many files with one engine and save each result next to the others in one folder. Files go through the
 *  same /api/ocr call as the Read view; the engine never reads or writes folders by path. */
export function Batch({ ctx }: { ctx: Ctx }) {
  const [items, setItems] = useState<Item[]>([]);
  const [engine, setEngine] = useState("auto");
  const [langs, setLangs] = useState<string[]>(savedLangs);
  const [format, setFormat] = useState<Format>("md");
  const [folder, setFolder] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const stop = useRef(false);

  const add = (files: FileList | File[]) =>
    setItems((old) => [...old, ...[...files].filter((f) => !old.some((o) => o.file.name === f.name && o.file.size === f.size))
      .map((file) => ({ file, state: "waiting" as const }))]);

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
      const stem = file.name.replace(/\.[^.]+$/, "");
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
  const needFolder = inTauri() && !folder;

  return (
    <>
      <div className="topbar">
        <h1>Batch</h1>
        <EngineSelect value={engine} onChange={setEngine} engines={ctx.engines} models={ctx.models} modelServer={ctx.modelServer} onPack={ctx.pack} />
        <LangPicker value={langs} onChange={(v) => { setLangs(v); saveLangs(v); }} />
        <select className="select" value={format} onChange={(e) => setFormat(e.target.value as Format)} title="Save each result as">
          <option value="md">Markdown</option><option value="txt">Plain text</option>
          <option value="json">JSON with boxes</option><option value="pdf">Searchable PDF</option>
        </select>
        {inTauri() && <button className="btn" onClick={pickFolder} title={folder ?? "Choose where the results go"}>
          {folder ? `→ ${folder.split(/[\\/]/).pop()}` : "Choose output folder"}</button>}
        <div className="spacer" />
        {running
          ? <button className="btn" onClick={() => { stop.current = true; }}><IconX /> Stop after this file</button>
          : <button className="btn primary" disabled={!items.length || needFolder || !langs.length || done + failed === items.length && done === items.length}
                    onClick={run}><IconPlay /> Read {items.length - done} file{items.length - done === 1 ? "" : "s"}</button>}
      </div>
      <div className="content">
        <label className="drop batch-drop" onDragOver={(e) => e.preventDefault()}
               onDrop={(e) => { e.preventDefault(); add(e.dataTransfer.files); }}>
          <IconUpload size={22} />
          <b>Add images and PDFs</b>
          <span className="hint">Drop files here or click to choose. Each result is saved as its own file{folder ? ` in ${folder}` : ""}.</span>
          <input type="file" multiple accept={ACCEPT} hidden onChange={(e) => { if (e.target.files) add(e.target.files); e.target.value = ""; }} />
        </label>
        {items.length > 0 && (
          <div className="batch-list">
            <div className="batch-sum">
              <b>{items.length}</b> files · <b>{done}</b> done{failed > 0 && <> · <b style={{ color: "var(--bad)" }}>{failed}</b> failed</>}
              <div className="spacer" style={{ flex: 1 }} />
              {!running && <button className="btn ghost" onClick={() => setItems([])}>Clear list</button>}
            </div>
            {items.map((it, i) => (
              <div key={i} className={`batch-row ${it.state}`}>
                <span className={`dot ${it.state === "done" ? "ok" : it.state === "error" ? "err" : it.state === "reading" ? "wait" : ""}`} />
                <span className="name">{it.file.name}</span>
                <span className="note" title={it.note}>{it.state === "reading" ? "reading …" : it.note ?? ""}</span>
                {!running && it.state !== "reading" &&
                  <button className="btn ghost" title="Remove" onClick={() => setItems((s) => s.filter((_, j) => j !== i))}><IconX /></button>}
              </div>
            ))}
          </div>
        )}
        <WatchPanel ctx={ctx} engine={engine} langs={langs} format={format} />
      </div>
    </>
  );
}
