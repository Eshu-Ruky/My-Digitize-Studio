"use client";
import { useEffect, useRef, useState } from "react";

/**
 * The hero's picture: an 18 second film of the machine sewing the wolf sample onto orange
 * cloth, on a loop with no sound. It starts by itself unless the visitor has asked their
 * device for less motion or less data; then the finished wolf shows as a still. The button
 * in the corner stops and starts it.
 */
export function HeroFilm() {
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const v = video.current;
    if (!v) return;
    const lessMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const lessData = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
    if (lessMotion || lessData) return;
    v.play().catch(() => {});
  }, []);

  const toggle = () => {
    const v = video.current;
    if (!v) return;
    if (v.paused) v.play().catch(() => {});
    else v.pause();
  };

  return (
    <figure className="hero-film">
      <video
        ref={video}
        muted
        loop
        playsInline
        preload="metadata"
        poster="/hero/wolf-sewing-poster.jpg"
        width={960}
        height={648}
        aria-label="An embroidery machine sewing a wolf's head in gold, navy and white thread onto orange cloth"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
      >
        <source src="/hero/wolf-sewing.webm" type="video/webm" />
        <source src="/hero/wolf-sewing.mp4" type="video/mp4" />
      </video>
      <span className="hero-film-seam" aria-hidden="true" />
      <button type="button" className="hero-film-toggle" onClick={toggle} aria-label={playing ? "Pause the film" : "Play the film"}>
        <svg viewBox="0 0 20 20" className="size-4" aria-hidden="true" fill="currentColor">
          {playing ? <path d="M5 3.5h3.5v13H5zM11.5 3.5H15v13h-3.5z" /> : <path d="M6 3.2v13.6L17 10z" />}
        </svg>
      </button>
    </figure>
  );
}
