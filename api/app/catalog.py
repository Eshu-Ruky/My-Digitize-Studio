"""Built-in fonts and prices, from the JSON files shared with the web app."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import get_settings


@dataclass(frozen=True)
class Font:
    id: str
    family: str
    file: str
    stem_ratio: float
    puff_compatible: bool
    merge_joins: bool

    def path(self, fonts_dir: Path) -> Path:
        return fonts_dir / "files" / self.file


@dataclass(frozen=True)
class FontCatalog:
    fonts: dict[str, Font]
    puff_column_min_mm: float
    puff_column_max_mm: float

    def puff_height_range_mm(self, font: Font) -> tuple[float, float]:
        """Cap heights at which the font's stems are 3-7 mm wide (3d-puff skill)."""
        return (self.puff_column_min_mm / font.stem_ratio,
                self.puff_column_max_mm / font.stem_ratio)


def load_font_catalog(path: Path) -> FontCatalog:
    data = json.loads(path.read_text())
    fonts = {
        f["id"]: Font(id=f["id"], family=f["family"], file=f["file"],
                      stem_ratio=float(f["stem_ratio"]),
                      puff_compatible=bool(f["puff_compatible"]),
                      merge_joins=bool(f.get("merge_joins", False)))
        for f in data["fonts"]
    }
    return FontCatalog(fonts=fonts,
                       puff_column_min_mm=float(data["puff_column_min_mm"]),
                       puff_column_max_mm=float(data["puff_column_max_mm"]))


@lru_cache
def font_catalog() -> FontCatalog:
    return load_font_catalog(get_settings().fonts_dir / "catalog.json")


@lru_cache
def pricing_table() -> dict:
    return json.loads(get_settings().pricing_file.read_text())
