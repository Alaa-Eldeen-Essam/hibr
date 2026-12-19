import { useEffect, useRef, useState } from "react";
import type { EngineInfo } from "../api";
import { GROUP_LABEL, type EngineOption } from "./EngineSelect";
import { IconChevron, IconX } from "./icons";
import { unreadLangs } from "../views/Read";
import { langName } from "../languages";

/**
 * Pick several engines (Compare): the picked ones as small chips, and a grouped, searchable list behind one button.
 * Engines that cannot read the chosen languages, or still need a download, are shown greyed with the reason.
 */
export function EnginePicker({ options, value, onChange, langs, engines, onGet }: {
  options: EngineOption[]; value: string[]; onChange: (v: string[]) => void; langs: string[]; engines: EngineInfo[];
  onGet: (engine: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const toggle = (v: string) => onChange(value.includes(v) ? value.filter((x) => x !== v) : [...value, v]);
  const query = q.trim().toLowerCase();
  const shown = options.filter((o) => !query || o.value.toLowerCase().includes(query) || (o.note ?? "").includes(query));

  return (
    <div className="engine-picker" ref={ref}>
      {value.map((v) => (
        <span key={v} className="chip on">{v}{options.find((o) => o.value === v)?.group === "cloud" && " ☁"}
          <button className="chip-x" title={`Remove ${v}`} onClick={() => toggle(v)}><IconX size={12} /></button></span>
      ))}
      <div className="pop-wrap">
        <button className="btn" onClick={() => setOpen(!open)}>{value.length ? "Engines" : "Choose engines"} <IconChevron /></button>
        {open && (
          <div className="pop engine-pop">
            <input className="input" autoFocus placeholder="Search engines" value={q} onChange={(e) => setQ(e.target.value)} />
            {(["ready", "cloud", "download"] as const).map((g) => {
              const items = shown.filter((o) => o.group === g);
              if (!items.length) return null;
              return (
                <div key={g}>
                  <div className="pop-group">{GROUP_LABEL[g]}</div>
                  {items.map((o) => {
                    const unread = g === "download" ? [] : unreadLangs(o.value, langs, engines);
                    const off = g === "download" || unread.length > 0;
                    return (
                      <div key={o.value} className={`lang-row ${off ? "off" : ""}`} onClick={() => !off && toggle(o.value)}
                           title={unread.length ? `Cannot read ${unread.map(langName).join(", ")}` : o.note}>
                        <input type="checkbox" readOnly disabled={off} checked={value.includes(o.value)} />
                        <span className="grow">{o.value}</span>
                        {unread.length > 0 && <span className="hint">no {unread.map(langName).join(", ")}</span>}
                        {g === "download" && <button className="btn ghost" onClick={(e) => { e.stopPropagation(); setOpen(false); onGet(o.value); }}>Get</button>}
                        {g !== "download" && !unread.length && o.note && <span className="hint">{o.note}</span>}
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
