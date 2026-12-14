"""Upfront price for a job. The web app shows the same table (shared/pricing.json)."""
from __future__ import annotations

from dataclasses import dataclass


class SizeTooLarge(ValueError):
    pass


@dataclass(frozen=True)
class Quote:
    base_cents: int
    puff_cents: int
    vectorize_cents: int
    currency: str
    tier_label: str

    @property
    def total_cents(self) -> int:
        return self.base_cents + self.puff_cents + self.vectorize_cents

    def line_items(self) -> list[dict]:
        items = [{"name": f"Embroidery digitizing ({self.tier_label})", "amount_cents": self.base_cents}]
        if self.puff_cents:
            items.append({"name": "3D puff digitizing", "amount_cents": self.puff_cents})
        if self.vectorize_cents:
            items.append({"name": "Vectorize Artwork Upgrade", "amount_cents": self.vectorize_cents})
        return items


def quote(table: dict, *, width_mm: float, height_mm: float, mode: str,
          vectorize_upgrade: bool) -> Quote:
    """Price by the longest side of the requested size."""
    side = max(width_mm, height_mm)
    for tier in table["size_tiers"]:
        if side <= tier["max_side_mm"] + 1e-6:
            break
    else:
        raise SizeTooLarge(f"largest size is {table['max_side_mm']} mm on the longest side")
    return Quote(
        base_cents=int(tier["price_cents"]),
        puff_cents=int(table["puff_surcharge_cents"]) if mode == "3d_puff" else 0,
        vectorize_cents=int(table["vectorize_upgrade_cents"]) if vectorize_upgrade else 0,
        currency=table["currency"],
        tier_label=tier["label"],
    )
