"use client";
import { useEffect, useMemo, useRef } from "react";
import { finishedLesson, LESSON, type LessonStep } from "@/lib/editor/lesson";
import { hoopOf, type FontBook } from "@/lib/editor/model";
import { paintScene, renderObject } from "@/lib/editor/paint";
import { renderAll } from "@/lib/editor/rendered";
import { ToolIcon } from "./icons";

/** The lesson's finished patch, stitched by the same engine as the hoop. */
function FinishedPatch({ fonts }: { fonts: FontBook }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const design = useMemo(() => finishedLesson(), []);
  const items = useMemo(() => {
    const { geoms, stitched } = renderAll(design.objects, fonts);
    return design.objects.flatMap((o) => {
      const g = geoms.get(o.id);
      const s = stitched.get(o.id);
      return g && s ? [renderObject(o, g, s)] : [];
    });
  }, [design, fonts]);
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const hoop = hoopOf(design);
    const frame = requestAnimationFrame(() =>
      paintScene(el, { items, hoop, fabric: design.fabric, view: "thread", pxPerMm: el.clientWidth / hoop.w, ox: 0, oy: 0 }),
    );
    return () => cancelAnimationFrame(frame);
  }, [items, design]);
  return <canvas ref={canvas} role="img" aria-label="A round navy patch with a gold satin border, a white star and a name" className="aspect-square w-full rounded-lg" />;
}

/** Shown over the empty hoop on a first visit. */
export function Greeting({ fonts, onStart, onLater }: { fonts: FontBook; onStart: () => void; onLater: () => void }) {
  return (
    <div data-stage-ui className="studio-greeting" role="dialog" aria-labelledby="greet-title">
      <div className="w-36 shrink-0 max-sm:w-28">
        <FinishedPatch fonts={fonts} />
      </div>
      <div className="min-w-0">
        <p className="num m-0 text-xs tracking-widest text-gold uppercase">First lesson · about 5 minutes</p>
        <h2 id="greet-title" className="mt-1 text-xl leading-tight">Make a star patch</h2>
        <p className="mt-2 text-sm text-ink-2">Draw the patch, add a satin border, a star and a name, then watch it sew. Each step shows you where to click.</p>
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className="btn-primary px-5" onClick={onStart}>Start the lesson</button>
          <button type="button" className="btn-secondary px-5" onClick={onLater}>Not now</button>
        </div>
      </div>
    </div>
  );
}

/** One lesson step: what to do, ticked off as it is done, with a way past any step. */
export function LessonCard({
  step, index, done, onDoIt, onNext, onBack, onHide, onFinish, onGetFile,
}: {
  step: LessonStep;
  index: number;
  done: boolean[];
  onDoIt: () => void;
  onNext: () => void;
  onBack: () => void;
  onHide: () => void;
  onFinish: () => void;
  onGetFile: () => void;
}) {
  const last = index === LESSON.length - 1;
  const allDone = done.every(Boolean);
  return (
    <section className="studio-lesson" aria-labelledby="lesson-title">
      <div className="flex items-center justify-between gap-3">
        <p className="num m-0 text-xs tracking-widest text-gold uppercase">Lesson · step {index + 1} of {LESSON.length}</p>
        <button type="button" className="studio-icon-btn -mr-2" aria-label="Hide the lesson" title="Hide the lesson" onClick={onHide}>
          <ToolIcon name="close" />
        </button>
      </div>
      <div className="mt-1 flex gap-1" aria-hidden="true">
        {LESSON.map((s, i) => (
          <span key={s.id} className={`h-1 flex-1 rounded-full ${i < index ? "bg-gold" : i === index ? "bg-gold/60" : "bg-white/15"}`} />
        ))}
      </div>
      <h2 id="lesson-title" className="mt-3 text-lg leading-tight">{step.title}</h2>
      <p className="mt-1 text-sm text-ink-2">{step.body}</p>
      {step.tasks.length > 0 && (
        <ol className="m-0 mt-3 grid list-none gap-1.5 p-0" aria-live="polite">
          {step.tasks.map((t, i) => (
            <li key={t.label} className="studio-task" data-done={done[i]}>
              <span className="studio-tick">{done[i] && <ToolIcon name="check" />}</span>
              <span>{t.label}{done[i] && <span className="sr-only"> (done)</span>}</span>
            </li>
          ))}
        </ol>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {last ? (
          <>
            <button type="button" className="btn-primary px-5" onClick={onGetFile}>Get machine file</button>
            <button type="button" className="btn-secondary px-5" onClick={onFinish}>Keep designing</button>
          </>
        ) : (
          <>
            <button type="button" className="btn-primary px-5" disabled={!allDone} onClick={onNext}>Next step</button>
            {!allDone && <button type="button" className="btn-secondary px-4" onClick={onDoIt}>Do it for me</button>}
          </>
        )}
        {index > 0 && <button type="button" className="min-h-11 cursor-pointer px-2 text-sm text-muted underline" onClick={onBack}>Back</button>}
      </div>
    </section>
  );
}
