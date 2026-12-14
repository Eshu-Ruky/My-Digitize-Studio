export const MM_PER_IN = 25.4;
export type Unit = "in" | "mm";

export const toMm = (value: number, unit: Unit) => (unit === "in" ? value * MM_PER_IN : value);
export const fromMm = (mm: number, unit: Unit) => (unit === "in" ? mm / MM_PER_IN : mm);

/** "3.50 in (88.9 mm)" */
export function formatSize(mm: number): string {
  return `${(mm / MM_PER_IN).toFixed(2)} in (${mm.toFixed(1)} mm)`;
}

export function round(value: number, unit: Unit): number {
  return unit === "in" ? Math.round(value * 100) / 100 : Math.round(value * 10) / 10;
}
