from pathlib import Path

from app.services.digitizer import text_gap_mm
from app.services.lettering_check import check_lettering

FONTS = Path(__file__).parents[2] / "fonts" / "files"


def test_bold_puff_lettering_at_a_good_size_passes():
    assert check_lettering(FONTS / "ArchivoBlack-Regular.ttf", "ACE", 20, "3d_puff") == []


def test_small_puff_counters_and_tight_gaps_are_flagged():
    found = check_lettering(FONTS / "ArchivoBlack-Regular.ttf", "ABE", 10, "3d_puff")
    kinds = {(f.kind, f.chars) for f in found}
    assert ("counter", "A") in kinds and ("counter", "B") in kinds and ("gap", "AB") in kinds
    assert all("mm" in f.message for f in found)


def test_script_fonts_skip_gaps_but_check_counters():
    assert check_lettering(FONTS / "Lobster-Regular.ttf", "Amelia", 18, "standard", script=True) == []
    small = check_lettering(FONTS / "Lobster-Regular.ttf", "Amelia", 8, "standard", script=True)
    assert [(f.kind, f.chars) for f in small] == [("counter", "e")]


def test_gap_under_artwork_grows_with_letter_height():
    assert text_gap_mm(10) == 5.0
    assert text_gap_mm(20) == 8.0
