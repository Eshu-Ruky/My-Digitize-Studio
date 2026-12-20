import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { Resizer } from "@/components/tools/Resizer";
import { ToolTabs } from "@/components/tools/ToolTabs";
import {
  BRAND_NAME,
  RESIZE_MAX_PCT,
  RESIZE_MIN_PCT,
  RESIZE_PLAIN_MAX_PCT,
  TOOL_KEEP_HOURS,
} from "@/lib/config";

export const metadata: Metadata = {
  title: `Free Embroidery File Resizer: Keep the Stitch Density | ${BRAND_NAME}`,
  description: `Resize a PES, DST, JEF or EXP embroidery file from ${RESIZE_MIN_PCT}% to ${RESIZE_MAX_PCT}%. The stitches are rebuilt at the new size, so the rows stay as close as the digitizer set them. See the result before you download. Free.`,
};

const PLAIN_PCT = RESIZE_PLAIN_MAX_PCT - 100;

const NOTES: { title: string; body: string }[] = [
  {
    title: "How the resize works",
    body: "We read the shapes back out of your stitches: satin columns, fills, running lines, with the spacing, angle and underlay each one was sewn with. Then we scale the shapes and sew them again at that spacing. Travel stitches and tie-offs are made new.",
  },
  {
    title: "Checked twice",
    body: "First we sew the rebuilt design at its original size and compare it with your file, color by color: the outline and the length of thread. Only a design that matches is resized. Then we read the resized file back and lay its outline over your original's at the new size. If either check fails, you get no re-stitched file.",
  },
  {
    title: "When a file cannot be rebuilt",
    body: `Some files hold stitches we cannot name reliably, such as hand-placed stitches or unusual fill patterns. For those we scale the file's own stitches, and only by up to ${PLAIN_PCT}% either way, where the change in density is small. We tell you which of the two you got.`,
  },
  {
    title: "Sew a test first",
    body: "A bigger design is not just more stitches: thin columns get wider and small details change character. Check that the new size fits your hoop, then sew a test on scrap fabric before a production run.",
  },
];

export default function ResizePage() {
  return (
    <>
      <section className="container tool-head grid items-end gap-x-[var(--gap-columns)] gap-y-5 lg:grid-cols-12">
        <p className="text-sm font-medium text-ink-2 lg:col-span-12">Free tools for stitch files</p>
        <h1 className="tool-h1 lg:col-span-7">
          Resize a stitch file. <span>Keep the density.</span>
        </h1>
        <p className="lead text-ink-2 lg:col-span-5">
          Stretching a stitch file leaves gaps. Shrinking it piles thread up. We rebuild the stitches at the new size, so the rows stay as close as the digitizer set them.
        </p>
        <div className="lg:col-span-12">
          <ToolTabs current="resize" />
        </div>
      </section>

      <section aria-label="Resizer">
        <Resizer />
      </section>

      <section className="section">
        <div className="container grid gap-x-[var(--gap-columns)] gap-y-10 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <h2>Why not just stretch it?</h2>
            <p className="mt-4 text-ink-2">
              A stitch file is a list of needle points. Make it 150% bigger and the same stitches have to cover more than twice the area.
            </p>
          </div>
          <div className="tool-compare lg:col-span-7 lg:col-start-6">
            <figure>
              <Image src="/images/tools/stretched-150.png" alt="Close-up of a fill stretched to 150%: fabric shows between the rows of thread" width={572} height={440} />
              <figcaption>
                <b className="text-error">Stretched to 150%</b>
                The same 5,983 stitches spread over more than twice the area. Fabric shows between the rows.
              </figcaption>
            </figure>
            <figure>
              <Image src="/images/tools/restitched-150.png" alt="Close-up of the same fill re-stitched at 150%: the thread covers the fabric" width={572} height={440} />
              <figcaption>
                <b className="text-emerald">Re-stitched at 150%</b>
                12,204 stitches. The rows are still 0.25 mm apart, so the fill stays solid.
              </figcaption>
            </figure>
            <p className="text-sm text-muted sm:col-span-2">
              Stitch drawings of our sample badge, 56 mm wide before and 84 mm after, both made by this tool&apos;s own engine.
            </p>
          </div>
        </div>
      </section>

      <section className="section pt-0!">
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
                Your upload and the resized file stay available for {TOOL_KEEP_HOURS} hours, then they are removed. Your original file is never changed.
              </p>
            </div>
            <p className="mt-8 text-ink-2">
              Need another file type instead?{" "}
              <Link href="/tools/convert" className="link text-ink">
                Convert a stitch file
              </Link>
              . Only have a picture or a logo?{" "}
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
