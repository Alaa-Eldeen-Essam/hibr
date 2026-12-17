import { useRef, useState } from "react";
import { IconUpload } from "./icons";

export const ACCEPT = ".pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp";

/** Full-panel drop target used when no document is open. */
export function DropZone({ onFile, onSample, title, text }: {
  onFile: (f: File) => void; onSample?: () => void; title: string; text: string;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <div
      className={`drop ${over ? "over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f) onFile(f); }}
    >
      <img src="/hibr-icon.svg" alt="" />
      <h2>{title}</h2>
      <p>{text}</p>
      <div className="row">
        <button className="btn primary" onClick={() => input.current?.click()}><IconUpload /> Choose a file</button>
        {onSample && <button className="btn" onClick={onSample}>Try the sample invoice</button>}
      </div>
      <span className="formats">PDF, PNG, JPG, TIFF, BMP, WebP · stays on this computer</span>
      <input ref={input} type="file" accept={ACCEPT} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
    </div>
  );
}

/** Load the bundled sample document as a File. */
export async function sampleFile(): Promise<File> {
  const blob = await (await fetch("/sample-invoice.png")).blob();
  return new File([blob], "sample-invoice.png", { type: "image/png" });
}
