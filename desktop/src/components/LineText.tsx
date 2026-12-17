/** One OCR line. Markdown table blocks (| a | b |) are drawn as a real table; each cell picks its own direction. */
export function LineText({ text }: { text: string }) {
  const rows = text.split("\n");
  if (rows.length > 1 && rows.every((r) => r.trim().startsWith("|"))) {
    const cells = rows
      .filter((r) => !/^\|\s*:?-+/.test(r.trim()))
      .map((r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
    const [head, ...body] = cells;
    return (
      <table className="ocr-table">
        <thead><tr>{head.map((c, i) => <th key={i} dir="auto">{c}</th>)}</tr></thead>
        <tbody>{body.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} dir="auto">{c}</td>)}</tr>)}</tbody>
      </table>
    );
  }
  return <>{text}</>;
}
