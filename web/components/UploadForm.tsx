"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { useOffer } from "@/hooks/useOffer";
import { ARTWORK_HANDOFF_EVENT, LETTERING_HANDOFF_EVENT, type LetteringHandoff } from "@/hooks/useUploadProcessor";
import { api } from "@/lib/api";
import { clearPendingArtwork, peekPendingArtwork } from "@/lib/artwork-handoff";
import { rememberUpload } from "@/lib/last-upload";
import { puffFit, type SvgMeasure } from "@/lib/puff-fit";
import { RASTER_EXTS, type FormatId, type Mode } from "@/lib/config";
import { fromMm } from "@/lib/units";
import { EVERYTHING_FREE, MIN_SIDE_MM, money, PRICING, quote } from "@/lib/pricing";
import { ensureSessionToken } from "@/lib/session-token";
import { applyColorMap, changedColors, listColors, svgAspect } from "@/lib/svg-colors";
import { ColorCustomizer } from "./ColorCustomizer";
import { useTrackJob } from "./DigitizeTracker";
import { Dropzone, fileExt } from "./Dropzone";
import { FormatSelect } from "./FormatSelect";
import { ModeToggle } from "./ModeToggle";
import { PriceSummary } from "./PriceSummary";
import { SizeInputs } from "./SizeInputs";
import { EMPTY_TEXT, TextCustomizer, textProblem, type TextState } from "./TextCustomizer";

const DEFAULT_SIDE_MM = 101.6; // 4 in

export function UploadForm() {
  const { free } = useOffer();
  const [mode, setMode] = useState<Mode>("standard");
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [svgText, setSvgText] = useState<string | null>(null);
  const [colorMap, setColorMap] = useState<Record<string, string>>({});
  const [aspect, setAspect] = useState<number | null>(null);
  const [rasterUrl, setRasterUrl] = useState<string | null>(null);
  const [size, setSize] = useState({ w: DEFAULT_SIDE_MM, h: DEFAULT_SIDE_MM });
  const [format, setFormat] = useState<FormatId>("dst");
  const [text, setText] = useState<TextState>(EMPTY_TEXT);
  const [vectorize, setVectorize] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [measure, setMeasure] = useState<{ file: File; m: SvgMeasure } | null>(null);
  // Opens the progress window over the page for a job that was just sent.
  const trackJob = useTrackJob();

  // Wake a stitch worker as soon as there is something to stitch, so it is up by the
  // time the customer has picked a size and pressed the button (once per visit).
  const warmed = useRef(false);
  const hasSomething = Boolean(file) || (text.enabled && text.text.trim().length > 0);
  useEffect(() => {
    if (hasSomething && !warmed.current) {
      warmed.current = true;
      api.warm();
    }
  }, [hasSomething]);

  const ext = file ? fileExt(file.name) : "";
  const isRaster = RASTER_EXTS.includes(ext);
  const puffRaster = mode === "3d_puff" && isRaster;

  // Read a newly chosen file for the preview, colours and proportions.
  function chooseFile(f: File | null, error?: string) {
    setFileError(error ?? null);
    setFile(f);
    setSvgText(null);
    setColorMap({});
    setAspect(null);
    setVectorize(false);
    setRasterUrl((old) => {
      if (old) URL.revokeObjectURL(old);
      return null;
    });
    if (!f) return;
    const fitAspect = (a: number | null) => {
      setAspect(a);
      if (a) setSize((s) => ({ w: s.w, h: s.w / a }));
    };
    const fext = fileExt(f.name);
    if (fext === ".svg") {
      void f.text().then((t) => {
        setSvgText(t);
        setColorMap(Object.fromEntries(listColors(t).map((c) => [c, c])));
        fitAspect(svgAspect(t));
      });
    } else if (RASTER_EXTS.includes(fext)) {
      const url = URL.createObjectURL(f);
      setRasterUrl(url);
      const img = new Image();
      img.onload = () => fitAspect(img.naturalWidth / img.naturalHeight);
      img.src = url;
    }
  }

  // A file checked in the hero's upload panel arrives here.
  const chooseRef = useRef(chooseFile);
  useEffect(() => {
    chooseRef.current = chooseFile;
  });
  useEffect(() => {
    const take = (e: Event) => chooseRef.current((e as CustomEvent<File>).detail);
    window.addEventListener(ARTWORK_HANDOFF_EVENT, take);
    return () => window.removeEventListener(ARTWORK_HANDOFF_EVENT, take);
  }, []);

  // A design drawn in the studio arrives here when its page hands over to this one.
  useEffect(() => {
    const waiting = peekPendingArtwork();
    if (!waiting) return;
    const t = setTimeout(() => {
      clearPendingArtwork();
      chooseRef.current(waiting.file);
      setSize((s) => ({ ...s, w: Math.round(waiting.widthMm * 10) / 10 }));
    }, 0);
    return () => clearTimeout(t);
  }, []);

  // Lettering tried out in the sample studio arrives here, ready to order.
  useEffect(() => {
    const take = (e: Event) => {
      const l = (e as CustomEvent<LetteringHandoff>).detail;
      setMode(l.puff ? "3d_puff" : "standard");
      setText((t) => ({ ...t, enabled: true, text: l.text, fontId: l.fontId, heightMm: Math.round(l.heightMm * 10) / 10, customFont: null }));
    };
    window.addEventListener(LETTERING_HANDOFF_EVENT, take);
    return () => window.removeEventListener(LETTERING_HANDOFF_EVENT, take);
  }, []);

  // Live preview of the SVG with the customer's colours. Shown through <img>, which never runs scripts.
  const svgPreviewUrl = useMemo(() => {
    if (!svgText) return null;
    return URL.createObjectURL(new Blob([applyColorMap(svgText, colorMap)], { type: "image/svg+xml" }));
  }, [svgText, colorMap]);
  useEffect(() => () => {
    if (svgPreviewUrl) URL.revokeObjectURL(svgPreviewUrl);
  }, [svgPreviewUrl]);

  // Measure an SVG's shapes once, so 3D puff can be checked before uploading.
  useEffect(() => {
    if (!file || mode !== "3d_puff" || ext !== ".svg" || measure?.file === file) return;
    let live = true;
    api.measureSvg(file).then(
      (m) => live && setMeasure({ file, m }),
      () => undefined, // can't measure: no warning, the engine still checks
    );
    return () => {
      live = false;
    };
  }, [file, mode, ext, measure]);
  const fit = mode === "3d_puff" && measure && measure.file === file ? puffFit(measure.m, size.w, size.h) : null;

  const price = quote(size.w, size.h, mode, puffRaster && vectorize);
  const hasText = text.enabled && text.text.trim().length > 0;
  const problem =
    (!file && !hasText ? "Upload your artwork or add a name/text to continue." : null) ||
    textProblem(mode, text) ||
    (!price ? "Choose a smaller size." : null) ||
    (Math.min(size.w, size.h) < MIN_SIDE_MM - 0.05 ? "Choose a larger size: each side must be at least 0.25 in." : null);

  async function submit() {
    if (problem) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const form = new FormData();
      form.set("mode", mode);
      form.set("output_format", format);
      form.set("target_width_mm", size.w.toFixed(2));
      form.set("target_height_mm", size.h.toFixed(2));
      form.set("session_token", ensureSessionToken());
      if (file) form.set("artwork", file);
      const colors = changedColors(colorMap);
      if (Object.keys(colors).length) form.set("color_overrides", JSON.stringify(colors));
      if (puffRaster && vectorize) form.set("vectorize_upgrade", "true");
      if (hasText) {
        form.set("text", text.text.trim());
        form.set("text_height_mm", text.heightMm.toFixed(2));
        form.set("text_color", text.color);
        if (text.fontId === "custom" && text.customFont) {
          form.set("font_source", "custom");
          form.set("custom_font", text.customFont);
        } else {
          form.set("font_source", "builtin");
          form.set("font_id", text.fontId);
        }
        if (text.outline) form.set("text_svg", text.outline.svg);
      }
      const { job_id } = await api.createJob(form);
      rememberUpload(job_id, form);
      // The progress window gets its own copy of the picture, so choosing another file leaves it alone.
      const picture = svgText
        ? new Blob([applyColorMap(svgText, colorMap)], { type: "image/svg+xml" })
        : file && isRaster ? file : null;
      trackJob({
        jobId: job_id,
        name: file?.name ?? text.text.trim(),
        summary: `${fromMm(size.w, "in").toFixed(2)} in wide · ${mode === "3d_puff" ? "3D puff" : "Flat"} · ${format.toUpperCase()}`,
        artworkUrl: picture ? URL.createObjectURL(picture) : null,
      });
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : "Upload failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <div className="space-y-5 lg:col-span-3">
        <ModeToggle value={mode} onChange={setMode} />
        <Dropzone
          file={file}
          error={fileError}
          onFile={chooseFile}
        />

        {puffRaster && (
          <div className="rounded-md border-2 border-warn-line bg-warn-bg p-4" role="note">
            <p className="font-semibold">3D puff works best with clean vector artwork (SVG, PDF or EPS).</p>
            <p className="mt-1 text-sm">
              Your {ext.slice(1).toUpperCase()} file will be traced automatically, and the edges of raised shapes may come
              out less crisp. You can go ahead as it is, or have us clean up the tracing first.
            </p>
            <label className="mt-3 flex items-start gap-2">
              <input type="checkbox" className="mt-1 h-5 w-5" checked={vectorize} onChange={(e) => setVectorize(e.target.checked)} />
              <span>
                <span className="font-semibold">Add Vectorize Artwork Upgrade ({free ? (EVERYTHING_FREE ? "free while we test" : "included in your free design") : `+${money(PRICING.vectorize_upgrade_cents)}`})</span>
                <span className="block text-sm">Cleaner outlines, fewer stray specks, fewer thread colors.</span>
              </span>
            </label>
          </div>
        )}

        {(svgPreviewUrl || rasterUrl || (file && !svgText && !isRaster)) && (
          <div className="card p-4">
            <h3 className="mb-2 text-base font-bold">Your artwork</h3>
            {svgPreviewUrl || rasterUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={svgPreviewUrl ?? rasterUrl ?? undefined} alt="Your uploaded artwork" className="mx-auto max-h-64 w-auto check-ground" />
            ) : (
              <p className="text-sm text-muted">We&apos;ll show {ext.slice(1).toUpperCase()} files on the stitch preview page.</p>
            )}
          </div>
        )}

        <ColorCustomizer colorMap={colorMap} onChange={setColorMap} />
        <TextCustomizer
          mode={mode}
          value={text}
          onChange={setText}
          onOutline={(outline, error) => setText((t) => ({ ...t, outline, error }))}
        />
      </div>

      <div className="space-y-5 lg:col-span-2">
        <SizeInputs widthMm={size.w} heightMm={size.h} aspect={file ? aspect : null} onChange={(w, h) => setSize({ w, h })} />
        <FormatSelect value={format} onChange={setFormat} />
        <PriceSummary quote={price} free={free} />
        {fit && !fit.ok && (
          <div className="rounded-md border-2 border-warn-line bg-warn-bg p-4" role="alert">
            <p className="font-semibold">
              {fit.reason === "thin"
                ? "This design is too thin for 3D puff at this size."
                : "This design is too wide for 3D puff at this size."}
            </p>
            <p className="mt-1 text-sm">
              Puff needs shapes about 3 to 7 mm (⅛ to ¼ in) wide; at this size nothing in it is.{" "}
              {fit.suggest
                ? `At about ${inches(fit.suggest.w)} × ${inches(fit.suggest.h)} in it should puff.`
                : "No size we digitize fixes that, so it would sew flat."}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {fit.suggest && (
                <button type="button" className="btn-primary" onClick={() => fit.suggest && setSize({ w: fit.suggest.w, h: fit.suggest.h })}>
                  Use {inches(fit.suggest.w)} × {inches(fit.suggest.h)} in
                </button>
              )}
              <button type="button" className="btn-secondary" onClick={() => setMode("standard")}>
                Switch to Standard Flat
              </button>
            </div>
          </div>
        )}
        <div>
          <button type="button" className="btn-primary w-full text-lg" disabled={Boolean(problem) || submitting} onClick={submit}>
            {submitting ? "Uploading…" : "See Stitch Preview"}
          </button>
          {problem && !submitting && <p className="mt-2 text-sm text-muted">{problem}</p>}
          {submitError && <p role="alert" className="mt-2 text-sm font-semibold text-thread">{submitError}</p>}
        </div>
      </div>
    </div>
  );
}

const inches = (mm: number) => (mm / 25.4).toFixed(1);
