"use client";
import { useEffect, useState } from "react";
import type { Job } from "@/lib/api";
import { capTooTall, FABRICS, previewTips, type FabricId, type Tip } from "@/lib/tips";
import { TipCard, TipItem } from "./TipCard";

const FABRIC_KEY = "tips.fabric.v1";

/**
 * Tips for this design and for sewing it, from the digitizing rulebook.
 * The customer picks the garment to see which backing and needle to use.
 */
export function SewingTips({ job }: { job: Job }) {
  const [fabric, setFabric] = useState<FabricId | null>(null);
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        const saved = window.localStorage.getItem(FABRIC_KEY);
        if (FABRICS.some((f) => f.id === saved)) setFabric(saved as FabricId);
      } catch {
        // storage off: start with nothing picked
      }
    }, 0);
    return () => clearTimeout(t);
  }, []);

  function pick(id: FabricId) {
    const next = fabric === id ? null : id;
    setFabric(next);
    try {
      if (next) window.localStorage.setItem(FABRIC_KEY, next);
      else window.localStorage.removeItem(FABRIC_KEY);
    } catch {
      // the choice still holds for this visit
    }
  }

  const m = job.stitch_metadata;
  const widthMm = Number(m?.width_mm ?? job.target_width_mm);
  const heightMm = Number(m?.height_mm ?? job.target_height_mm);
  const tp = job.text_params;
  const design = previewTips({
    mode: job.mode,
    stitchCount: m?.stitch_count ?? 0,
    widthMm,
    heightMm,
    colorCount: m?.color_stops?.length ?? 0,
    lettering: tp?.text ? { text: tp.text, heightMm: tp.height_mm, fontId: tp.font_source === "custom" ? null : tp.font_id } : null,
  });
  const chosen = FABRICS.find((f) => f.id === fabric);
  const fabricTips: Tip[] = chosen ? [chosen.tip] : [];
  if (fabric === "cap") {
    const tall = capTooTall(heightMm);
    if (tall) fabricTips.unshift(tall);
  }

  return (
    <section className="mt-4 card p-5" aria-labelledby="sew-tips-title">
      <h2 id="sew-tips-title" className="text-base font-bold">Sewing it yourself?</h2>
      <p className="mt-1 text-sm text-muted">Pick what it goes on for the right backing and needle.</p>
      <div className="fabric-chips mt-3" role="group" aria-label="What you will sew it on">
        {FABRICS.map((f) => (
          <button key={f.id} type="button" className="fabric-chip" aria-pressed={fabric === f.id} onClick={() => pick(f.id)}>
            {f.label}
          </button>
        ))}
      </div>
      {fabricTips.length > 0 && (
        <ul className="tip-list mt-3" aria-label="Sewing tips">
          {fabricTips.map((t) => <TipItem key={t.id} tip={t} label={chosen?.label ?? "Tip"} />)}
        </ul>
      )}
      <TipCard tips={design} className="mt-3" />
    </section>
  );
}
