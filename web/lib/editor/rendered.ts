/**
 * Outlines and stitches for a list of objects. An object that has not changed keeps
 * its earlier result, so a drag only re-stitches the one object under the pointer.
 */
import type { StitchedObject } from "@/lib/studio/engine";
import { buildGeometry, type EdObject, type FontBook, type Geometry } from "./model";
import { stitch } from "./paint";

type Entry = { font: unknown; geom: Geometry | null; stitched: StitchedObject | null };
const cache = new WeakMap<EdObject, Entry>();

export type Rendered = { geoms: Map<string, Geometry>; stitched: Map<string, StitchedObject> };

export function renderAll(objects: EdObject[], fonts: FontBook): Rendered {
  const geoms = new Map<string, Geometry>();
  const stitched = new Map<string, StitchedObject>();
  for (const o of objects) {
    const font = o.kind === "text" && o.fontId ? (fonts[o.fontId] ?? null) : null;
    let e = cache.get(o);
    if (!e || e.font !== font) {
      const geom = buildGeometry(o, fonts);
      e = { font, geom, stitched: geom ? stitch(o, geom) : null };
      cache.set(o, e);
    }
    if (e.geom) geoms.set(o.id, e.geom);
    if (e.stitched) stitched.set(o.id, e.stitched);
  }
  return { geoms, stitched };
}
