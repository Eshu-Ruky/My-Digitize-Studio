const STRIPES = [-36, -26, -16, -6, 4, 14, 24, 34];

/** A flat wooden spool wound with thread of the given colour, drawn round its own centre. */
function Spool({ transform, thread }: { transform: string; thread: string }) {
  return (
    <g transform={transform}>
      <rect x={-36} y={-54} width={72} height={14} rx={7} fill="#E9B97A" />
      <rect x={-26} y={-40} width={52} height={80} fill={thread} />
      {STRIPES.map((y) => (
        <rect key={y} x={-26} y={y} width={52} height={3} fill="#0000001f" />
      ))}
      <rect x={-36} y={40} width={72} height={14} rx={7} fill="#D9A563" />
    </g>
  );
}

/**
 * Hero decoration: the pink thread leaves its spool at top left, loops round the
 * headline and ends at the eye of a needle beside it. A sky spool rests bottom right.
 * Purely decorative; hidden from assistive tech and from small screens.
 */
export function HeroThread() {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      className="pointer-events-none absolute inset-x-0 -top-8 z-[1] mx-auto hidden h-[29rem] w-full max-w-[90rem] drop-shadow-[0_12px_14px_rgba(0,0,0,0.55)] lg:block"
      viewBox="0 0 1440 470"
      preserveAspectRatio="xMidYMin meet"
    >
      <defs>
        <linearGradient id="hero-needle" x1="0" x2="1">
          <stop offset="0" stopColor="#6d6a73" />
          <stop offset="0.45" stopColor="#f4f1f6" />
          <stop offset="1" stopColor="#8b8790" />
        </linearGradient>
      </defs>
      <Spool transform="translate(1300 380) rotate(12) scale(0.9)" thread="var(--color-floss-sky)" />
      <Spool transform="translate(140 110) rotate(-14) scale(0.9)" thread="var(--color-floss-pink)" />
      <path
        d="M170 140 C 400 -40, 1100 -40, 1210 120 S 1100 420, 720 430 S 240 380, 200 250 S 236 214, 250 206"
        fill="none"
        stroke="var(--color-floss-pink)"
        strokeWidth={3}
        strokeLinecap="round"
        strokeDasharray="14 9"
      />
      <g transform="translate(250 206) rotate(205) scale(0.72)">
        <rect x={-5.5} y={0} width={11} height={180} rx={5.5} fill="url(#hero-needle)" />
        <path d="M-5.5 170 L0 230 L5.5 170Z" fill="url(#hero-needle)" />
        <rect x={-2.75} y={15.4} width={5.5} height={37.4} rx={2.75} fill="#1C0A16" />
      </g>
    </svg>
  );
}
