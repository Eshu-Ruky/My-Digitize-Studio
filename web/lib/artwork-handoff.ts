/**
 * A design made in the studio, waiting for the order form on the home page.
 * Kept in memory only: it survives the move between the two pages, not a reload.
 */
export type PendingArtwork = { file: File; widthMm: number };

let pending: PendingArtwork | null = null;

export function setPendingArtwork(p: PendingArtwork) {
  pending = p;
}

export const peekPendingArtwork = () => pending;

export function clearPendingArtwork() {
  pending = null;
}
