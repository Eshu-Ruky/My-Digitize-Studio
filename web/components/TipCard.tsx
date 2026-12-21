"use client";
import { useEffect, useState } from "react";
import type { Tip } from "@/lib/tips";

const STORE_KEY = "tips.dismissed.v1";

function loadDismissed(): string[] {
  try {
    const raw = window.localStorage.getItem(STORE_KEY);
    const list = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(list) ? list.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

/** Tips the visitor closed with "Got it", kept in this browser. */
export function useDismissedTips(): [string[], (id: string) => void] {
  const [dismissed, setDismissed] = useState<string[]>([]);
  useEffect(() => {
    const t = setTimeout(() => setDismissed(loadDismissed()), 0);
    return () => clearTimeout(t);
  }, []);
  const dismiss = (id: string) =>
    setDismissed((d) => {
      const next = d.includes(id) ? d : [...d, id];
      try {
        window.localStorage.setItem(STORE_KEY, JSON.stringify(next));
      } catch {
        // storage off: the tip stays closed for this visit
      }
      return next;
    });
  return [dismissed, dismiss];
}

/** One tip. With onClose it gets a "Got it" button. */
export function TipItem({ tip, label = "Tip", onClose }: { tip: Tip; label?: string; onClose?: () => void }) {
  return (
    <li className="tip" role="note">
      <span aria-hidden className="tip-mark">
        <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
          <path d="M4 16 L15 5" />
          <ellipse cx="15.6" cy="4.4" rx="1.6" ry="0.9" transform="rotate(-45 15.6 4.4)" />
          <path d="M4 16 C 7 18, 10 13, 13 15 S 17 17, 18 15" strokeDasharray="1.6 1.6" />
        </svg>
      </span>
      <div className="min-w-0 flex-1">
        <p className="tip-title">
          <span className="tip-label">{label}</span> {tip.title}
        </p>
        <p className="tip-text">{tip.text}</p>
      </div>
      {onClose && (
        <button type="button" className="tip-close" onClick={onClose} aria-label={`Got it, hide the tip about ${tip.title.toLowerCase()}`}>
          Got it
        </button>
      )}
    </li>
  );
}

/**
 * Short design tips from the digitizing rulebook. Shows at most `max` tips,
 * skipping any the visitor already closed.
 */
export function TipCard({ tips, max = 2, className = "", label = "Tip" }: { tips: Tip[]; max?: number; className?: string; label?: string }) {
  const [dismissed, dismiss] = useDismissedTips();
  const shown = tips.filter((t) => !dismissed.includes(t.id)).slice(0, max);
  if (!shown.length) return null;
  return (
    <ul className={`tip-list ${className}`} aria-label="Design tips">
      {shown.map((t) => (
        <TipItem key={t.id} tip={t} label={label} onClose={() => dismiss(t.id)} />
      ))}
    </ul>
  );
}
