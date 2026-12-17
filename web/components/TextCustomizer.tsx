"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Mode } from "@/lib/config";
import { fontsForMode, fontUrl, puffHeightRangeMm, type BuiltinFont } from "@/lib/fonts";
import { loadFontFromUrl, parseFont, textToOutline, type TextOutline } from "@/lib/text-to-path";
import { fromMm, round, toMm, type Unit } from "@/lib/units";

export type TextState = {
  enabled: boolean;
  text: string;
  fontId: string; // builtin id, or "custom"
  heightMm: number;
  color: string; // thread colour, #rrggbb
  customFont: File | null;
  outline: TextOutline | null;
  error: string | null;
};

export const EMPTY_TEXT: TextState = {
  enabled: false,
  text: "",
  fontId: "archivo-black",
  heightMm: 12.7,
  color: "#000000",
  customFont: null,
  outline: null,
  error: null,
};

type Props = {
  mode: Mode;
  value: TextState;
  onChange: (t: TextState) => void;
  /** Async result of drawing the outline; the parent merges it into its latest state. */
  onOutline: (outline: TextOutline | null, error: string | null) => void;
};

export function TextCustomizer({ mode, value, onChange, onOutline }: Props) {
  const [unit, setUnit] = useState<Unit>("in");
  const [customData, setCustomData] = useState<ArrayBuffer | null>(null);
  const [heightDraft, setHeightDraft] = useState<string | null>(null); // only while typing
  const fontInput = useRef<HTMLInputElement>(null);
  const fonts = fontsForMode(mode);
  const usingCustom = value.fontId === "custom";
  const builtin: BuiltinFont | undefined = fonts.find((f) => f.id === value.fontId);
  const puffRange = mode === "3d_puff" && builtin ? puffHeightRangeMm(builtin) : null;

  // Switching to 3D Puff: keep the font only if it can puff; otherwise pick the first puff font.
  useEffect(() => {
    if (!value.enabled) return;
    if (mode === "3d_puff" && (usingCustom || !fonts.some((f) => f.id === value.fontId))) {
      onChange({ ...value, fontId: fonts[0].id });
    }
  }, [mode]); // eslint-disable-line react-hooks/exhaustive-deps

  // Draw the outline whenever text, font or size change.
  const key = useMemo(
    () => [value.enabled, value.text, value.fontId, value.heightMm, customData?.byteLength].join("|"),
    [value.enabled, value.text, value.fontId, value.heightMm, customData],
  );
  useEffect(() => {
    let cancelled = false;
    async function draw() {
      if (!value.enabled || !value.text.trim()) {
        onOutline(null, null);
        return;
      }
      try {
        const font = usingCustom
          ? customData
            ? parseFont(customData)
            : null
          : builtin
            ? await loadFontFromUrl(fontUrl(builtin))
            : null;
        if (!font) return;
        const outline = textToOutline(font, value.text.trim(), value.heightMm);
        let error: string | null = null;
        if (outline.missing.length) error = `This font has no ${[...new Set(outline.missing)].join(" ")} character.`;
        if (!cancelled) onOutline(outline, error);
      } catch {
        if (!cancelled) onOutline(null, "We couldn't read that font file. Try a .ttf or .otf file.");
      }
    }
    void draw();
    return () => {
      cancelled = true;
    };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  function setHeight(raw: string) {
    setHeightDraft(raw);
    const v = Number(raw);
    if (v > 0) onChange({ ...value, heightMm: toMm(v, unit) });
  }

  async function takeFont(f: File | undefined) {
    if (!f) return;
    if (!/\.(ttf|otf)$/i.test(f.name)) {
      onChange({ ...value, error: "Please upload a .ttf or .otf font file." });
      return;
    }
    setCustomData(await f.arrayBuffer());
    onChange({ ...value, customFont: f, fontId: "custom", error: null });
  }

  const heightProblem =
    puffRange && (value.heightMm < puffRange[0] - 0.05 || value.heightMm > puffRange[1] + 0.05)
      ? `For 3D puff, ${builtin!.family} letters must be ${round(fromMm(puffRange[0], unit), unit)}-${round(fromMm(puffRange[1], unit), unit)} ${unit} tall, so every stroke is 3-7 mm wide.`
      : null;

  return (
    <fieldset className="rule-ink pt-4">
      <legend className="float-left mb-3 w-full text-base font-bold">Type a Name / Text</legend>
      <label className="clear-both flex items-center gap-2 font-semibold">
        <input
          type="checkbox"
          className="h-5 w-5"
          checked={value.enabled}
          onChange={(e) => onChange({ ...value, enabled: e.target.checked })}
        />
        Add a name or text to stitch
      </label>

      {value.enabled && (
        <div className="mt-4 space-y-4">
          <div>
            <label htmlFor="stitch-text" className="label">Text</label>
            <input
              id="stitch-text"
              className="field"
              maxLength={40}
              placeholder="e.g. SMITH or Amelia"
              value={value.text}
              onChange={(e) => onChange({ ...value, text: e.target.value })}
            />
          </div>

          <div>
            <label htmlFor="font" className="label">Font</label>
            <select id="font" className="field" value={value.fontId} onChange={(e) => onChange({ ...value, fontId: e.target.value })}>
              {fonts.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.family} ({f.style})
                </option>
              ))}
              {mode === "standard" && value.customFont && <option value="custom">Your font: {value.customFont.name}</option>}
            </select>
            {mode === "3d_puff" ? (
              <p className="mt-1 text-sm text-muted">
                Showing only fonts with strokes thick enough for 3D puff foam. Switch to Standard Flat to see every font or
                use your own.
              </p>
            ) : (
              <div className="mt-2">
                <button type="button" className="text-sm font-semibold whitespace-nowrap text-navy underline" onClick={() => fontInput.current?.click()}>
                  Upload your own font (.ttf or .otf)
                </button>
                <input
                  ref={fontInput}
                  type="file"
                  accept=".ttf,.otf"
                  className="sr-only"
                  aria-label="Upload a font file"
                  onChange={(e) => {
                    void takeFont(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <p className="mt-1 text-sm text-muted">
                  Uploaded fonts are sewn as flat satin. They can&apos;t be used for 3D puff unless we set them up for
                  puff first.
                </p>
              </div>
            )}
          </div>

          <div>
            <span className="label" id="letter-height-label">Letter height (capitals)</span>
            <div className="flex items-center gap-3">
              <input
                aria-labelledby="letter-height-label"
                type="number"
                inputMode="decimal"
                min={unit === "in" ? 0.2 : 5}
                step={unit === "in" ? 0.05 : 0.5}
                className="field max-w-32"
                value={heightDraft ?? String(round(fromMm(value.heightMm, unit), unit))}
                onChange={(e) => setHeight(e.target.value)}
                onBlur={() => setHeightDraft(null)}
              />
              <select aria-label="Height units" className="field max-w-32" value={unit} onChange={(e) => setUnit(e.target.value as Unit)}>
                <option value="in">inches</option>
                <option value="mm">mm</option>
              </select>
            </div>
            {puffRange && !heightProblem && (
              <p className="mt-1 text-sm text-muted">
                3D puff range for this font: {round(fromMm(puffRange[0], unit), unit)}-{round(fromMm(puffRange[1], unit), unit)} {unit}.
              </p>
            )}
            {heightProblem && <p role="alert" className="mt-1 text-sm font-semibold text-thread">{heightProblem}</p>}
          </div>

          <div>
            <label htmlFor="text-color" className="label">Thread color for the text</label>
            <div className="flex items-center gap-3">
              <input
                id="text-color"
                type="color"
                value={value.color}
                onChange={(e) => onChange({ ...value, color: e.target.value })}
                className="h-10 w-14 cursor-pointer rounded border border-line bg-white p-0.5"
              />
              <code className="text-sm">{value.color}</code>
            </div>
          </div>

          {value.outline && (
            <div className="rounded border border-line bg-paper p-3">
              <p className="mb-2 text-sm text-muted">
                Text preview: {round(fromMm(value.outline.widthMm, unit), unit)} × {round(fromMm(value.outline.heightMm, unit), unit)} {unit}
              </p>
              <svg
                role="img"
                aria-label={`Preview of "${value.text}"`}
                viewBox={value.outline.svg.match(/viewBox="([^"]+)"/)?.[1]}
                className="h-20 w-full rounded bg-fabric-fleece p-2"
                preserveAspectRatio="xMidYMid meet"
              >
                <path d={value.outline.d} fill={value.color} />
              </svg>
            </div>
          )}
          {value.error && <p role="alert" className="text-sm font-semibold text-thread">{value.error}</p>}
        </div>
      )}
    </fieldset>
  );
}

export function textProblem(mode: Mode, t: TextState): string | null {
  if (!t.enabled) return null;
  if (!t.text.trim()) return "Type the text you want stitched, or untick \"Add a name or text\".";
  if (t.error) return t.error;
  if (mode === "3d_puff") {
    const font = fontsForMode(mode).find((f) => f.id === t.fontId);
    if (!font) return "Choose a 3D puff font.";
    const [lo, hi] = puffHeightRangeMm(font);
    if (t.heightMm < lo - 0.05 || t.heightMm > hi + 0.05) return "Change the letter height to fit the 3D puff range.";
  }
  return null;
}
