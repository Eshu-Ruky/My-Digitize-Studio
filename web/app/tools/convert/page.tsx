import type { Metadata } from "next";
import Link from "next/link";
import { Converter } from "@/components/tools/Converter";
import { ToolTabs } from "@/components/tools/ToolTabs";
import { BRAND_NAME, FORMATS, TOOL_KEEP_HOURS } from "@/lib/config";

const TARGETS = FORMATS.map((f) => f.label.slice(1));

export const metadata: Metadata = {
  title: `Free Embroidery File Converter: ${TARGETS.join(", ")} | ${BRAND_NAME}`,
  description: `Convert a machine embroidery file to ${TARGETS.slice(0, -1).join(", ")} or ${TARGETS[TARGETS.length - 1]}, stitch for stitch. See the converted design and its stitch count before you download. Free.`,
};

const NOTES: { title: string; body: string }[] = [
  {
    title: "Checked against your original",
    body: "We read the converted file back and compare every needle point, color stop and thread cut with the file you gave us. If anything differs, you get no download.",
  },
  {
    title: "Thread colors",
    body: "DST and EXP files cannot hold thread colors. PES and JEF files save the nearest color on their own thread chart. Every download comes with a color sheet in sewing order.",
  },
  {
    title: "Sew a test first",
    body: "A preview cannot show how your fabric pulls. Check which file type and hoop size your machine takes, then sew a test on scrap fabric before a production run.",
  },
];

export default function ConvertPage() {
  return (
    <>
      <section className="container tool-head grid items-end gap-x-[var(--gap-columns)] gap-y-5 lg:grid-cols-12">
        <p className="text-sm font-medium text-ink-2 lg:col-span-12">Free tools for stitch files</p>
        <h1 className="tool-h1 lg:col-span-7">
          Convert a stitch file. <span>Stitch for stitch.</span>
        </h1>
        <p className="lead text-ink-2 lg:col-span-5">
          Turn a PES into a DST, a DST into a JEF, or any other pair. Every needle point stays where the digitizer put it.
        </p>
        <div className="lg:col-span-12">
          <ToolTabs current="convert" />
        </div>
      </section>

      <section aria-label="Converter">
        <Converter />
      </section>

      <section className="section">
        <div className="container grid gap-x-[var(--gap-columns)] gap-y-10 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <h2>Good to know</h2>
          </div>
          <div className="rule-ink lg:col-span-7 lg:col-start-6">
            {NOTES.map((n) => (
              <div key={n.title} className="border-b border-rule py-6">
                <h3>{n.title}</h3>
                <p className="mt-2 text-ink-2">{n.body}</p>
              </div>
            ))}
            <div className="border-b border-rule py-6">
              <h3>How long we keep files</h3>
              <p className="mt-2 text-ink-2">
                A converted file stays available for {TOOL_KEEP_HOURS} hours, then it is removed. Your original file is never changed.
              </p>
            </div>
            <p className="mt-8 text-ink-2">
              Need the design at another size?{" "}
              <Link href="/tools/resize" className="link text-ink">
                Resize a stitch file
              </Link>
              . Only have a picture or a logo, not a stitch file?{" "}
              <Link href="/#upload" className="link text-ink">
                Upload your artwork
              </Link>{" "}
              and we digitize it for you.
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
