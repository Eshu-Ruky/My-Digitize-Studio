import Link from "next/link";

const TOOLS = [
  { id: "convert", label: "Convert format", href: "/tools/convert" },
  { id: "resize", label: "Resize", href: "/tools/resize" },
] as const;

/** The switch between the free stitch-file tools, under each tool's heading. */
export function ToolTabs({ current }: { current: (typeof TOOLS)[number]["id"] }) {
  return (
    <nav aria-label="Free tools" className="tool-tabs">
      {TOOLS.map((t) => (
        <Link key={t.id} href={t.href} aria-current={t.id === current ? "page" : undefined}>
          {t.label}
        </Link>
      ))}
    </nav>
  );
}
