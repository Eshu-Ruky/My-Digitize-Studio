import json
from pathlib import Path

import pytest

from app.pricing import SizeTooLarge, quote

TABLE = json.loads((Path(__file__).parents[2] / "shared" / "pricing.json").read_text())


def test_tiers_and_addons():
    q = quote(TABLE, width_mm=100, height_mm=60, mode="standard", vectorize_upgrade=False)
    assert (q.base_cents, q.puff_cents, q.vectorize_cents) == (1500, 0, 0)
    q = quote(TABLE, width_mm=150, height_mm=60, mode="3d_puff", vectorize_upgrade=True)
    assert q.total_cents == 2500 + 1000 + 1200
    assert [i["name"] for i in q.line_items()][1:] == ["3D puff digitizing", "Vectorize Artwork Upgrade"]


def test_too_large():
    with pytest.raises(SizeTooLarge):
        quote(TABLE, width_mm=400, height_mm=10, mode="standard", vectorize_upgrade=False)
