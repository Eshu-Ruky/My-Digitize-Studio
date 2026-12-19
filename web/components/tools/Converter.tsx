"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { api, type ConvertResult } from "@/lib/api";
import { ACCEPT_STITCH, FORMATS, STITCH_READ_EXTS, TOOL_KEEP_HOURS, TOOL_MAX_UPLOAD_MB, type FormatId } from "@/lib/config";
import { MM_PER_IN } from "@/lib/units";

const OPENS = STITCH_READ_EXTS.map((e) => e.slice(1).toUpperCase());
const OPENS_TEXT = `${OPENS.slice(0, -1).join(", ")} or ${OPENS[OPENS.length - 1]}`;

function extOf(name: string): string {
  const i = name.lastIndexOf(".");
  return i === -1 ? "" : name.slice(i).toLowerCase();
}
const count = (n: number) => n.toLocaleString("en-US");
const fileSize = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
const firstOther = (ext: string): FormatId => (FORMATS.find((f) => `.${f.id}` !== ext) ?? FORMATS[0]).id;

function DownloadIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14" />
    </svg>
  );
}

/**
 * Stitch file in, the same stitches out in another machine format. Converting and the
 * preview are open to everyone; the download asks for a free account.
 */
export function Converter() {
  const { user, openAuth } = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [target, setTarget] = useState<FormatId>(FORMATS[0].id);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ConvertResult | null>(null);
  /** What the visitor asked to download before signing in. */
  const wanted = useRef<"file" | "sheet" | null>(null);

  function take(f: File | undefined) {
    if (!f) return;
    setResult(null);
    const ext = extOf(f.name);
    if (!STITCH_READ_EXTS.includes(ext)) {
      setFile(null);
      setError(`That isn't a stitch file we can open yet. Please use a ${OPENS_TEXT} file.`);
      return;
    }
    if (f.size > TOOL_MAX_UPLOAD_MB * 1024 * 1024) {
      setFile(null);
      setError(`That file is over ${TOOL_MAX_UPLOAD_MB} MB. Please use a smaller file.`);
      return;
    }
    setError(null);
    setFile(f);
    if (`.${target}` === ext) setTarget(firstOther(ext));
  }

  function reset() {
    setFile(null);
    setResult(null);
    setError(null);
    if (input.current) input.current.value = "";
  }

  async function convert() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await api.convertStitchFile(file, target));
    } catch (e) {
      setError(e instanceof Error ? e.message : "The conversion didn't work. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  const fetchFile = useCallback(async (id: string, sheet: boolean) => {
    setDownloading(true);
    setError(null);
    try {
      const { url } = await api.downloadToolFile(id, sheet);
      window.location.assign(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The download didn't work. Please try again.");
    } finally {
      setDownloading(false);
    }
  }, []);

  function download(sheet: boolean) {
    if (!result) return;
    if (!user) {
      wanted.current = sheet ? "sheet" : "file";
      openAuth("Sign in to download your converted file. It's free.");
      return;
    }
    void fetchFile(result.id, sheet);
  }

  // Signed in from the prompt above: carry on with the download they asked for.
  const resultId = result?.id ?? null;
  useEffect(() => {
    if (!user || !resultId || !wanted.current) return;
    const sheet = wanted.current === "sheet";
    wanted.current = null;
    void fetchFile(resultId, sheet);
  }, [user, resultId, fetchFile]);

  const sourceExt = file ? extOf(file.name) : "";
  const format = FORMATS.find((f) => f.id === target) ?? FORMATS[0];

  return (
    <>
      <div className="container grid gap-[var(--gap-columns)] lg:grid-cols-12">
        <div className="card flex flex-col gap-6 p-5 sm:p-7 lg:col-span-4">
          <div>
            <h2 className="tool-label">Your file</h2>
            {file ? (
              <div className="tool-file">
                <span className="tool-ext">{sourceExt.toUpperCase()}</span>
                <div className="min-w-0">
                  <p className="truncate font-medium">{file.name}</p>
                  {result ? (
                    <p className="num text-sm text-muted">
                      {result.source.width_mm.toFixed(1)} × {result.source.height_mm.toFixed(1)} mm
                      <br />
                      {count(result.source.stitches)} stitches · {result.source.color_stops} {result.source.color_stops === 1 ? "color" : "colors"}
                    </p>
                  ) : (
                    <p className="num text-sm text-muted">{fileSize(file.size)}</p>
                  )}
                </div>
              </div>
            ) : (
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
                className={`dropzone flex flex-col items-center justify-center rounded-[var(--radius-card)] border border-dashed px-5 py-8 text-center ${over ? "border-accent bg-accent/5" : "border-muted bg-paper"}`}
              >
                <p className="text-lg font-medium">Drag your stitch file here</p>
                <p className="mb-4 text-sm text-muted">
                  {OPENS_TEXT}, up to {TOOL_MAX_UPLOAD_MB} MB
                </p>
                <button type="button" className="btn-primary" onClick={() => input.current?.click()}>
                  Choose a file
                </button>
              </div>
            )}
            <input
              ref={input}
              type="file"
              accept={ACCEPT_STITCH}
              className="sr-only"
              aria-label="Stitch file to convert"
              tabIndex={-1}
              onChange={(e) => take(e.target.files?.[0])}
            />
            {file && (
              <button type="button" className="link mt-3 text-sm" onClick={() => input.current?.click()}>
                Choose a different file
              </button>
            )}
          </div>

          <div>
            <h2 className="tool-label" id="convert-to">Convert to</h2>
            <div role="radiogroup" aria-labelledby="convert-to" className="grid gap-2">
              {FORMATS.map((f) => {
                const same = `.${f.id}` === sourceExt;
                return (
                  <button
                    key={f.id}
                    type="button"
                    role="radio"
                    aria-checked={target === f.id}
                    disabled={same || busy}
                    className="tool-format"
                    onClick={() => {
                      if (target !== f.id) setResult(null);
                      setTarget(f.id);
                    }}
                  >
                    <b>{f.label}</b>
                    <span>{same ? "Your file is already this type" : f.note}</span>
                    <i aria-hidden="true" />
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-auto grid gap-2.5">
            {result ? (
              <>
                <button type="button" className="btn-primary min-h-13" disabled={downloading} onClick={() => download(false)}>
                  <DownloadIcon />
                  {user ? `Download ${result.filename}` : "Sign in to download"}
                </button>
                <button type="button" className="btn-secondary" disabled={downloading} onClick={() => download(true)}>
                  Color sheet
                </button>
                <button type="button" className="btn-secondary" onClick={reset}>
                  Convert another file
                </button>
                <p className="text-center text-sm text-muted">
                  {user
                    ? `Free. We keep the file for ${TOOL_KEEP_HOURS} hours. Your original is not changed.`
                    : "Free with a free account. No card needed."}
                </p>
              </>
            ) : (
              <>
                <button type="button" className="btn-primary min-h-13" disabled={!file || busy} onClick={convert}>
                  {busy ? "Converting…" : `Convert to ${format.label}`}
                </button>
                <p className="text-center text-sm text-muted">Free to convert and preview. Your original is not changed.</p>
              </>
            )}
            {error && (
              <p role="alert" className="text-sm text-error">
                {error}
              </p>
            )}
          </div>
        </div>

        <div className="tool-view lg:col-span-8" aria-live="polite">
          <div className="tool-view-top">
            <span>
              <span className="font-medium text-ink">Stitch preview</span>
              {result ? " · drawn from the converted file" : ""}
            </span>
            {result && (
              <span className="tool-route">
                <span>.{result.source.format.toUpperCase()}</span>
                <span aria-hidden="true" className="border-0! p-0!">→</span>
                <span className="sr-only">to</span>
                <span>.{result.result.format.toUpperCase()}</span>
              </span>
            )}
          </div>
          {result ? (
            <div className="tool-stage">
              <figure className="m-0">
                <div className="tool-swatch">
                  {/* a data URL from the API: nothing for next/image to optimise */}
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={result.preview} alt={`Stitch drawing of ${result.filename}`} />
                </div>
                <div className="tool-dim" aria-hidden="true" />
                <figcaption className="mt-2 text-center">
                  <span className="block font-serif text-sm font-extrabold tracking-wider uppercase [font-stretch:112%]">{result.filename}</span>
                  <span className="num text-sm text-periwinkle">
                    {result.result.width_mm.toFixed(1)} × {result.result.height_mm.toFixed(1)} mm
                  </span>
                </figcaption>
              </figure>
              <div className="w-full max-w-[19rem]">
                <dl className="tool-checks m-0">
                  <div>
                    <dt>Stitches</dt>
                    <dd>
                      {count(result.result.stitches)}
                      {result.check.same_stitches && result.check.same_positions && <em>same as the original</em>}
                    </dd>
                  </div>
                  <div>
                    <dt>Size</dt>
                    <dd>
                      {result.result.width_mm.toFixed(1)} × {result.result.height_mm.toFixed(1)} mm
                      {result.check.same_size && <em>same as the original</em>}
                    </dd>
                  </div>
                  <div>
                    <dt>Color stops</dt>
                    <dd>
                      {result.result.color_stops}
                      {result.check.same_color_stops && <em>same order</em>}
                    </dd>
                  </div>
                  <div>
                    <dt>Thread cuts</dt>
                    <dd>{result.check.cuts_kept && <em>all kept</em>}</dd>
                  </div>
                  <div>
                    <dt>{result.source.colors ? "Thread colors" : "Sample colors"}</dt>
                    <dd>
                      <span className="tool-dots">
                        {result.preview_colors.map((c, i) => (
                          <i key={i} style={{ background: c }} title={`Stop ${i + 1}: ${c}`} />
                        ))}
                      </span>
                    </dd>
                  </div>
                </dl>
                {result.notes.map((note) => (
                  <p key={note} className="mt-3 text-sm text-ink-2">
                    {note}
                  </p>
                ))}
              </div>
            </div>
          ) : (
            <div className="tool-stage text-center">
              <div>
                <p className="text-lg font-medium">{busy ? "Converting your file…" : "Your stitch preview appears here"}</p>
                <p className="mx-auto mt-1 max-w-[38ch] text-sm text-muted">
                  You see the converted design, with its stitch count and size checked against your original, before you download anything.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {result && (
        <div className="tool-hud">
          <dl className="container">
            <div>
              <dt>Stitches</dt>
              <dd>{count(result.result.stitches)}</dd>
              <small className="good">identical</small>
            </div>
            <div>
              <dt>Size</dt>
              <dd>
                {result.result.width_mm.toFixed(1)} × {result.result.height_mm.toFixed(1)} mm
              </dd>
              <small>
                {(result.result.width_mm / MM_PER_IN).toFixed(2)} × {(result.result.height_mm / MM_PER_IN).toFixed(2)} in
              </small>
            </div>
            <div>
              <dt>Color stops</dt>
              <dd>{result.result.color_stops}</dd>
              <small className="good">same order</small>
            </div>
            <div>
              <dt>Machine file</dt>
              <dd>{format.label}</dd>
              <small className="note">{format.note}</small>
            </div>
          </dl>
        </div>
      )}
    </>
  );
}
