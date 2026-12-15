import { Faq } from "@/components/home/Faq";
import { FlatPuffShowcase } from "@/components/home/FlatPuffShowcase";
import { Hero } from "@/components/home/Hero";
import { LoopSection } from "@/components/home/LoopSection";
import { MachinesSection } from "@/components/home/MachinesSection";
import { PricingSection } from "@/components/home/PricingSection";
import { Studio } from "@/components/studio/Studio";
import { UploadForm } from "@/components/UploadForm";

export default function Home() {
  return (
    <>
      <Hero />

      <section id="studio" className="pt-12 pb-[var(--section-gap-s)]">
        <div className="container">
          <div className="mb-10 grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
            <h2 className="lg:col-span-7">Try the studio on a sample</h2>
            <p className="lead text-ink-2 lg:col-span-5">Change a stitch setting and the count, run time and price follow.</p>
          </div>
          <Studio />
        </div>
      </section>

      <FlatPuffShowcase />
      <LoopSection />
      <MachinesSection />
      <PricingSection />

      <section id="upload" className="section border-y-2 border-rule-ink bg-paper-2">
        <div className="container">
          <h2>Start with your own artwork</h2>
          <div className="mt-12">
            <UploadForm />
          </div>
        </div>
      </section>

      <Faq />
    </>
  );
}
