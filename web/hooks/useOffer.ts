"use client";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { api, type Offer } from "@/lib/api";
import { PRICING } from "@/lib/pricing";

const OFF: Offer = { free_design: "off" };

/**
 * Whether this visitor still has their free first design. `offer` is null while we ask.
 * If the server can't be reached the answer is "off", so the pay button still shows.
 */
export function useOffer() {
  const { user, ready } = useAuth();
  const [offer, setOffer] = useState<Offer | null>(PRICING.first_design_free ? null : OFF);

  const refresh = useCallback(async () => {
    if (!PRICING.first_design_free) return;
    const next = await api.offer().catch(() => OFF);
    setOffer(next);
  }, []);

  useEffect(() => {
    if (!ready || !PRICING.first_design_free) return;
    let current = true;
    api.offer().catch(() => OFF).then((next) => {
      if (current) setOffer(next);
    });
    return () => {
      current = false;
    };
  }, [ready, user?.id]);

  /** True when the free design is theirs to claim, now or once they confirm their email. */
  const free = offer === null ? PRICING.first_design_free : offer.free_design === "available" || offer.free_design === "confirm_email";
  return { offer, free, refresh };
}
