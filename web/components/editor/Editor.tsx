"use client";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { setPendingArtwork } from "@/lib/artwork-handoff";
import { LESSON, loadProgress, NEW_PROGRESS, saveProgress, type LessonCtx, type LessonProgress } from "@/lib/editor/lesson";
import {
  borderOf, DEFAULT_DENSITY, designBounds, designToSvg, EMPTY_DESIGN, HOOPS, hoopOf, loadDesign, makeObject, newId, nameFor, saveDesign, SHAPES,
  type Design, type EdObject, type FontBook, type Kind, type Stitch,
} from "@/lib/editor/model";
import type { View } from "@/lib/editor/paint";
import { renderAll } from "@/lib/editor/rendered";
import { BUILTIN_FONTS, fontUrl } from "@/lib/fonts";
import { runTimeSeconds } from "@/lib/studio/engine";
import { loadFontFromUrl } from "@/lib/text-to-path";
import { MM_PER_IN } from "@/lib/units";
import { ToolIcon } from "./icons";
import { Greeting, LessonCard } from "./Lesson";
import { Inspector, LessonTarget, OrderList } from "./Panels";
import { studioDesignTips, studioObjectTips } from "@/lib/tips";
import { Stage, type Tool } from "./Stage";

type History = { past: Design[]; present: Design; future: Design[]; key: string; at: number };
type Draft = { id: string; patch: Partial<EdObject> };
type Player = { playing: boolean; pos: number; speed: number };

const START_COLOR = "#B3262B";
const COALESCE_MS = 700;
const SPEEDS = [1, 2, 4];

const minutes = (s: number) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`);

/**
 * The studio: draw shapes and lettering on a hoop, choose how each one is stitched,
 * set the sewing order, watch it sew, and send the design to the order form.
 * The stitches on screen come from the sample engine in the browser; the machine
 * file is made by the API's stitch engine when the design is ordered.
 */
export default function Editor() {
  const router = useRouter();
  const [history, setHistory] = useState<History>(() => ({ past: [], present: loadDesign() ?? EMPTY_DESIGN, future: [], key: "", at: 0 }));
  const [draft, setDraft] = useState<Draft | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tool, setToolState] = useState<Tool>("select");
  const [toolEpoch, setToolEpoch] = useState(0);
  const [color, setColor] = useState(START_COLOR);
  const [view, setView] = useState<View>("thread");
  const [grid, setGrid] = useState(true);
  const [fonts, setFonts] = useState<FontBook>({});
  const [player, setPlayer] = useState<Player | null>(null);
  const [progress, setProgress] = useState<LessonProgress>(() => loadProgress());
  const [sawXray, setSawXray] = useState(false);
  const [watched, setWatched] = useState(false);
  const [orderOpen, setOrderOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);

  const design = history.present;
  const hoop = hoopOf(design);

  const commit = useCallback((change: (d: Design) => Design, key = "") => {
    const now = Date.now();
    setHistory((h) => {
      const next = change(h.present);
      if (next === h.present) return h;
      const fold = key !== "" && h.key === key && now - h.at < COALESCE_MS;
      return { past: fold ? h.past : [...h.past.slice(-79), h.present], present: next, future: [], key, at: now };
    });
  }, []);
  const undo = useCallback(() => setHistory((h) => (h.past.length ? { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future], key: "", at: 0 } : h)), []);
  const redo = useCallback(() => setHistory((h) => (h.future.length ? { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1), key: "", at: 0 } : h)), []);

  // Undo and redo work wherever the keyboard focus is, except while typing in a box.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z") return;
      const t = e.target;
      if (t instanceof HTMLInputElement && (t.type === "text" || t.type === "number")) return;
      e.preventDefault();
      if (e.shiftKey) redo();
      else undo();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  const setTool = (t: Tool) => {
    setToolState(t);
    setToolEpoch((n) => n + 1);
  };

  useEffect(() => {
    const t = setTimeout(() => saveDesign(design), 400);
    return () => clearTimeout(t);
  }, [design]);
  useEffect(() => saveProgress(progress), [progress]);

  // Load each font the lettering uses, plus the first lesson's font for the welcome picture.
  const fontIds = useMemo(() => [...new Set(["archivo-black", ...design.objects.flatMap((o) => (o.fontId ? [o.fontId] : []))])].sort().join(","), [design.objects]);
  useEffect(() => {
    let live = true;
    for (const id of fontIds.split(",")) {
      const entry = BUILTIN_FONTS.find((f) => f.id === id);
      if (!entry) continue;
      loadFontFromUrl(fontUrl(entry)).then(
        (font) => live && setFonts((book) => (book[id] ? book : { ...book, [id]: font })),
        () => undefined,
      );
    }
    return () => {
      live = false;
    };
  }, [fontIds]);

  const shown = useMemo(
    () => (draft ? { ...design, objects: design.objects.map((o) => (o.id === draft.id ? { ...o, ...draft.patch } : o)) } : design),
    [design, draft],
  );
  const { geoms, stitched } = useMemo(() => renderAll(shown.objects, fonts), [shown.objects, fonts]);
  const selected = shown.objects.find((o) => o.id === selectedId) ?? null;

  const stats = useMemo(() => {
    let stitches = 0;
    let colours = 0;
    let top = 0;
    let lastColor = "";
    for (const o of shown.objects) {
      const s = stitched.get(o.id);
      if (!s) continue;
      stitches += s.count;
      top += s.top.length / 4;
      if (o.color !== lastColor) colours++;
      lastColor = o.color;
    }
    return { stitches, colours, top, bounds: designBounds(shown.objects, geoms), seconds: runTimeSeconds(stitches, Math.max(0, colours - 1), 0) };
  }, [shown.objects, stitched, geoms]);

  // The sew-out player advances a number of stitches each frame.
  const playing = player?.playing ?? false;
  const speed = player?.speed ?? 1;
  const total = stats.top;
  useEffect(() => {
    if (!playing || !total) return;
    const rate = Math.max(120, total / 24) * speed;
    let last = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      setPlayer((p) => {
        if (!p || !p.playing) return p;
        const pos = Math.min(total, p.pos + rate * dt);
        return { ...p, pos, playing: pos < total };
      });
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, speed, total]);

  const sewOut = useMemo(() => {
    if (!player) return { limits: null, needle: null, name: "" };
    const limits = new Map<string, number>();
    let left = Math.floor(player.pos);
    let needle: { x: number; y: number } | null = null;
    let name = "";
    for (const o of shown.objects) {
      const s = stitched.get(o.id);
      if (!s) continue;
      const n = s.top.length / 4;
      const take = Math.max(0, Math.min(n, left));
      limits.set(o.id, take);
      if (take > 0 && (left <= n || !needle)) {
        needle = { x: s.top[(take - 1) * 4 + 2], y: s.top[(take - 1) * 4 + 3] };
        name = o.name;
      }
      left -= n;
    }
    return { limits, needle: player.pos >= total ? null : needle, name };
  }, [player, shown.objects, stitched, total]);

  const openPlayer = () => {
    if (!total) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setView("thread");
    setSelectedId(null);
    setPlayer({ playing: !still, pos: still ? total : 0, speed: 1 });
    setWatched(true);
  };

  // Design changes
  const update = (id: string, patch: Partial<EdObject>, key: string) =>
    commit((d) => ({ ...d, objects: d.objects.map((o) => (o.id === id ? { ...o, ...patch } : o)) }), `${id}:${key}`);
  const create = (kind: Kind, box: { x: number; y: number; w: number; h: number }, pts?: [number, number][]) => {
    const o = makeObject(kind, box, color, design.objects, pts ? { pts } : {});
    commit((d) => ({ ...d, objects: [...d.objects, o] }));
    setSelectedId(o.id);
    setTool("select");
  };
  const addText = () => {
    const o = makeObject("text", { x: hoop.w / 2, y: hoop.h / 2 - 5, w: 0, h: 10 }, color, design.objects);
    commit((d) => ({ ...d, objects: [...d.objects, o] }));
    setSelectedId(o.id);
    setTool("select");
  };
  const remove = () => {
    if (!selectedId) return;
    commit((d) => ({ ...d, objects: d.objects.filter((o) => o.id !== selectedId) }));
    setSelectedId(null);
  };
  const duplicate = () => {
    const o = design.objects.find((x) => x.id === selectedId);
    if (!o) return;
    const copy: EdObject = { ...o, id: newId(), name: nameFor(o.kind, design.objects, o.name), x: o.x + 5, y: o.y + 5 };
    commit((d) => ({ ...d, objects: [...d.objects.slice(0, d.objects.indexOf(o) + 1), copy, ...d.objects.slice(d.objects.indexOf(o) + 1)] }));
    setSelectedId(copy.id);
  };
  const addBorder = () => {
    const o = design.objects.find((x) => x.id === selectedId);
    if (!o) return;
    const border = borderOf(o, color === o.color ? "#E0A82E" : color, design.objects);
    commit((d) => ({ ...d, objects: [...d.objects.slice(0, d.objects.indexOf(o) + 1), border, ...d.objects.slice(d.objects.indexOf(o) + 1)] }));
    setSelectedId(border.id);
  };
  const setStitch = (s: Stitch) => {
    if (!selected) return;
    update(selected.id, { stitch: s, densityMm: DEFAULT_DENSITY[s], underlay: s !== "run" }, "stitch");
  };
  const pickColor = (hex: string) => {
    setColor(hex);
    if (selected) update(selected.id, { color: hex }, "color");
  };
  const move = (id: string, by: -1 | 1) =>
    commit((d) => {
      const i = d.objects.findIndex((o) => o.id === id);
      const j = i + by;
      if (i < 0 || j < 0 || j >= d.objects.length) return d;
      const objects = [...d.objects];
      [objects[i], objects[j]] = [objects[j], objects[i]];
      return { ...d, objects };
    });
  const commitDraft = () => {
    if (!draft) return;
    const { id, patch } = draft;
    commit((d) => ({ ...d, objects: d.objects.map((o) => (o.id === id ? { ...o, ...patch } : o)) }));
    setDraft(null);
  };

  // Lesson
  const ctx: LessonCtx = { design, tool, selectedId, geoms, sawXray, watched };
  const step = progress.step >= 0 && !progress.finished ? LESSON[progress.step] : null;

  // Rulebook tips for what is being designed; kept out of the way while the lesson runs.
  const tips = useMemo(() => {
    if (step && !progress.hidden) return [];
    const objs = shown.objects.flatMap((o) => {
      const g = geoms.get(o.id);
      return g ? [{ ...o, box: g.box }] : [];
    });
    const sel = selected ? objs.find((o) => o.id === selected.id) : undefined;
    return [...(sel ? studioObjectTips(sel, objs, design.fabric) : []), ...studioDesignTips(objs)];
  }, [step, progress.hidden, shown.objects, geoms, selected, design.fabric]);
  const done = step ? step.tasks.map((t) => t.done(ctx)) : [];
  const nextTask = step ? step.tasks.find((_, i) => !done[i]) : undefined;
  const target = step && !progress.hidden ? (nextTask?.target?.(ctx) ?? null) : null;
  const greeting = progress.step < 0 && !progress.greeted && !progress.finished;
  const guide = step && !progress.hidden && step.guide && !done.every(Boolean) ? step.guide : null;

  const startLesson = () => {
    commit(() => ({ ...EMPTY_DESIGN, objects: [] }));
    setSelectedId(null);
    setTool("select");
    setColor(START_COLOR);
    setView("thread");
    setPlayer(null);
    setSawXray(false);
    setWatched(false);
    setProgress({ step: 0, hidden: false, finished: false, greeted: true });
  };
  const doIt = () => {
    if (!step) return;
    const r = step.apply(ctx);
    if (r.design) {
      const next = r.design;
      commit(() => next);
    }
    if (r.selectId !== undefined) setSelectedId(r.selectId);
    if (r.view) setView(r.view);
    if (r.sawXray) setSawXray(true);
    if (r.watch) setWatched(true);
    setTool("select");
  };

  const openOrder = () => setOrderOpen(true);
  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (orderOpen && !el.open) el.showModal();
    else if (!orderOpen && el.open) el.close();
  }, [orderOpen]);
  const sendToOrder = () => {
    const out = designToSvg(design.objects, geoms);
    if (!out) return;
    const slug = design.name.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "studio-design";
    setPendingArtwork({ file: new File([out.svg], `${slug}.svg`, { type: "image/svg+xml" }), widthMm: out.widthMm });
    saveDesign(design);
    router.push("/#upload");
  };

  const b = stats.bounds;
  const sizeText = b ? `${b.w.toFixed(1)} × ${b.h.toFixed(1)} mm` : "0 × 0 mm";
  const sizeIn = b ? `${(b.w / MM_PER_IN).toFixed(2)} × ${(b.h / MM_PER_IN).toFixed(2)} in` : "";
  const offHoop = b ? b.x < -0.5 || b.y < -0.5 || b.x + b.w > hoop.w + 0.5 || b.y + b.h > hoop.h + 0.5 : false;
  const label = `${design.name}: ${design.objects.length} ${design.objects.length === 1 ? "object" : "objects"} on a ${hoop.label} hoop, about ${stats.stitches.toLocaleString("en-US")} stitches`;
  const pulse = (id: string) => (target === id ? " lesson-pulse" : "");
  const lessonLabel = step ? `Lesson ${progress.step + 1} of ${LESSON.length}` : "Lesson";

  return (
    <LessonTarget.Provider value={target}>
      <div className="studio-app">
        <header className="studio-top">
          <div className="flex min-w-0 items-center gap-2 max-lg:w-full">
            <label htmlFor="ed-name" className="sr-only">Design name</label>
            <input id="ed-name" className="field min-w-0 flex-1 lg:w-44 lg:flex-none" value={design.name} maxLength={40} onChange={(e) => commit((d) => ({ ...d, name: e.target.value }), "name")} />
            <label htmlFor="ed-hoop" className="sr-only">Hoop size</label>
            <select id="ed-hoop" className="field w-auto shrink-0" value={design.hoopId} onChange={(e) => commit((d) => ({ ...d, hoopId: e.target.value }))}>
              {HOOPS.map((h) => (
                <option key={h.id} value={h.id}>{h.label} hoop</option>
              ))}
            </select>
            <button type="button" className="studio-icon-btn" aria-label="Undo" title="Undo (Ctrl+Z)" disabled={!history.past.length} onClick={undo}><ToolIcon name="undo" /></button>
            <button type="button" className="studio-icon-btn" aria-label="Redo" title="Redo (Ctrl+Shift+Z)" disabled={!history.future.length} onClick={redo}><ToolIcon name="redo" /></button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex" role="group" aria-label="View">
              <button type="button" className="seg rounded-r-none" aria-pressed={view === "thread"} onClick={() => setView("thread")}>Thread</button>
              <button
                type="button"
                className={`seg -ml-px rounded-l-none${pulse("view-xray")}`}
                aria-pressed={view === "xray"}
                onClick={() => {
                  setView("xray");
                  setSawXray(true);
                }}
              >
                X-ray
              </button>
            </div>
            <button type="button" className="seg" aria-pressed={grid} onClick={() => setGrid((g) => !g)}>Grid</button>
            <button type="button" className={`seg${pulse("watch")}`} disabled={!total} onClick={openPlayer}>
              <ToolIcon name="play" /><span className="ml-1">Watch it sew</span>
            </button>
            <button
              type="button"
              className="seg border-gold/60 text-gold"
              onClick={() => {
                if (step) setProgress((p) => ({ ...p, hidden: !p.hidden }));
                else setProgress({ ...NEW_PROGRESS });
              }}
            >
              {lessonLabel}
            </button>
            <button type="button" className="btn-primary px-5" disabled={!design.objects.length} onClick={openOrder}>Get machine file</button>
          </div>
        </header>

        <nav className="studio-rail" aria-label="Tools">
          <button type="button" className="studio-tool" aria-pressed={tool === "select"} title="Select and move (click a shape, drag to move, drag a corner to resize)" onClick={() => setTool("select")}>
            <ToolIcon name="select" /><span>Select</span>
          </button>
          {SHAPES.map((s) => (
            <button key={s.kind} type="button" className={`studio-tool${pulse(`tool-${s.kind}`)}`} aria-pressed={tool === s.kind} title={`${s.label}: drag on the hoop to draw one`} onClick={() => setTool(s.kind)}>
              <ToolIcon name={s.kind} /><span>{s.label}</span>
            </button>
          ))}
          <button type="button" className="studio-tool" aria-pressed={tool === "polygon"} title="Draw a shape: click each corner, then Finish" onClick={() => setTool("polygon")}>
            <ToolIcon name="polygon" /><span>Draw shape</span>
          </button>
          <button type="button" className="studio-tool" aria-pressed={tool === "line"} title="Draw a line of running stitches: click each point, then Finish" onClick={() => setTool("line")}>
            <ToolIcon name="line" /><span>Line</span>
          </button>
          <button type="button" className={`studio-tool${pulse("tool-text")}`} title="Add lettering to the middle of the hoop" onClick={addText}>
            <ToolIcon name="text" /><span>Lettering</span>
          </button>
        </nav>

        <div className="studio-stage-slot">
          <Stage
            design={shown}
            geoms={geoms}
            stitched={stitched}
            view={view}
            grid={grid}
            tool={tool}
            toolEpoch={toolEpoch}
            selectedId={selectedId}
            limits={sewOut.limits}
            needle={sewOut.needle}
            guide={guide}
            label={label}
            onCreate={create}
            onSelect={setSelectedId}
            onDraft={(id, patch) => setDraft({ id, patch })}
            onCommitDraft={commitDraft}
            onDelete={remove}
            onNudge={(dx, dy) => selected && update(selected.id, { x: selected.x + dx, y: selected.y + dy }, "nudge")}
            onCancelTool={() => setTool("select")}
          >
            {greeting && !player && <Greeting fonts={fonts} onStart={startLesson} onLater={() => setProgress((p) => ({ ...p, greeted: true }))} />}
            {player && (
              <div data-stage-ui className="studio-player" role="group" aria-label="Sew-out player">
                <button
                  type="button"
                  className="studio-icon-btn"
                  aria-label={player.playing ? "Pause" : "Play"}
                  onClick={() => setPlayer((p) => p && { ...p, playing: !p.playing, pos: !p.playing && p.pos >= total ? 0 : p.pos })}
                >
                  <ToolIcon name={player.playing ? "pause" : "play"} />
                </button>
                <label htmlFor="ed-scrub" className="sr-only">Position in the sew-out</label>
                <input id="ed-scrub" type="range" className="range min-w-0 flex-1" min={0} max={total} step={1} value={Math.floor(player.pos)} onChange={(e) => setPlayer((p) => p && { ...p, pos: Number(e.target.value), playing: false })} />
                <span className="num w-[15ch] shrink-0 text-right text-sm max-sm:hidden">
                  {Math.floor(player.pos).toLocaleString("en-US")} / {total.toLocaleString("en-US")}
                </span>
                <button type="button" className="seg min-w-14 px-3" aria-label={`Speed ${player.speed} times. Press to change.`} onClick={() => setPlayer((p) => p && { ...p, speed: SPEEDS[(SPEEDS.indexOf(p.speed) + 1) % SPEEDS.length] })}>
                  {player.speed}×
                </button>
                <button type="button" className="studio-icon-btn" aria-label="Close the sew-out player" onClick={() => setPlayer(null)}><ToolIcon name="close" /></button>
                <p className="m-0 basis-full text-sm text-ink-2" role="status">
                  {player.pos >= total ? "Sew-out finished." : sewOut.name ? `Sewing: ${sewOut.name}` : "Ready to sew."}
                </p>
              </div>
            )}
          </Stage>
        </div>

        <dl className="studio-read num">
          <div><dt>Stitches</dt><dd>{stats.stitches.toLocaleString("en-US")}</dd></div>
          <div><dt>Size</dt><dd>{sizeText}</dd></div>
          <div><dt>Colours</dt><dd>{stats.colours}</dd></div>
          <div><dt>Sew time</dt><dd>{minutes(stats.seconds)}</dd></div>
          {offHoop && <div className="text-error"><dt>Check</dt><dd>Part of the design is outside the hoop</dd></div>}
        </dl>

        <div className="studio-right">
        {step && !progress.hidden && (
          <div className="studio-lesson-slot">
            <LessonCard
              step={step}
              index={progress.step}
              done={done}
              onDoIt={doIt}
              onNext={() => setProgress((p) => ({ ...p, step: Math.min(LESSON.length - 1, p.step + 1) }))}
              onBack={() => setProgress((p) => ({ ...p, step: Math.max(0, p.step - 1) }))}
              onHide={() => setProgress((p) => ({ ...p, hidden: true }))}
              onFinish={() => setProgress((p) => ({ ...p, finished: true }))}
              onGetFile={() => {
                setProgress((p) => ({ ...p, finished: true }));
                openOrder();
              }}
            />
          </div>
        )}
        <aside className="studio-side" aria-label="Settings">
          <Inspector
            design={design}
            object={selected}
            tips={tips}
            geom={selected ? geoms.get(selected.id) : undefined}
            color={color}
            onChange={(patch, key) => selected && update(selected.id, patch, key)}
            onStitch={setStitch}
            onColor={pickColor}
            onFabric={(hex) => commit((d) => ({ ...d, fabric: hex }))}
            onAddBorder={addBorder}
            onDuplicate={duplicate}
            onDelete={remove}
          />
          <OrderList design={shown} stitched={stitched} selectedId={selectedId} onSelect={setSelectedId} onMove={move} />
          <p className="px-1 text-sm text-muted">
            Your design is saved in this browser as you work.{" "}
            <button type="button" className="cursor-pointer underline" onClick={() => { commit((d) => ({ ...d, objects: [] })); setSelectedId(null); }}>
              Clear the hoop
            </button>
          </p>
        </aside>
        </div>

        <dialog ref={dialog} className="studio-dialog" aria-labelledby="order-title-d" onClose={() => setOrderOpen(false)}>
          <h2 id="order-title-d" className="text-xl">Get your machine file</h2>
          <dl className="studio-read num mt-4 border-0 px-0">
            <div><dt>Size</dt><dd>{sizeText}{sizeIn && <span className="text-muted"> ({sizeIn})</span>}</dd></div>
            <div><dt>Colours</dt><dd>{stats.colours}</dd></div>
          </dl>
          <ol className="mt-4 grid list-decimal gap-2 pl-5 text-sm text-ink-2">
            <li>This design opens in the order form, at this size.</li>
            <li>Our stitch engine digitizes it and shows you its own preview.</li>
            <li>You download DST, PES, EXP or JEF files after checkout.</li>
          </ol>
          <p className="mt-4 text-sm text-muted">
            Your shapes, sizes, thread colours, lettering and sewing order carry over. For now the engine chooses the stitch angle, row spacing and underlay itself, so its preview can differ from the one on this page.
          </p>
          <div className="mt-6 flex flex-wrap gap-2">
            <button type="button" className="btn-primary px-5" onClick={sendToOrder}>Continue to the order form</button>
            <button type="button" className="btn-secondary px-5" onClick={() => setOrderOpen(false)}>Keep designing</button>
          </div>
        </dialog>
      </div>
    </LessonTarget.Provider>
  );
}
