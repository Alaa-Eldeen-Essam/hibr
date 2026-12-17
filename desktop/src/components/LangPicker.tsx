import { useEffect, useRef, useState } from "react";
import { LANGUAGES, langName } from "../languages";
import { IconChevron, IconGlobe } from "./icons";

/** Multi-select language picker: chips for the chosen languages, a searchable list, any ISO code allowed. */
export function LangPicker({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const toggle = (code: string) =>
    onChange(value.includes(code) ? value.filter((c) => c !== code) : [...value, code]);
  const query = q.trim().toLowerCase();
  const list = LANGUAGES.filter((l) => !query || l.code.startsWith(query) || l.name.toLowerCase().includes(query) || l.native.includes(q.trim()));
  const custom = /^[a-z]{2,3}(-[a-z]{2})?$/.test(query) && !LANGUAGES.some((l) => l.code === query) ? query : null;

  return (
    <div className="pop-wrap" ref={ref}>
      <button className="btn" onClick={() => setOpen(!open)} title="Languages in the document">
        <IconGlobe />
        {value.length ? value.map(langName).join(" + ") : "Languages"}
        <IconChevron />
      </button>
      {open && (
        <div className="pop">
          <input className="input" autoFocus placeholder="Search, or type a code (e.g. sv)" value={q} onChange={(e) => setQ(e.target.value)} />
          {custom && (
            <div className="lang-row" onClick={() => { toggle(custom); setQ(""); }}>
              <input type="checkbox" readOnly checked={value.includes(custom)} /> <code>{custom}</code> Add “{custom}”
            </div>
          )}
          {list.map((l) => (
            <div key={l.code} className="lang-row" onClick={() => toggle(l.code)}>
              <input type="checkbox" readOnly checked={value.includes(l.code)} />
              <code>{l.code}</code>
              {l.name}
              <span className="native" dir={l.rtl ? "rtl" : "ltr"}>{l.native}</span>
            </div>
          ))}
          <div className="hint" style={{ padding: "8px 10px 2px" }}>
            Pick every language in the document. Engines read 80–100+ languages; Hibr tells you if a model is missing.
          </div>
        </div>
      )}
    </div>
  );
}
