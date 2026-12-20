"use client";
import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { useAuth } from "@/components/AuthProvider";
import { api, type InspectResult, type ResizeFound, type ResizeJob } from "@/lib/api";
import {
  ACCEPT_STITCH,
  FORMATS,
  HOOPS,
  RESIZE_MAX_PCT,
  RESIZE_MAX_SIDE_MM,
  RESIZE_MIN_PCT,
  RESIZE_MIN_SIDE_MM,
  STITCH_READ_EXTS,
  TOOL_KEEP_HOURS,
  TOOL_MAX_UPLOAD_MB,
  type FormatId,
} from "@/lib/config";
import { fromMm, round, toMm, type Unit } from "@/lib/units";

const OPENS = STITCH_READ_EXTS.map((e) => e.slice(1).toUpperCase());
const OPENS_TEXT = `${OPENS.slice(0, -1).join(", ")} or ${OPENS[OPENS.length - 1]}`;
const POLL_MS = 1500;

function extOf(name: string): string {
  const i = name.lastIndexOf(".");
  return i === -1 ? "" : name.slice(i).toLowerCase();
}
const count = (n: number) => n.toLocaleString("en-US");
const plural = (n: number, one: string, many: string) => `${count(n)} ${n === 1 ? one : many}`;
const size = (w: number, h: number) => `${w.toFixed(1)} × ${h.toFixed(1)} mm`;
const pctText = (pct: number) => `${Math.round(pct * 10) / 10}%`;

function hoopFor(w: number, h: number): string | null {
  const hoop = HOOPS.find((x) => (w <= x.w && h <= x.h) || (w <= x.h && h <= x.w));
  return hoop ? hoop.label : null;
}

/** "1 fill and 16 satin columns" */
function foundText(row: ResizeFound): string {
  const parts = [
    row.fill ? plural(row.fill, "fill", "fills") : "",
    row.satin ? plural(row.satin, "satin column", "satin columns") : "",
    row.running ? plural(row.running, "line of running stitch", "lines of running stitch") : "",
  ].filter(Boolean);
  if (parts.length < 2) return parts[0] ?? "Stitches";
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

function DownloadIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14" />
    </svg>
  );
}

/**
 * Stitch file in, the same design out at a new size with its stitch density kept. Resizing and
 * the preview are open to everyone; the download asks for a free account.
 */
export function Resizer() {
  const { user, openAuth } = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [info, setInfo] = useState<InspectResult | null>(null);
  const [reading, setReading] = useState(false);
  const [pct, setPct] = useState(150);
  const [unit, setUnit] = useState<Unit>("mm");
  // What the visitor is typing in one size box; the other box shows the linked size.
  const [editing, setEditing] = useState<{ k: "w" | "h"; raw: string } | null>(null);
  const [target, setTarget] = useState<FormatId>("pes");
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<ResizeJob | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Changes whenever the file or the request changes, so an old answer is dropped. */
  const run = useRef(0);
  /** What the visitor asked to download before signing in. */
  const wanted = useRef<"file" | "sheet" | null>(null);

  useEffect(
    () => () => {
      run.current += 1; // leaving the page: stop asking
    },
    [],
  );

  async function take(f: File | undefined) {
    if (!f) return;
    const mine = ++run.current;
    setJob(null);
    setInfo(null);
    setBusy(false);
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
    setReading(true);
    const same = FORMATS.find((x) => `.${x.id}` === ext);
    setTarget(same ? same.id : "pes");
    try {
      const read = await api.inspectStitchFile(f);
      if (run.current !== mine) return;
      setInfo(read);
    } catch (e) {
      if (run.current !== mine) return;
      setFile(null);
      setError(e instanceof Error ? e.message : "We couldn't read that file. Please try again.");
    } finally {
      if (run.current === mine) setReading(false);
    }
  }

  function reset() {
    run.current += 1;
    setFile(null);
    setInfo(null);
    setJob(null);
    setBusy(false);
    setError(null);
    setPct(150);
    setEditing(null);
    if (input.current) input.current.value = "";
  }

  function another() {
    run.current += 1;
    setJob(null);
    setBusy(false);
    setError(null);
  }

  const sw = info?.source.width_mm ?? 0;
  const sh = info?.source.height_mm ?? 0;
  const newW = (sw * pct) / 100;
  const newH = (sh * pct) / 100;

  function changePct(next: number) {
    if (job) another();
    setPct(next);
  }

  function typeSize(k: "w" | "h", raw: string) {
    setEditing({ k, raw });
    const v = Number(raw);
    const base = k === "w" ? sw : sh;
    if (!(v > 0) || !(base > 0)) return;
    changePct((toMm(v, unit) / base) * 100);
  }
  const shown = (k: "w" | "h") => (editing?.k === k ? editing.raw : String(round(fromMm(k === "w" ? newW : newH, unit), unit)));

  let problem: string | null = null;
  if (info) {
    if (pct < RESIZE_MIN_PCT - 0.05 || pct > RESIZE_MAX_PCT + 0.05) {
      problem = `Please choose a size between ${RESIZE_MIN_PCT}% and ${RESIZE_MAX_PCT}% of the original: ${size((sw * RESIZE_MIN_PCT) / 100, (sh * RESIZE_MIN_PCT) / 100)} to ${size((sw * RESIZE_MAX_PCT) / 100, (sh * RESIZE_MAX_PCT) / 100)}.`;
    } else if (Math.abs(pct - 100) < 0.5) {
      problem = "That is the size the file already has. Please choose a new size.";
    } else if (Math.max(newW, newH) > RESIZE_MAX_SIDE_MM) {
      problem = `The resizer goes up to ${RESIZE_MAX_SIDE_MM} mm on the longer side.`;
    } else if (Math.max(newW, newH) < RESIZE_MIN_SIDE_MM) {
      problem = "That is too small to sew.";
    }
  }

  async function start(atPct = pct) {
    if (!file || !info) return;
    const mine = ++run.current;
    setBusy(true);
    setError(null);
    setJob(null);
    setEditing(null);
    try {
      let state = await api.resizeStitchFile(file, target, atPct / 100);
      while (run.current === mine && (state.status === "queued" || state.status === "working")) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        if (run.current !== mine) return;
        state = await api.resizeStatus(state.id);
      }
      if (run.current !== mine) return;
      if (state.status === "failed") setError(state.message ?? "The resize didn't work. Please try again.");
      else setJob(state);
    } catch (e) {
      if (run.current !== mine) return;
      setError(e instanceof Error ? e.message : "The resize didn't work. Please try again.");
    } finally {
      if (run.current === mine) setBusy(false);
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

  const done = job?.status === "ready" ? job : null;
  const limited = job?.status === "limited" ? job : null;

  function download(sheet: boolean) {
    if (!done) return;
    if (!user) {
      wanted.current = sheet ? "sheet" : "file";
      openAuth("Sign in to download your resized file. It's free.");
      return;
    }
    void fetchFile(done.id, sheet);
  }

  // Signed in from the prompt above: carry on with the download they asked for.
  const doneId = done?.id ?? null;
  useEffect(() => {
    if (!user || !doneId || !wanted.current) return;
    const sheet = wanted.current === "sheet";
    wanted.current = null;
    void fetchFile(doneId, sheet);
  }, [user, doneId, fetchFile]);

  const sourceExt = file ? extOf(file.name) : "";
  const format = FORMATS.find((f) => f.id === target) ?? FORMATS[0];
  const hoop = info && !problem ? hoopFor(newW, newH) : null;
  const other: Unit = unit === "mm" ? "in" : "mm";
  // the nearest size this file can be scaled to, when it cannot be rebuilt
  const nearest = limited ? Math.round((pct > 100 ? (limited.max_scale ?? 1.1) : (limited.min_scale ?? 0.9)) * 100) : 0;

  // Both drawings come to the same scale: each takes its share of one square box.
  const res = done?.result;
  const longest = res ? Math.max(sw, sh, res.width_mm, res.height_mm) + 2 : 1;
  const share = (mm: number) => ({ "--share": (mm + 2) / longest }) as CSSProperties;
  const spacing = done?.spacing;
  const scaledBy = done ? Math.abs(done.scale - 1) * 100 : 0;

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
                  {info ? (
                    <p className="num text-sm text-muted">
                      {size(sw, sh)}
                      <br />
                      {count(info.source.stitches)} stitches · {info.source.color_stops} {info.source.color_stops === 1 ? "color" : "colors"}
                    </p>
                  ) : (
                    <p className="text-sm text-muted">{reading ? "Reading your file…" : ""}</p>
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
                  void take(e.dataTransfer.files[0]);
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
              aria-label="Stitch file to resize"
              tabIndex={-1}
              onChange={(e) => void take(e.target.files?.[0])}
            />
            {file && (
              <button type="button" className="link mt-3 text-sm" disabled={busy} onClick={() => input.current?.click()}>
                Choose a different file
              </button>
            )}
          </div>

          {info && (
            <>
              <fieldset disabled={busy} className="m-0 min-w-0 border-0 p-0">
                <legend className="tool-label">New size</legend>
                <div className="tool-size">
                  {(["w", "h"] as const).map((k) => (
                    <div key={k}>
                      <label htmlFor={`resize-${k}`} className="label">
                        {k === "w" ? "Width" : "Height"} ({unit})
                      </label>
                      <input
                        id={`resize-${k}`}
                        type="number"
                        inputMode="decimal"
                        min={0}
                        step={unit === "in" ? 0.05 : 1}
                        className="field num"
                        value={shown(k)}
                        onChange={(e) => typeSize(k, e.target.value)}
                        onBlur={() => setEditing(null)}
                      />
                    </div>
                  ))}
                  <div className="inline-flex gap-1.5 self-end" role="group" aria-label="Units">
                    {(["mm", "in"] as Unit[]).map((u) => (
                      <button key={u} type="button" aria-pressed={unit === u} onClick={() => { setUnit(u); setEditing(null); }} className="seg px-3!">
                        {u}
                      </button>
                    ))}
                  </div>
                </div>
                <p className="num mt-1.5 text-sm text-muted">
                  = {round(fromMm(newW, other), other)} × {round(fromMm(newH, other), other)} {other}. Width and height change together.
                </p>
                <label htmlFor="resize-pct" className="label mt-4 flex! items-baseline justify-between">
                  <span>Percent of the original</span>
                  <span className="num text-gold">{pctText(pct)}</span>
                </label>
                <input
                  id="resize-pct"
                  type="range"
                  className="range w-full"
                  min={RESIZE_MIN_PCT}
                  max={RESIZE_MAX_PCT}
                  step={1}
                  value={Math.min(RESIZE_MAX_PCT, Math.max(RESIZE_MIN_PCT, Math.round(pct)))}
                  onChange={(e) => { setEditing(null); changePct(Number(e.target.value)); }}
                />
                <div className="num flex justify-between text-xs text-muted" aria-hidden="true">
                  <span>{RESIZE_MIN_PCT}%</span>
                  <span>100%</span>
                  <span>{RESIZE_MAX_PCT}%</span>
                </div>
                {problem ? (
                  <p role="alert" className="mt-3 text-sm text-error">
                    {problem}
                  </p>
                ) : (
                  <p className="mt-3 text-sm text-ink-2">
                    {hoop ? `Fits a ${hoop} hoop.` : "Larger than an 8 × 12 in (200 × 300 mm) hoop."} Check your machine&apos;s sewing field.
                  </p>
                )}
              </fieldset>

              <div>
                <h2 className="tool-label" id="resize-save-as">Save as</h2>
                <div role="radiogroup" aria-labelledby="resize-save-as" className="tool-chips">
                  {FORMATS.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      role="radio"
                      aria-checked={target === f.id}
                      disabled={busy}
                      title={f.note}
                      onClick={() => {
                        if (target !== f.id && job) another();
                        setTarget(f.id);
                      }}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
                <p className="mt-1.5 text-sm text-muted">{format.note}</p>
              </div>
            </>
          )}

          <div className="mt-auto grid gap-2.5">
            {done ? (
              <>
                <button type="button" className="btn-primary min-h-13" disabled={downloading} onClick={() => download(false)}>
                  <DownloadIcon />
                  {user ? `Download ${done.filename}` : "Sign in to download"}
                </button>
                <button type="button" className="btn-secondary" disabled={downloading} onClick={() => download(true)}>
                  Color sheet
                </button>
                <button type="button" className="btn-secondary" onClick={another}>
                  Try another size
                </button>
                <button type="button" className="link justify-self-center text-sm" onClick={reset}>
                  Resize another file
                </button>
                <p className="text-center text-sm text-muted">
                  {user
                    ? `Free. We keep the file for ${TOOL_KEEP_HOURS} hours. Your original is not changed.`
                    : "Free with a free account. No card needed."}
                </p>
              </>
            ) : (
              <>
                <button type="button" className="btn-primary min-h-13" disabled={!info || busy || !!problem} onClick={() => void start()}>
                  {busy ? "Resizing…" : info && !problem ? `Resize to ${pctText(pct)}` : "Resize"}
                </button>
                <p className="text-center text-sm text-muted">Free to resize and preview. Your original is not changed.</p>
              </>
            )}
            {limited && (
              <div role="alert" className="tool-limit">
                <p>{limited.message}</p>
                <button type="button" className="btn-secondary mt-3 w-full" onClick={() => { setEditing(null); setPct(nearest); void start(nearest); }}>
                  Resize to {nearest}% instead
                </button>
              </div>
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
              {done ? " · both drawn to the same scale" : info ? " · drawn from your file" : ""}
            </span>
            {done && <span className="num text-ink">{pctText(done.scale * 100)} of the original</span>}
          </div>
          {done && res ? (
            <div className="tool-stage tool-pair">
              <figure className="m-0" style={share(sw)}>
                <div className="tool-swatch">
                  {/* data URLs from the API: nothing for next/image to optimise */}
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={done.before} alt={`Stitch drawing of ${done.source.filename} at its original size`} />
                </div>
                <div className="tool-dim" aria-hidden="true" />
                <figcaption className="mt-2 text-center">
                  <span className="block font-serif text-sm font-extrabold tracking-wider uppercase [font-stretch:112%]">Before</span>
                  <span className="num text-sm text-periwinkle">{size(sw, sh)}</span>
                </figcaption>
              </figure>
              <div className="tool-arrow" aria-hidden="true">
                <span>→</span>
                <span className="num">{pctText(done.scale * 100)}</span>
              </div>
              <figure className="m-0" style={share(res.width_mm)}>
                <div className="tool-swatch">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={done.after} alt={`Stitch drawing of ${done.filename} at its new size`} />
                </div>
                <div className="tool-dim" aria-hidden="true" />
                <figcaption className="mt-2 text-center">
                  <span className="block font-serif text-sm font-extrabold tracking-wider uppercase [font-stretch:112%]">After</span>
                  <span className="num text-sm text-periwinkle">{size(res.width_mm, res.height_mm)}</span>
                </figcaption>
              </figure>
            </div>
          ) : info ? (
            <div className="tool-stage">
              <figure className="m-0">
                <div className={`tool-swatch ${busy ? "opacity-60" : ""}`}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={info.preview} alt={`Stitch drawing of ${info.source.filename}`} />
                </div>
                <div className="tool-dim" aria-hidden="true" />
                <figcaption className="mt-2 text-center">
                  <span className="block font-serif text-sm font-extrabold tracking-wider uppercase [font-stretch:112%]">Your file</span>
                  <span className="num text-sm text-periwinkle">{size(sw, sh)}</span>
                </figcaption>
              </figure>
              <div className="w-full max-w-[19rem] text-center lg:text-left">
                {busy ? (
                  <>
                    <p className="text-lg font-medium">Rebuilding your stitches at {pctText(pct)}…</p>
                    <p className="mt-1 text-sm text-muted">
                      We read the shapes out of your file, sew them again at the new size, and check the result against your original. This can take up to a minute.
                    </p>
                  </>
                ) : (
                  <>
                    <p className="text-lg font-medium">Choose the new size</p>
                    <p className="mt-1 text-sm text-muted">
                      You see the resized design next to your original, with its stitch count and thread length, before you download anything.
                    </p>
                  </>
                )}
              </div>
            </div>
          ) : (
            <div className="tool-stage text-center">
              <div>
                <p className="text-lg font-medium">{reading ? "Reading your file…" : "Your stitch preview appears here"}</p>
                <p className="mx-auto mt-1 max-w-[38ch] text-sm text-muted">
                  You see the resized design next to your original, drawn to the same scale, before you download anything.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {done && res && (
        <>
          <div className="tool-hud">
            <dl className="container">
              <div>
                <dt>Size</dt>
                <dd>{size(res.width_mm, res.height_mm)}</dd>
                <small>was {size(sw, sh)}</small>
              </div>
              <div>
                <dt>Stitches</dt>
                <dd>{count(res.stitches)}</dd>
                <small>{done.method === "scaled" ? "the same stitches, scaled" : `was ${count(done.source.stitches)}`}</small>
              </div>
              <div>
                <dt>Thread</dt>
                <dd>{res.thread_m.toFixed(1)} m</dd>
                <small>{done.source.thread_m != null ? `was ${done.source.thread_m.toFixed(1)} m` : ""}</small>
              </div>
              {done.method === "scaled" ? (
                <div>
                  <dt>Row spacing</dt>
                  <dd>
                    {done.scale > 1 ? "+" : "−"}
                    {scaledBy.toFixed(0)}%
                  </dd>
                  <small className="note">{done.scale > 1 ? "rows sit further apart" : "rows sit closer together"}</small>
                </div>
              ) : (
                <>
                  {spacing?.after?.fill_row_mm != null && (
                    <div>
                      <dt>Fill rows</dt>
                      <dd>{spacing.after.fill_row_mm.toFixed(2)} mm apart</dd>
                      {spacing.before?.fill_row_mm === spacing.after.fill_row_mm ? (
                        <small className="good">same as the original</small>
                      ) : (
                        <small>was {spacing.before?.fill_row_mm?.toFixed(2)} mm</small>
                      )}
                    </div>
                  )}
                  {spacing?.after?.satin_mm != null && (
                    <div>
                      <dt>Satin stitches</dt>
                      <dd>{spacing.after.satin_mm.toFixed(2)} mm apart</dd>
                      {spacing.before?.satin_mm === spacing.after.satin_mm ? (
                        <small className="good">same as the original</small>
                      ) : (
                        <small>was {spacing.before?.satin_mm?.toFixed(2)} mm, set again for the new width</small>
                      )}
                    </div>
                  )}
                </>
              )}
            </dl>
          </div>

          <section className="container tool-found" aria-labelledby="resize-found">
            <div>
              <h2 id="resize-found">{done.method === "restitched" ? "What we found in your file" : "How this file was resized"}</h2>
              {done.method === "restitched" ? (
                <p className="mt-3 text-ink-2">
                  We rebuilt every shape from your stitches, sewed the design again at {pctText(done.scale * 100)}, then read the new file back and laid its outline over your original&apos;s. They match.
                </p>
              ) : (
                <p className="mt-3 text-ink-2">The outline of the resized file was laid over your original&apos;s at the new size. They match.</p>
              )}
            </div>
            <div className="rule-ink">
              {done.method === "restitched" &&
                (done.found ?? []).map((row, i) => (
                  <div key={row.block} className="tool-found-row">
                    <i style={{ background: done.preview_colors?.[i] ?? row.color ?? "transparent" }} aria-hidden="true" />
                    <div>
                      <p className="font-medium">Color {row.block}</p>
                      <p className="text-sm text-ink-2">{foundText(row)}</p>
                    </div>
                    <span>Re-stitched</span>
                  </div>
                ))}
              {(done.notes ?? []).map((note) => (
                <p key={note} className="border-b border-rule py-4 text-ink-2">
                  {note}
                </p>
              ))}
              <p className="py-4 text-sm text-muted">Sew a test on scrap fabric before a production run. A preview cannot show how your fabric pulls.</p>
            </div>
          </section>
        </>
      )}
    </>
  );
}
