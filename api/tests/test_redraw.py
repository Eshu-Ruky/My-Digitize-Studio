"""Reading what the CLI's `artwork redraw` wrote."""
import base64
import io
import json

import pytest
from PIL import Image

from app.services.redraw import RedrawRefused, clean

ROW = {"id": "redraw-lettering-1", "text": "OAK", "fill": "#ffffff", "style": "sans", "straight": True,
       "box": [1.0, 2.0, 5.0, 4.0], "region": [0, 1, 6, 5], "ids": ["redraw-lettering-1-1"], "font": "Anton-Regular",
       "match": 0.9, "recolored": False}


class Cli:
    def __init__(self, payload, line=None):
        self.payload, self.line = payload, line

    def run(self, step, args):
        self.args = args
        if self.line:
            with open(args[args.index("--details") + 1], "w") as fh:
                json.dump({"lines": [self.line]}, fh)
        return self.payload


def ask(cli, tmp_path, entry):
    return clean("<svg/>", tmp_path / "logo.jpg", cli=cli, work=tmp_path, fonts_dir=tmp_path / "fonts", entry=entry)


def test_an_accepted_redraw_comes_with_the_customers_letters(tmp_path):
    mask = Image.new("1", (6, 4), 0)
    mask.paste(1, (1, 1, 5, 3))
    buf = io.BytesIO()
    mask.save(buf, "PNG")
    cli = Cli({"accepted": True, "match": 0.99, "worst_patch_miss": 0.03, "colors": 3, "shaded": True,
               "lettering": [{"text": "OAK", "font": "Anton-Regular", "match": 0.9, "ids": ["redraw-lettering-1-1"]}]},
              {**ROW, "letters_png": base64.b64encode(buf.getvalue()).decode()})
    entry = {}
    got = ask(cli, tmp_path, entry)
    assert (tmp_path / "redraw-raw.svg").read_text() == "<svg/>" and got.svg == tmp_path / "redraw.svg" and got.shaded
    (line,) = got.lines
    assert line.letters.shape == (4, 6) and line.letters.sum() == 8 and line.letters[1, 1]
    assert line.box == (1.0, 2.0, 5.0, 4.0) and line.ids == ["redraw-lettering-1-1"]
    assert entry == {"match": 0.99, "worst_patch_miss": 0.03, "colors": 3,
                     "lettering": [{"text": "OAK", "font": "Anton-Regular", "match": 0.9}]}


def test_a_refused_redraw_says_why_and_keeps_the_numbers(tmp_path):
    entry = {}
    with pytest.raises(RedrawRefused, match="doesn't match"):
        ask(Cli({"accepted": False, "reason": "the redraw doesn't match the picture", "match": 0.96,
                 "worst_patch_miss": 0.53}), tmp_path, entry)
    assert entry["match"] == 0.96 and entry["worst_patch_miss"] == 0.53
