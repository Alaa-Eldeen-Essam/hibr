import { fitPop } from "./fitPop";
import { useEffect, useRef, useState } from "react";
import { LANGUAGES, langName, langRows } from "../languages";
import { IconChevron, IconGlobe } from "./icons";

/**
 * Searchable language picker. Without `allowed`: the common languages, any ISO code can be typed in.
 * With `allowed`: only those codes (what one model reads); `single` keeps one choice.
 */
export function LangPicker({ value, onChange, allowed, single, placeholder = "Languages", hint }: {
  value: string[]; onChange: (v: string[]) => void; allowed?: string[]; single?: boolean; placeholder?: string; hint?: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const toggle = (code: string) => {
    if (single) { onChange(value[0] === code ? [] : [code]); setOpen(false); return; }
    onChange(value.includes(code) ? value.filter((c) => c !== code) : [...value, code]);
  };
  const query = q.trim().toLowerCase();
  const rows = allowed ? langRows(allowed) : LANGUAGES;
  // Matches by code or name; names that start with the search come first ("hin" -> Hindi before Chinese).
  const starts = (l: { code: string; name: string }) => l.code === query || l.name.toLowerCase().startsWith(query);
  const list = rows.filter((l) => !query || l.code.startsWith(query) || l.name.toLowerCase().includes(query) || (l.native && l.native.includes(q.trim())))
    .sort((a, b) => (query ? Number(starts(b)) - Number(starts(a)) : 0));
  const custom = !allowed && /^[a-z]{2,3}(-[a-z]{2})?$/.test(query) && !LANGUAGES.some((l) => l.code === query) ? query : null;

  return (
    <div className="pop-wrap" ref={ref}>
      <button className="btn" onClick={() => setOpen(!open)} title="Languages in the document">
        <IconGlobe />
        {value.length ? value.map(langName).join(" + ") : placeholder}
        <IconChevron />
      </button>
      {open && (
        <div className="pop" ref={fitPop}>
          <input className="input" autoFocus placeholder="Search, or type a code (e.g. sv)" value={q} onChange={(e) => setQ(e.target.value)} />
          {custom && (
            <div className="lang-row" onClick={() => { toggle(custom); setQ(""); }}>
              <input type="checkbox" readOnly checked={value.includes(custom)} /> <code>{custom}</code> Add “{custom}”
            </div>
          )}
          {list.map((l) => (
            <div key={l.code} className="lang-row" onClick={() => toggle(l.code)}>
              <input type={single ? "radio" : "checkbox"} readOnly checked={value.includes(l.code)} />
              <code>{l.code}</code>
              {l.name}
              <span className="native" dir={"rtl" in l && l.rtl ? "rtl" : "ltr"}>{l.native}</span>
            </div>
          ))}
          <div className="hint" style={{ padding: "8px 10px 2px" }}>
            {hint ?? "Pick every language in the document. Engines read 80–100+ languages; Hibr tells you if a model is missing."}
          </div>
        </div>
      )}
    </div>
  );
}
