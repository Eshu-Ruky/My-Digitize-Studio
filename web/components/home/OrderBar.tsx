"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { money, PRICING } from "@/lib/pricing";

const FROM = money(PRICING.size_tiers[0].price_cents);

/**
 * Phones and tablets: once the hero's buttons have scrolled away, the price and the upload
 * button ride along the bottom edge. The bar steps aside while the order form is on screen.
 */
export function OrderBar() {
  const [show, setShow] = useState(false);

  useEffect(() => {
    const hero = document.querySelector(".hero-upload");
    const form = document.getElementById("upload");
    if (!hero || !form) return;
    const seen = new Map<Element, boolean>([[hero, true], [form, false]]);
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) seen.set(e.target, e.isIntersecting);
      setShow(!seen.get(hero) && !seen.get(form));
    });
    io.observe(hero);
    io.observe(form);
    return () => io.disconnect();
  }, []);

  return (
    <div className="order-bar" data-show={show} aria-hidden={!show}>
      <p>
        <span className="block font-medium text-ink">From <span className="num">{FROM}</span></span>
        <span className="block text-sm text-ink-2">Pay after the preview</span>
      </p>
      <Link href="/#upload" tabIndex={show ? 0 : -1} className="btn-primary min-h-12 px-5">Upload artwork</Link>
    </div>
  );
}
