/** Line icons for the studio's tools and stitch types. They inherit the text colour. */
import type { Stitch } from "@/lib/editor/model";

const base = { width: 24, height: 24, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;

export const ToolIcon = ({ name }: { name: string }) => {
  switch (name) {
    case "select":
      return <svg {...base}><path d="M5 3l14 8-6 2-2 6z" /></svg>;
    case "ellipse":
      return <svg {...base}><circle cx="12" cy="12" r="8.5" /></svg>;
    case "rect":
      return <svg {...base}><rect x="3.5" y="5.5" width="17" height="13" /></svg>;
    case "rounded":
      return <svg {...base}><rect x="3.5" y="5.5" width="17" height="13" rx="4.5" /></svg>;
    case "shield":
      return <svg {...base}><path d="M4.5 4h15v8c0 4.5-3.6 7-7.5 8.5C8.1 19 4.5 16.5 4.5 12z" /></svg>;
    case "star":
      return <svg {...base}><path d="M12 3l2.6 5.9 6.4.6-4.8 4.3 1.4 6.3L12 16.8 6.4 20.1l1.4-6.3L3 9.5l6.4-.6z" /></svg>;
    case "heart":
      return <svg {...base}><path d="M12 20s-8-4.8-8-10.5C4 6.5 6 4.5 8.5 4.5c1.5 0 2.8.800 3.5 2 .700-1.2 2-2 3.5-2C18 4.5 20 6.5 20 9.5 20 15.2 12 20 12 20z" /></svg>;
    case "polygon":
      return <svg {...base}><path d="M5 9l7-5 7 4-2 10H8z" /><circle cx="5" cy="9" r="1.4" fill="currentColor" /><circle cx="12" cy="4" r="1.4" fill="currentColor" /><circle cx="19" cy="8" r="1.4" fill="currentColor" /></svg>;
    case "line":
      return <svg {...base} strokeDasharray="3.2 3"><path d="M4 18c4-10 8 2 16-12" /></svg>;
    case "text":
      return <svg {...base}><path d="M5 6V4.5h14V6M12 4.5v15M9 19.5h6" /></svg>;
    case "undo":
      return <svg {...base}><path d="M9 5L4 10l5 5" /><path d="M4 10h10a5 5 0 010 10h-3" /></svg>;
    case "redo":
      return <svg {...base}><path d="M15 5l5 5-5 5" /><path d="M20 10H10a5 5 0 000 10h3" /></svg>;
    case "up":
      return <svg {...base}><path d="M6 14l6-6 6 6" /></svg>;
    case "down":
      return <svg {...base}><path d="M6 10l6 6 6-6" /></svg>;
    case "play":
      return <svg {...base}><path d="M7 4.5v15l12-7.5z" fill="currentColor" /></svg>;
    case "pause":
      return <svg {...base}><path d="M8 5v14M16 5v14" strokeWidth={3} /></svg>;
    case "check":
      return <svg {...base} strokeWidth={2.6}><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>;
    case "close":
      return <svg {...base}><path d="M6 6l12 12M18 6L6 18" /></svg>;
    default:
      return null;
  }
};

/** A small picture of how each stitch type lies on the fabric. */
export const StitchPicture = ({ stitch }: { stitch: Stitch }) => {
  const p = { width: 56, height: 36, viewBox: "0 0 56 36", fill: "none", stroke: "currentColor", strokeLinecap: "round", "aria-hidden": true } as const;
  if (stitch === "fill") {
    return (
      <svg {...p} strokeWidth={1.6}>
        <rect x="6" y="4" width="44" height="28" rx="2" strokeOpacity={0.45} />
        {[0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
          <path key={i} d={`M${8 + i * 5} 30l${i < 6 ? 12 : (8 - i) * 5 + 2} -${i < 6 ? 24 : ((8 - i) * 5 + 2) * 2}`} />
        ))}
      </svg>
    );
  }
  if (stitch === "satin") {
    return (
      <svg {...p} strokeWidth={1.6}>
        {Array.from({ length: 14 }, (_, i) => (
          <path key={i} d={`M${9 + i * 3} 7v22`} />
        ))}
      </svg>
    );
  }
  if (stitch === "border") {
    return (
      <svg {...p} strokeWidth={1.6}>
        <rect x="6" y="5" width="44" height="26" rx="6" strokeOpacity={0.45} />
        <rect x="12" y="11" width="32" height="14" rx="2" strokeOpacity={0.45} />
        {Array.from({ length: 9 }, (_, i) => (
          <path key={`t${i}`} d={`M${14 + i * 3.5} 5v6M${14 + i * 3.5} 25v6`} />
        ))}
        {[14, 18, 22].map((y) => (
          <path key={y} d={`M6 ${y}h6M44 ${y}h6`} />
        ))}
      </svg>
    );
  }
  return (
    <svg {...p} strokeWidth={2} strokeDasharray="5 4">
      <path d="M6 26c10-22 18 6 26-8s10-8 18-10" />
    </svg>
  );
};
