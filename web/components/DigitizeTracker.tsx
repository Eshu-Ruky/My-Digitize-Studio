"use client";
import { createContext, useCallback, useContext, useRef, useState } from "react";
import { DigitizeOverlay, type Tracked } from "./DigitizeOverlay";

const TrackJob = createContext<(job: Tracked) => void>(() => {});

/** Hand a job that was just uploaded to the progress window. */
export const useTrackJob = () => useContext(TrackJob);

/**
 * Holds the progress window for the last upload. It sits in the layout, above the pages, so
 * the window and its folded-away button stay while the customer moves around the site.
 */
export function DigitizeTracker({ children }: { children: React.ReactNode }) {
  const [tracked, setTracked] = useState<Tracked | null>(null);
  const picture = useRef<string | null>(null);

  const swap = useCallback((job: Tracked | null) => {
    // the window owns its copy of the customer's picture: let go of the last one
    if (picture.current) URL.revokeObjectURL(picture.current);
    picture.current = job?.artworkUrl ?? null;
    setTracked(job);
  }, []);
  const close = useCallback(() => swap(null), [swap]);

  return (
    <TrackJob.Provider value={swap}>
      {children}
      {tracked && <DigitizeOverlay key={tracked.jobId} tracked={tracked} onClose={close} />}
    </TrackJob.Provider>
  );
}
