import { useEffect, useState } from "react";

/** ‹ Page [n] of N ›. page counts from 0; type a number to jump. */
export function Pager({ page, count, onPage, disabled }: { page: number; count: number; onPage: (n: number) => void; disabled?: boolean }) {
  const [text, setText] = useState(String(page + 1));
  useEffect(() => setText(String(page + 1)), [page]);
  const go = () => {
    const n = Math.round(Number(text));
    if (n >= 1 && n <= count) { if (n - 1 !== page) onPage(n - 1); } else setText(String(page + 1));
  };
  return (
    <div className="pager">
      <button className="btn ghost" aria-label="Previous page" disabled={disabled || page === 0} onClick={() => onPage(page - 1)}>‹</button>
      Page <input className="input" inputMode="numeric" aria-label="Page number" disabled={disabled} value={text} style={{ width: `${String(count).length + 3}ch` }}
                  onChange={(e) => setText(e.target.value)} onBlur={go} onKeyDown={(e) => e.key === "Enter" && go()} /> of {count}
      <button className="btn ghost" aria-label="Next page" disabled={disabled || page + 1 >= count} onClick={() => onPage(page + 1)}>›</button>
    </div>
  );
}

/** "1-3,5" as page numbers counted from 0, in order; every page when empty; null when it makes no sense for this document. */
export function parsePages(text: string, count: number): number[] | null {
  if (!text.trim()) return Array.from({ length: count }, (_, i) => i);
  const out = new Set<number>();
  for (const part of text.split(/[,;\s]+/).filter(Boolean)) {
    const m = /^(\d+)(?:[-–](\d+))?$/.exec(part);
    if (!m) return null;
    const a = Number(m[1]), b = Number(m[2] ?? m[1]);
    if (a < 1 || b < a || b > count) return null;
    for (let n = a; n <= b; n++) out.add(n - 1);
  }
  return [...out].sort((a, b) => a - b);
}
