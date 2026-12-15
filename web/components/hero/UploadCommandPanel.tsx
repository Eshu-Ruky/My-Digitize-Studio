"use client";
import Link from "next/link";
import { useRef } from "react";
import { useUploadProcessor } from "@/hooks/useUploadProcessor";
import { ACCEPT_ARTWORK, FORMATS, MACHINE_BRANDS, MAX_UPLOAD_MB } from "@/lib/config";

const PILLS = [".SVG", ".PDF", ".EPS"];
const EXPORTS = FORMATS.map((f) => f.label).join(", ");

function Sparkle() {
  return (
    <svg viewBox="0 0 16 16" className="size-3.5 text-periwinkle" aria-hidden="true">
      <path fill="currentColor" d="M8 0c.5 4.2 3.8 7.5 8 8-4.2.5-7.5 3.8-8 8-.5-4.2-3.8-7.5-8-8 4.2-.5 7.5-3.8 8-8Z" />
    </svg>
  );
}

function UploadIcon({ className = "size-5" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5" />
      <path d="M3.5 14v4.5A2.5 2.5 0 0 0 6 21h12a2.5 2.5 0 0 0 2.5-2.5V14" />
    </svg>
  );
}

/** Frosted command panel: the pitch, a drop zone that checks the file in the browser, and the two actions. */
export function UploadCommandPanel() {
  const input = useRef<HTMLInputElement>(null);
  const { state, progress, error, summary, ingest, dragProps, handOff, reset } = useUploadProcessor();
  const browse = () => input.current?.click();
  const busy = state === "UPLOADING" || state === "PROCESSING";

  return (
    <div className="rounded-2xl border border-white/10 bg-[rgba(17,22,33,0.82)] p-6 shadow-[0_24px_80px_rgba(0,0,0,0.65)] backdrop-blur-xl sm:p-8 xl:p-7">
      <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-periwinkle/25 bg-[#171E2E]/90 px-3.5 py-1.5 text-[0.625rem] leading-none font-semibold tracking-[0.12em] text-slate-200 uppercase">
        <Sparkle />
        Industrial vector-to-stitch engine
      </p>
      <h1 className="mb-4 max-w-none text-[1.85rem] leading-[1.12] font-bold tracking-[-0.03em] sm:text-[2.5rem] xl:text-[2.35rem]">
        Convert flat vector logos to{" "}
        <span className="hero-gradient-text">embroidered logos, instantly.</span>
      </h1>
      <p className="mb-6 max-w-[44ch] text-[0.9375rem] leading-relaxed text-slate-300/90">
        Upload your flat SVG, PDF or EPS brand logo. We digitize it into a dense, production-ready embroidery file
        ({EXPORTS}) with 3D puff, satin columns and tatami fills.
      </p>

      {/* Drop zone */}
      <div
        {...dragProps}
        data-state={state}
        onClick={() => !busy && state !== "SUCCESS" && browse()}
        className="hero-dropzone mb-5 cursor-pointer rounded-xl p-5 text-center"
      >
        {state === "UPLOADING" || state === "PROCESSING" ? (
          <div aria-live="polite">
            <p className={`text-sm font-medium text-ink ${state === "PROCESSING" ? "animate-pulse" : ""}`}>
              {state === "UPLOADING" ? `Reading file… ${progress}%` : "Analyzing Bézier paths…"}
            </p>
            <div className="mx-auto mt-3 h-1.5 max-w-xs overflow-hidden rounded-full bg-white/10">
              <div
                className={`h-full rounded-full bg-gold ${state === "PROCESSING" ? "hero-progress-sweep" : ""}`}
                style={{ width: state === "PROCESSING" ? "100%" : `${progress}%`, transition: "width 200ms linear" }}
              />
            </div>
          </div>
        ) : state === "SUCCESS" && summary ? (
          <div aria-live="polite">
            <p className="flex items-center justify-center gap-2 text-sm font-semibold text-ink">
              <svg viewBox="0 0 20 20" className="size-4 text-emerald" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" d="m4 10.5 4 4 8-9" /></svg>
              <span className="truncate">{summary.name}</span>
            </p>
            <p className="num mt-1 text-xs text-slate-400">
              {summary.sizeLabel}
              {summary.shapes !== undefined && ` · ${summary.shapes.toLocaleString()} shapes · ${summary.nodes!.toLocaleString()} nodes`}
            </p>
            <div className="mt-3 flex flex-wrap justify-center gap-2">
              <button type="button" onClick={(e) => { e.stopPropagation(); handOff(); }} className="inline-flex min-h-11 cursor-pointer items-center rounded-lg bg-gold px-4 text-sm font-semibold text-gold-ink hover:bg-gold-hover">
                Continue: size, format and price
              </button>
              <button type="button" onClick={(e) => { e.stopPropagation(); reset(); }} className="min-h-11 cursor-pointer px-3 text-sm font-medium text-slate-300 underline-offset-4 hover:text-ink hover:underline">
                Choose another
              </button>
            </div>
          </div>
        ) : (
          <>
            <UploadIcon className="mx-auto mb-2 size-7 text-gold" />
            <p className="text-[0.9375rem] font-medium text-ink">
              {state === "DRAGGING" ? "Drop it to check the file" : (
                <>Drag &amp; Drop SVG Logo Here or{" "}
                  <button type="button" onClick={(e) => { e.stopPropagation(); browse(); }} className="cursor-pointer font-medium text-gold underline-offset-4 hover:underline">Browse Files</button>
                </>
              )}
            </p>
            <p className="mt-3 flex flex-wrap items-center justify-center gap-1.5 text-xs text-slate-400">
              {PILLS.map((p) => (
                <span key={p} className="rounded border border-gold/20 bg-gold/12 px-1.5 py-0.5 font-mono text-[0.625rem] text-gold">{p}</span>
              ))}
              <span aria-hidden="true">•</span>
              <span>Max {MAX_UPLOAD_MB}MB</span>
            </p>
            {state === "ERROR" && error && <p role="alert" className="mt-3 text-sm font-medium text-error">{error}</p>}
          </>
        )}
        <input
          ref={input}
          type="file"
          accept={ACCEPT_ARTWORK}
          className="sr-only"
          aria-label="Upload vector logo"
          tabIndex={-1}
          onChange={(e) => {
            void ingest(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={browse}
          disabled={busy}
          className="inline-flex min-h-12 grow cursor-pointer items-center justify-center gap-2 rounded-lg bg-gold px-5 py-3.5 text-center sm:whitespace-nowrap text-sm font-semibold text-gold-ink shadow-[0_0_24px_rgba(243,211,138,0.18)] transition-all hover:bg-gold-hover disabled:cursor-wait disabled:opacity-70"
        >
          <UploadIcon className="size-4" />
          Upload Vector Logo (SVG, PDF, EPS)
        </button>
        <Link
          href="/#studio"
          className="inline-flex min-h-12 grow items-center justify-center rounded-lg border whitespace-nowrap border-white/15 bg-[#181F2C]/90 px-5 py-3.5 text-sm font-medium text-ink no-underline transition-all hover:bg-[#222B3D]"
        >
          Explore Sandbox
        </Link>
      </div>

      <p className="mt-5 flex items-start gap-2 border-t border-white/[0.08] pt-4 text-xs leading-relaxed text-slate-400">
        <svg viewBox="0 0 20 20" className="mt-px size-3.5 shrink-0 text-emerald" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" d="m4 10.5 4 4 8-9" /></svg>
        <span>Exports to {MACHINE_BRANDS.join(" • ")} • Free stitch preview before you pay</span>
      </p>
    </div>
  );
}
