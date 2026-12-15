"use client";
import { useRef, useState } from "react";
import { ACCEPT_ARTWORK, MAX_UPLOAD_MB, RASTER_EXTS, VECTOR_EXTS } from "@/lib/config";

export function fileExt(name: string): string {
  const i = name.lastIndexOf(".");
  return i === -1 ? "" : name.slice(i).toLowerCase();
}

export function Dropzone({ file, onFile, error }: { file: File | null; onFile: (f: File | null, error?: string) => void; error?: string | null }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  function take(f: File | undefined) {
    if (!f) return;
    const ext = fileExt(f.name);
    if (![...VECTOR_EXTS, ...RASTER_EXTS].includes(ext)) {
      onFile(null, "That file type isn't supported. Please use SVG, PDF, EPS, PNG or JPG.");
      return;
    }
    if (f.size > MAX_UPLOAD_MB * 1024 * 1024) {
      onFile(null, `That file is over ${MAX_UPLOAD_MB} MB. Please use a smaller file.`);
      return;
    }
    onFile(f);
  }

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          take(e.dataTransfer.files[0]);
        }}
        className={`dropzone flex rounded-[var(--radius-card)] flex-col items-center justify-center border border-dashed px-6 py-8 text-center ${over ? "border-navy bg-navy/5" : "border-muted bg-white"}`}
      >
        {file ? (
          <>
            <p className="font-semibold">{file.name}</p>
            <p className="text-sm text-muted">{file.size < 1024 * 1024 ? `${Math.max(1, Math.round(file.size / 1024))} KB` : `${(file.size / 1024 / 1024).toFixed(1)} MB`}</p>
            <div className="mt-3 flex gap-3">
              <button type="button" className="btn-secondary px-4 py-2" onClick={() => input.current?.click()}>Choose a Different File</button>
              <button type="button" className="px-2 py-2 text-sm font-semibold text-thread underline" onClick={() => onFile(null)}>Remove</button>
            </div>
          </>
        ) : (
          <>
            <p className="text-lg font-semibold">Drag your artwork here</p>
            <p className="mb-3 text-sm text-muted">SVG, PDF, EPS, PNG or JPG, up to {MAX_UPLOAD_MB} MB</p>
            <button type="button" className="btn-primary" onClick={() => input.current?.click()}>Upload Artwork</button>
          </>
        )}
        <input
          ref={input}
          type="file"
          accept={ACCEPT_ARTWORK}
          className="sr-only"
          aria-label="Upload artwork"
          onChange={(e) => {
            take(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>
      {error && <p role="alert" className="mt-2 text-sm font-semibold text-thread">{error}</p>}
    </div>
  );
}
