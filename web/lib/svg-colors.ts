/**
 * Read and swap the colours in an SVG string, in the browser.
 *
 * Mirrors api/app/services/svg_colors.py: `fill`, `stroke`, `stop-color` and
 * `color`, as attributes, inside `style` attributes and in `<style>` blocks.
 * The edited SVG is only ever shown through <img src="blob:...">, which never
 * runs scripts inside the file.
 */
const PROPS = "fill|stroke|stop-color|color";
const ATTR_RE = new RegExp(`(?<![\\w-])(${PROPS})(\\s*=\\s*)(["'])(.*?)\\3`, "gi");
const CSS_RE = new RegExp(`(?<![\\w-])(${PROPS})(\\s*:\\s*)([^;}"'<>]+)`, "gi");

const NAMED: Record<string, string> = {
  black: "#000000", white: "#ffffff", red: "#ff0000", green: "#008000", blue: "#0000ff",
  yellow: "#ffff00", navy: "#000080", gray: "#808080", grey: "#808080", orange: "#ffa500",
  purple: "#800080", maroon: "#800000", silver: "#c0c0c0", gold: "#ffd700", pink: "#ffc0cb",
  brown: "#a52a2a",
};

export function normalizeColor(value: string): string | null {
  let v = value.trim().toLowerCase().replace(/!important$/, "").trim();
  if (/^#[0-9a-f]{3}$/.test(v)) v = "#" + [...v.slice(1)].map((c) => c + c).join("");
  if (/^#[0-9a-f]{6}$/.test(v)) return v;
  const m = v.match(/^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$/);
  if (m) {
    return "#" + m.slice(1, 4).map((n) => Math.min(255, Number(n)).toString(16).padStart(2, "0")).join("");
  }
  return NAMED[v] ?? null;
}

/** Distinct colours in the order they first appear. */
export function listColors(svg: string): string[] {
  const seen = new Set<string>();
  for (const m of svg.matchAll(ATTR_RE)) {
    const c = normalizeColor(m[4]);
    if (c) seen.add(c);
  }
  for (const m of svg.matchAll(CSS_RE)) {
    const c = normalizeColor(m[3]);
    if (c) seen.add(c);
  }
  return [...seen];
}

/** Replace every use of each source colour (keys and values are #rrggbb). */
export function applyColorMap(svg: string, map: Record<string, string>): string {
  const active = Object.fromEntries(Object.entries(map).filter(([from, to]) => from !== to));
  if (!Object.keys(active).length) return svg;
  return svg
    .replace(ATTR_RE, (all, prop, eq, q, val) => {
      const c = normalizeColor(val);
      return c && active[c] ? `${prop}${eq}${q}${active[c]}${q}` : all;
    })
    .replace(CSS_RE, (all, prop, sep, val) => {
      const c = normalizeColor(val);
      return c && active[c] ? `${prop}${sep}${active[c]}` : all;
    });
}

/** Only the colours the customer actually changed, for the API. */
export function changedColors(map: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(map).filter(([from, to]) => from !== to));
}

/** Width/height ratio from the viewBox or width/height attributes, if present. */
export function svgAspect(svg: string): number | null {
  const vb = svg.match(/viewBox\s*=\s*["']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)/i);
  if (vb && Number(vb[2]) > 0) return Number(vb[1]) / Number(vb[2]);
  const w = svg.match(/<svg[^>]*\swidth\s*=\s*["']([\d.]+)/i);
  const h = svg.match(/<svg[^>]*\sheight\s*=\s*["']([\d.]+)/i);
  if (w && h && Number(h[1]) > 0) return Number(w[1]) / Number(h[1]);
  return null;
}
