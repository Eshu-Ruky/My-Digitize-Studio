"use client";
import Link from "next/link";
import { useRef } from "react";
import { useUploadProcessor } from "@/hooks/useUploadProcessor";
import { ACCEPT_ARTWORK, MAX_UPLOAD_MB } from "@/lib/config";

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" className="size-5" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5" />
      <path d="M3.5 14v4.5A2.5 2.5 0 0 0 6 21h12a2.5 2.5 0 0 0 2.5-2.5V14" />
    </svg>
  );
}

/**
 * The hero's two actions. The upload button checks the file in the browser, then hands it
 * to the order form. A file can also be dropped anywhere on this block.
 */
export function HeroUpload() {
  const input = useRef<HTMLInputElement>(null);
  const { state, progress, error, summary, ingest, dragProps, handOff, reset } = useUploadProcessor();
  const busy = state === "UPLOADING" || state === "PROCESSING";

  return (
    <div {...dragProps} data-state={state} className="hero-upload">
      {state === "SUCCESS" && summary ? (
        <div aria-live="polite">
          <p className="flex items-center gap-2 font-medium text-ink">
            <svg viewBox="0 0 20 20" className="size-5 shrink-0 text-emerald" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" d="m4 10.5 4 4 8-9" /></svg>
            <span className="truncate">{summary.name}</span>
            <span className="num shrink-0 text-sm text-slate-ink">{summary.sizeLabel}</span>
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
            <button type="button" onClick={handOff} className="hero-cta">Continue: size, format and price</button>
            <button type="button" onClick={reset} className="link min-h-11 text-ink-2">Choose another file</button>
          </div>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap gap-3">
            <button type="button" onClick={() => input.current?.click()} disabled={busy} className="hero-cta max-sm:w-full">
              <UploadIcon />
              {state === "UPLOADING" ? `Reading your file… ${progress}%` : state === "PROCESSING" ? "Checking your file…" : state === "DRAGGING" ? "Drop it here" : "Upload your artwork"}
            </button>
            <Link href="/#studio" className="hero-cta-2 max-sm:w-full">Type a name instead</Link>
          </div>
          <p className="mt-3 text-sm text-slate-ink">
            SVG, PDF, EPS, PNG or JPG, up to {MAX_UPLOAD_MB} MB. You can also drop a file here.
          </p>
          {state === "ERROR" && error && <p role="alert" className="mt-2 font-medium text-error">{error}</p>}
        </>
      )}
      <input
        ref={input}
        type="file"
        accept={ACCEPT_ARTWORK}
        className="sr-only"
        aria-label="Upload your artwork"
        tabIndex={-1}
        onChange={(e) => {
          void ingest(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
    </div>
  );
}
