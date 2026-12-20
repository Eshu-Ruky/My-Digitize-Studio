import type { Metadata } from "next";
import { StudioLoader } from "@/components/editor/StudioLoader";
import { BRAND_NAME } from "@/lib/config";

export const metadata: Metadata = {
  title: `Embroidery Studio: Draw a Patch and Watch It Sew | ${BRAND_NAME}`,
  description: "Draw shapes and lettering on a hoop, add a satin border, set the sewing order and watch your design sew, stitch by stitch. A first lesson walks you through making a star patch.",
};

export default function StudioPage() {
  return (
    <div className="studio-page">
      <div className="studio-page-head">
        <h1 className="text-xl leading-tight">Studio <span className="num ml-2 rounded-full border border-gold/50 px-2 py-0.5 align-middle text-xs tracking-widest text-gold uppercase">Beta</span></h1>
        <p className="m-0 text-sm text-muted">Draw on the hoop and see every stitch. Your machine file is made by our stitch engine when you order.</p>
      </div>
      <StudioLoader />
    </div>
  );
}
