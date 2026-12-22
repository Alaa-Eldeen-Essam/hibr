import { useEffect, useState } from "react";
import { saveLangs, savedLangs } from "../languages";
import { api, ApiError, cloudConsent, type CompareRow } from "../api";
import { ACCEPT, DropZone, sampleFile } from "../components/DropZone";
import { engineOptions } from "../components/EngineSelect";
import { EnginePicker } from "../components/EnginePicker";
import { LangPicker } from "../components/LangPicker";
import { IconPlay, IconUpload } from "../components/icons";
import { LineText } from "../components/LineText";
import { Pager } from "../components/Pager";
import type { Ctx } from "../App";
import { unreadLangs, type DocState } from "./Read";

export function Compare({ ctx, doc, setDoc }: { ctx: Ctx; doc: DocState; setDoc: (d: DocState) => void }) {
  const options = engineOptions(ctx.engines, ctx.models, ctx.modelServer).filter((o) => o.value !== "auto");
  // Start with up to three engines that can read right now: their model is downloaded, or they need none.
  const [langs, setLangs] = useState<string[]>(savedLangs);
  const ready = () => options.filter((o) => o.group === "ready").map((o) => o.value)
    .filter((v) => !v.includes(":") && !unreadLangs(v, langs, ctx.engines).length).slice(0, 3);
  const [picked, setPicked] = useState<string[]>(ready);
  const [rows, setRows] = useState<CompareRow[] | null>(null);
  const [running, setRunning] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [autoRun, setAutoRun] = useState(false);

  // The engine list arrives after the first render: pick sensible defaults once it is there.
  const optionKey = options.map((o) => o.value).join();
  useEffect(() => {
    if (!picked.length && options.length) setPicked(ready());
  }, [optionKey, ctx.models.length]); // eslint-disable-line react-hooks/exhaustive-deps

  // Demo mode: #/compare?sample=1 opens the sample and compares the default engines.
  useEffect(() => {
    if (ctx.server === "ok" && !doc.file && /[?&]sample=1/.test(location.hash)) {
      setAutoRun(true);
      sampleFile().then(open);
    }
  }, [ctx.server]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (autoRun && doc.preview) { setAutoRun(false); run(); } }, [autoRun, doc.preview]); // eslint-disable-line react-hooks/exhaustive-deps

  async function open(file: File) {
    setRows(null);
    setDoc({ file, preview: null, result: null });
    try {
      setDoc({ file, preview: await api.preview(file, file.name), result: null });
    } catch (e) { setError((e as ApiError).message); }
  }

  const page = doc.preview?.pages[0]?.index ?? 0;
  async function turn(n: number) {
    if (!doc.file) return;
    setRows(null);
    try { setDoc({ ...doc, preview: await api.preview(doc.file, doc.file.name, "", [n]) }); }
    catch (e) { setError((e as ApiError).message); }
  }

  async function run() {
    if (!doc.file) return;
    if (!picked.every((p) => cloudConsent(p, ctx.engines))) return;
    setError(null);
    setRows([]);
    setRunning(picked);
    // One request per engine so each column appears as soon as its engine finishes.
    await Promise.all(picked.map(async (name) => {
      let row: CompareRow;
      try {
        [row] = await api.compare(doc.file!, doc.file!.name, [name], langs.join(","), page);
      } catch (e) { row = { engine: name, error: (e as ApiError).message }; }
      setRows((r) => [...(r ?? []), row]);
      setRunning((r) => r.filter((n) => n !== name));
    }));
  }

  const ok = (rows ?? []).filter((r) => !r.error);
  const fastest = ok.length > 1 ? ok.reduce((a, b) => (a.seconds! <= b.seconds! ? a : b)).engine : null;
  const ordered = picked.map((n) => rows?.find((r) => r.engine === n) ?? { engine: n });

  const choices = (
    <>
      <div className="field"><label>Engines</label>
        <EnginePicker options={options} value={picked} onChange={setPicked} langs={langs} engines={ctx.engines}
                      onGet={(name) => {
                        if (!ctx.engines.find((e) => e.name === name)?.installed) { ctx.pack(name.split("-")[0]); return; }
                        ctx.go("models");
                        ctx.toast(`Get ${name} in Models: its model is not downloaded yet`);
                      }} /></div>
      <div className="field"><label>Languages in the document</label>
        <LangPicker value={langs} onChange={(v) => { setLangs(v); saveLangs(v); }} /></div>
    </>
  );

  return (
    <>
      <div className="topbar">
        <h1>Compare</h1>
        <span className="hint">One page, several engines, side by side</span>
        <div className="spacer" />
        <button className="btn primary" disabled={!doc.file || !picked.length || running.length > 0} onClick={run}>
          {running.length ? <span className="spin" /> : <IconPlay />} Compare {picked.length} engine{picked.length === 1 ? "" : "s"}
        </button>
      </div>
      <div className="content">
        {error && <div className="banner err">{error}</div>}
        {!doc.file ? (
          <div className="work tall">
          <DropZone title="Compare engines on one document" onFile={open} onSample={async () => open(await sampleFile())}
                    text="Run several OCR engines on the same page and see their text and speed side by side." />
          <aside className="panel opts"><h2>What to compare</h2>{choices}</aside>
          </div>
        ) : (
          <>
            <div className="panel cmp-doc">
              {doc.preview ? <img src={`data:image/png;base64,${doc.preview.pages[0].png}`} alt="" /> : <div className="skeleton" />}
              <div className="stack">
                <div className="panel-head">
                  <div><h2 className="ellipsis" title={doc.file.name}>{doc.file.name}</h2>{(doc.preview?.page_count ?? 1) > 1 && <div className="cmp-pages"><Pager page={page} count={doc.preview!.page_count} onPage={turn} disabled={running.length > 0} />
                      <span className="hint">The engines read this page</span></div>}</div>
                  <label className="btn" tabIndex={0}><IconUpload /> Another file
                    <input type="file" accept={ACCEPT} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) open(f); e.target.value = ""; }} /></label>
                </div>
                {choices}
                <span className="hint">Times include loading the model the first time.</span>
              </div>
            </div>
            {rows && (
              <div className="cmp-grid">
                {ordered.map((r) => (
                  <div key={r.engine} className="card">
                    <div className="card-head">
                      <b>{r.engine}</b>
                      {"seconds" in r && r.seconds != null && <span className="badge">{r.seconds.toFixed(1)} s</span>}
                      {r.engine === fastest && <span className="badge good">fastest</span>}
                      {r.error && <span className="badge" style={{ color: "var(--bad)" }}>failed</span>}
                    </div>
                    <div className="card-body lines">
                      {running.includes(r.engine) && Array.from({ length: 7 }, (_, i) => <div key={i} className="skeleton" style={{ width: `${55 + ((i * 29) % 40)}%` }} />)}
                      {r.error && <div className="ln" style={{ color: "var(--bad)" }}>{r.error}
                        {/hibr pull (\S+)/.test(r.error) && <div style={{ marginTop: 10 }}>
                          <button className="btn" onClick={() => ctx.pull(/hibr pull (\S+)/.exec(r.error!)![1])}>Get the model</button></div>}
                      </div>}
                      {r.pages?.[0]?.lines.map((l, i) => <div key={i} className="ln"><LineText text={l.text} /></div>)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
}
