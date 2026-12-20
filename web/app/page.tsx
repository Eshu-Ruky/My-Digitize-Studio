import Link from "next/link";
import { Faq } from "@/components/home/Faq";
import { FlatPuff } from "@/components/home/FlatPuff";
import { OrderBar } from "@/components/home/OrderBar";
import { AfterFirst } from "@/components/home/AfterFirst";
import { RunSheet } from "@/components/home/RunSheet";
import { HeroSection } from "@/components/hero/HeroSection";
import { Studio } from "@/components/studio/Studio";
import { UploadForm } from "@/components/UploadForm";

export default function Home() {
  return (
    <>
      <HeroSection />

      <section id="studio" className="section">
        <div className="container mb-10 grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
          <h2 className="lg:col-span-7">Type a name. Watch it stitch.</h2>
          <p className="lead text-ink-2 lg:col-span-5">
            A sample that sews as you type. The stitch count and the run time keep up.{" "}
            <Link href="/studio" className="link text-accent">Draw your own in the studio</Link>
          </p>
        </div>
        <Studio />
      </section>

      <FlatPuff />
      <RunSheet />
      <AfterFirst />

      <section id="upload" className="order-sheet section">
        <div className="container">
          <div className="grid items-end gap-x-[var(--gap-columns)] gap-y-4 lg:grid-cols-12">
            <h2 className="lg:col-span-7">Start your order.</h2>
            <p className="lead text-ink-2 lg:col-span-5">Your first design is free. See the stitch preview first, then sign in to download it.</p>
          </div>
          <div className="mt-12">
            <UploadForm />
          </div>
        </div>
      </section>

      <Faq />
      <OrderBar />
    </>
  );
}
