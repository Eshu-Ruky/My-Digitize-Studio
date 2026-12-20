/**
 * The first lesson: make a star patch. Each step lists what to do, knows when it has
 * been done, and can do it for the learner so nobody gets stuck.
 */
import { borderOf, DEFAULT_TEXT, EMPTY_DESIGN, makeObject, type Design, type EdObject, type Geometry, type ShapeKind } from "./model";
import type { View } from "./paint";

export const NAVY = "#1F2F56";
export const GOLD = "#E0A82E";
export const WHITE = "#F4F1E8";

export type LessonCtx = {
  design: Design;
  tool: string;
  selectedId: string | null;
  geoms: Map<string, Geometry>;
  sawXray: boolean;
  watched: boolean;
};

/** What "Do it for me" changes. */
export type LessonResult = { design?: Design; selectId?: string | null; view?: View; watch?: boolean; sawXray?: boolean };

export type LessonTask = { label: string; done: (c: LessonCtx) => boolean; target?: (c: LessonCtx) => string | null };

export type LessonGuide = { kind: ShapeKind; box: { x: number; y: number; w: number; h: number } };

export type LessonStep = {
  id: string;
  title: string;
  body: string;
  tasks: LessonTask[];
  /** A dashed outline on the hoop showing where to draw. */
  guide?: LessonGuide;
  apply: (c: LessonCtx) => LessonResult;
};

const CLOSED: string[] = ["ellipse", "rect", "rounded", "shield", "heart", "polygon"];
const patchOf = (d: Design) => d.objects.find((o) => CLOSED.includes(o.kind) && o.stitch !== "border" && o.w >= 30 && o.h >= 30) ?? null;
const borderIn = (d: Design) => d.objects.find((o) => o.stitch === "border") ?? null;
const starOf = (d: Design) => d.objects.find((o) => o.kind === "star" && o.stitch !== "border") ?? null;
const textOf = (d: Design) => d.objects.find((o) => o.kind === "text") ?? null;
const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
const replace = (d: Design, o: EdObject): Design => ({ ...d, objects: d.objects.map((x) => (x.id === o.id ? o : x)) });

const PATCH_BOX = { x: 15, y: 15, w: 70, h: 70 };
const STAR_BOX = { x: 35, y: 22, w: 30, h: 28 };

/** Make sure the earlier steps' pieces exist, so any step can be done for the learner. */
function withPatch(d: Design): { design: Design; patch: EdObject } {
  const found = patchOf(d);
  if (found) return { design: d, patch: found };
  const patch = makeObject("ellipse", PATCH_BOX, NAVY, d.objects, { name: "Patch" });
  return { design: { ...d, objects: [patch, ...d.objects] }, patch };
}

export const LESSON: LessonStep[] = [
  {
    id: "patch",
    title: "Draw the patch",
    body: "Every patch starts with its background. Draw a circle over the dashed guide on the hoop.",
    guide: { kind: "ellipse", box: PATCH_BOX },
    tasks: [
      { label: "Pick the Circle tool", done: (c) => c.tool === "ellipse" || !!patchOf(c.design), target: () => "tool-ellipse" },
      { label: "Press at 1, drag to 2, then let go", done: (c) => !!patchOf(c.design) },
    ],
    apply: (c) => {
      const { design, patch } = withPatch(c.design);
      return { design, selectId: patch.id };
    },
  },
  {
    id: "thread",
    title: "Choose its thread",
    body: "Each shape sews in one thread colour. Give the patch a navy background.",
    tasks: [
      { label: "Click the patch to select it", done: (c) => !!patchOf(c.design) && (c.selectedId === patchOf(c.design)!.id || same(patchOf(c.design)!.color, NAVY)) },
      { label: "Pick Navy under Thread colour", done: (c) => !!patchOf(c.design) && same(patchOf(c.design)!.color, NAVY), target: () => `color-${NAVY}` },
    ],
    apply: (c) => {
      const { design, patch } = withPatch(c.design);
      return { design: replace(design, { ...patch, color: NAVY }), selectId: patch.id };
    },
  },
  {
    id: "border",
    title: "Add a satin border",
    body: "The raised satin edge is what makes it a patch. One button adds a border that follows the shape.",
    tasks: [
      { label: "With the patch selected, press Add a border", done: (c) => !!borderIn(c.design), target: () => "add-border" },
      { label: "Pick Gold for the border", done: (c) => !!borderIn(c.design) && same(borderIn(c.design)!.color, GOLD), target: () => `color-${GOLD}` },
    ],
    apply: (c) => {
      const { design, patch } = withPatch(c.design);
      const existing = borderIn(design);
      if (existing) return { design: replace(design, { ...existing, color: GOLD }), selectId: existing.id };
      const border = borderOf(patch, GOLD, design.objects);
      const at = design.objects.findIndex((o) => o.id === patch.id);
      const objects = [...design.objects.slice(0, at + 1), border, ...design.objects.slice(at + 1)];
      return { design: { ...design, objects }, selectId: border.id };
    },
  },
  {
    id: "star",
    title: "Add a star",
    body: "Now the artwork. Draw a star over the guide, in the top half of the patch.",
    guide: { kind: "star", box: STAR_BOX },
    tasks: [
      { label: "Pick the Star tool", done: (c) => c.tool === "star" || !!starOf(c.design), target: () => "tool-star" },
      { label: "Press at 1, drag to 2, then let go", done: (c) => !!starOf(c.design) },
      { label: "Pick White thread", done: (c) => !!starOf(c.design) && same(starOf(c.design)!.color, WHITE), target: () => `color-${WHITE}` },
    ],
    apply: (c) => {
      const { design } = withPatch(c.design);
      const existing = starOf(design);
      if (existing) return { design: replace(design, { ...existing, color: WHITE }), selectId: existing.id };
      const star = makeObject("star", STAR_BOX, WHITE, design.objects);
      return { design: { ...design, objects: [...design.objects, star] }, selectId: star.id };
    },
  },
  {
    id: "name",
    title: "Add a name",
    body: "Lettering sews as satin columns. Type any name, then move it under the star.",
    tasks: [
      { label: "Press Lettering", done: (c) => !!textOf(c.design), target: () => "tool-text" },
      {
        label: "Type a name in the Lettering box",
        done: (c) => {
          const t = textOf(c.design);
          return !!t && !!t.text?.trim() && t.text.trim() !== DEFAULT_TEXT;
        },
        target: () => "text-input",
      },
      {
        label: "Drag the name under the star",
        done: (c) => {
          const t = textOf(c.design);
          const s = starOf(c.design);
          if (!t) return false;
          if (!s) return true;
          return t.y >= s.y + s.h - 1;
        },
      },
    ],
    apply: (c) => {
      const { design } = withPatch(c.design);
      const existing = textOf(design);
      const typed = existing?.text?.trim() && existing.text.trim() !== DEFAULT_TEXT ? existing.text : "RILEY";
      if (existing) return { design: replace(design, { ...existing, text: typed, x: 50, y: 56 }), selectId: existing.id };
      const text = makeObject("text", { x: 50, y: 56, w: 0, h: 9 }, WHITE, design.objects, { text: typed });
      return { design: { ...design, objects: [...design.objects, text] }, selectId: text.id };
    },
  },
  {
    id: "order",
    title: "Set the sewing order",
    body: "The machine sews the list from top to bottom. A border should sew last, so its edge covers the ends of everything else.",
    tasks: [
      {
        label: "In Sewing order, move the border down until it is last",
        done: (c) => {
          const b = borderIn(c.design);
          return !b || c.design.objects[c.design.objects.length - 1].id === b.id;
        },
        target: (c) => (borderIn(c.design) ? `down-${borderIn(c.design)!.id}` : null),
      },
    ],
    apply: (c) => {
      const b = borderIn(c.design);
      if (!b) return {};
      return { design: { ...c.design, objects: [...c.design.objects.filter((o) => o.id !== b.id), b] }, selectId: b.id };
    },
  },
  {
    id: "look",
    title: "See every stitch",
    body: "X-ray shows the needle points and the underlay beneath them. Watch it sew plays the design in sewing order.",
    tasks: [
      { label: "Press X-ray, then Thread to come back", done: (c) => c.sawXray, target: () => "view-xray" },
      { label: "Press Watch it sew", done: (c) => c.watched, target: () => "watch" },
    ],
    apply: () => ({ sawXray: true, watch: true, view: "thread" }),
  },
  {
    id: "file",
    title: "Get your machine file",
    body: "That is a finished patch. Get machine file sends the design to our stitch engine, and you see the engine's real preview before you pay or download anything.",
    tasks: [],
    apply: () => ({}),
  },
];

/** The lesson's finished patch, for the picture on the welcome card. */
export function finishedLesson(): Design {
  let design: Design = { ...EMPTY_DESIGN, objects: [] };
  for (const step of LESSON) {
    const r = step.apply({ design, tool: "select", selectedId: null, geoms: new Map(), sawXray: true, watched: true });
    if (r.design) design = r.design;
  }
  return design;
}

export type LessonProgress = { step: number; hidden: boolean; finished: boolean; greeted: boolean };
export const NEW_PROGRESS: LessonProgress = { step: -1, hidden: false, finished: false, greeted: false };

const KEY = "studio.lesson.v1";

export function loadProgress(): LessonProgress {
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? { ...NEW_PROGRESS, ...(JSON.parse(raw) as LessonProgress) } : NEW_PROGRESS;
  } catch {
    return NEW_PROGRESS;
  }
}

export function saveProgress(p: LessonProgress) {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    // Without storage the lesson still works for this visit.
  }
}
