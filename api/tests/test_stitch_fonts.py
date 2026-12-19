"""Choosing one of Ink/Stitch's own embroidery fonts for a line of redrawn lettering."""
from pathlib import Path

import numpy as np
import pytest

from app.services import stitch_fonts
from app.services.redraw_svg import LetteringLine

PX = 96 / 25.4
OFL = "This Font Software is licensed under the SIL Open Font License, Version 1.1."


def font_folder(root: Path, name: str, licence: str | None) -> None:
    (root / name).mkdir()
    if licence is not None:
        (root / name / "LICENSE").write_text(licence)


@pytest.fixture
def fonts(tmp_path):
    root = tmp_path / "fonts"
    root.mkdir()
    font_folder(root, "blocky", OFL)
    font_folder(root, "stretchy", OFL)
    font_folder(root, "old_hand", "Released into the public domain.")
    font_folder(root, "hobby_only", "Creative Commons Licence CC-BY-NC-SA 4.0")
    font_folder(root, "share_alike", "Creative Commons Attribution License (CC BY-SA)")
    font_folder(root, "no_licence", None)
    font_folder(root, "emilio_applique", OFL)
    stitch_fonts.paid_work_fonts.cache_clear()
    return str(root)


def test_only_fonts_free_for_paid_work_are_used(fonts):
    assert stitch_fonts.paid_work_fonts(fonts) == {"blocky", "stretchy", "old_hand"}
    assert stitch_fonts.paid_work_fonts(fonts + "/missing") == frozenset()


def satin_svg(path: Path, x: float, y: float, w: float, h: float, group: str = "lettering_1") -> None:
    """A document with one satin column: a bar w x h px with its top-left corner at (x, y)."""
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkstitch="http://inkstitch.org/namespace" '
        f'viewBox="0 0 1200 400"><g id="{group}">'
        f'<path inkstitch:satin_column="True" d="M {x},{y} L {x + w},{y} M {x},{y + h} L {x + w},{y + h}"/>'
        f'<path d="M {x},{y} L {x + w},{y + h}"/></g></svg>')   # a travel run: no thread to see


def bar_line(**over) -> LetteringLine:
    """The customer's "letters": a bar 200 x 40 units at (100, 50), in a region with 10 units around it."""
    letters = np.zeros((60, 220), dtype=bool)
    letters[10:50, 10:210] = True
    line = LetteringLine(id="redraw-lettering-1", text="OAK", fill="#fff9e9", style="sans", straight=True,
                         box=(100.0, 50.0, 300.0, 90.0), region=(90, 40, 310, 100), letters=letters)
    for key, value in over.items():
        setattr(line, key, value)
    return line


def test_silhouette_is_the_thread_between_the_rails(tmp_path):
    satin_svg(tmp_path / "t.svg", 10, 20, 100, 20)
    area = stitch_fonts.silhouette(tmp_path / "t.svg", "lettering_1")
    assert area.bounds == (10, 20, 110, 40) and abs(area.area - 2000) < 1
    assert stitch_fonts.silhouette(tmp_path / "t.svg", "another_group") is None


def test_overlap_is_judged_centred_and_at_the_customers_size(tmp_path):
    satin_svg(tmp_path / "same.svg", 500, 300, 100, 20)       # same 5:1 bar, elsewhere and half the size
    match, k = stitch_fonts.overlap(stitch_fonts.silhouette(tmp_path / "same.svg", "lettering_1"), bar_line())
    assert match > 0.95 and k == pytest.approx(2.0)
    satin_svg(tmp_path / "tall.svg", 0, 0, 100, 100)          # a square is not that bar
    match, _ = stitch_fonts.overlap(stitch_fonts.silhouette(tmp_path / "tall.svg", "lettering_1"), bar_line())
    assert match < 0.3


class FakeCli:
    """Stands in for the CLI: `blocky` composes a 5:1 bar, the others a square; sizes follow --height-mm."""
    calls: list[list[str]] = []

    def __init__(self, folder: Path | None = None):
        self.folder = folder

    def run(self, step, args, check=True):
        FakeCli.calls.append(args)
        if args[:2] == ["font", "suggest"]:
            return {"suggestions": [{"font": "hobby_only", "keywords": []}, {"font": "stretchy", "keywords": []},
                                    {"font": "blocky", "keywords": ["tiny"]}, {"font": "old_hand", "keywords": []}]}
        if args[:2] == ["font", "compose"]:
            font = args[args.index("--font") + 1]
            height = float(args[args.index("--height-mm") + 1])
            x, y = (float(v) * PX for v in args[args.index("--at-mm") + 1].split(","))
            grow = height / 10
            if font == "old_hand":
                raise RuntimeError("no glyph in this font matched")
            w, h = (100 * grow, 20 * grow) if font in ("blocky", "stretchy") else (50 * grow, 50 * grow)
            satin_svg(self.folder / "trial.svg", x, y - h, w, h)     # sits on the baseline start
            return {"group": "lettering_1",
                    "warnings": ["scale exceeds the font's maximum"] if font == "stretchy" and height != 10 else []}
        return {}


def choose(fonts, tmp_path, outline_match, line=None):
    FakeCli.calls = []
    return stitch_fonts.choose(line or bar_line(), 0.6, outline_match, cli=FakeCli(), make_runner=FakeCli,
                               scratch=tmp_path / "trials", fonts_dir=fonts)


def test_the_closest_font_that_sews_at_this_size_is_chosen(fonts, tmp_path):
    choice, tried = choose(fonts, tmp_path, outline_match=0.6)
    # stretchy matches as well but would be past its size range; hobby_only is never tried (licence)
    assert choice.font == "blocky" and choice.match > 0.95 and choice.tiny
    assert {name for name, _ in tried} == {"blocky", "stretchy"}
    assert not any("hobby_only" in call for call in FakeCli.calls)
    # the customer's letters are 200 x 40 units = 120 x 24 px in the document: 1.2 x the trial's size
    assert choice.height_mm == pytest.approx(12.0)
    # and their centre (200, 70 units = 120, 42 px) is where the composed bar's centre lands
    x, y = choice.at_mm[0] * PX, choice.at_mm[1] * PX
    assert (x + 60, y - 12) == pytest.approx((120, 42), abs=0.5)


def test_the_outline_stays_when_it_matches_the_customers_letters_better(fonts, tmp_path):
    line = bar_line()
    line.letters[10:50, 10:110] = False      # only half of what `blocky` draws is in the picture
    choice, tried = choose(fonts, tmp_path, outline_match=0.9, line=line)
    assert choice is None and tried[0][0] in ("blocky", "stretchy") and 0.4 < tried[0][1] < 0.6
    choice, _ = choose(fonts, tmp_path, outline_match=0.52, line=line)       # a near tie goes to the digitized font
    assert choice is not None and choice.font == "blocky"


def test_lettering_on_a_curve_or_without_a_picture_keeps_its_outline(fonts, tmp_path):
    assert choose(fonts, tmp_path, 0.0, bar_line(straight=False)) == (None, [])
    assert choose(fonts, tmp_path, 0.0, bar_line(letters=None, box=None, region=None)) == (None, [])
    assert FakeCli.calls == []


def test_composed_lettering_gets_its_thread_colour(tmp_path):
    satin_svg(tmp_path / "d.svg", 0, 0, 10, 2)
    stitch_fonts.colour_group(tmp_path / "d.svg", "lettering_1", "#fff9e9")
    text = (tmp_path / "d.svg").read_text()
    assert text.count("stroke:#fff9e9") == 2 and text.count("fill:none") == 2
