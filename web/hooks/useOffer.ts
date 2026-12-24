"use client";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { api, type Offer } from "@/lib/api";
import { EVERYTHING_FREE, PRICING } from "@/lib/pricing";

const OFF: Offer = { free_design: "off" };
const ALL_FREE: Offer = { free_design: "available", everything_free: true };

/**
 * Whether this visitor still has their free first design. `offer` is null while we ask.
 * If the server can't be reached the answer is "off", so the pay button still shows.
 */
export function useOffer() {
  const { user, ready } = useAuth();
  // While everything is free (testing switch), there is nothing to ask the server.
  const [offer, setOffer] = useState<Offer | null>(EVERYTHING_FREE ? ALL_FREE : PRICING.first_design_free ? null : OFF);

  const refresh = useCallback(async () => {
    if (EVERYTHING_FREE || !PRICING.first_design_free) return;
    const next = await api.offer().catch(() => OFF);
    setOffer(next);
  }, []);

  useEffect(() => {
    if (EVERYTHING_FREE || !ready || !PRICING.first_design_free) return;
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
