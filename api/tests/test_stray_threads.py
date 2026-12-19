"""The final check on the stitch file: no thread may join two objects."""
from pathlib import Path
from types import SimpleNamespace

import pyembroidery as pe

from app.services import stray_threads
from app.services.digitizer import Digitizer

PX = 96 / 25.4


def bar(pattern, x0, x1, y0=10.0, y1=13.0, step=0.4):
    """A satin bar: the needle zigzags between y0 and y1 from x0 to x1 (mm)."""
    x, top = x0, True
    while x <= x1 + 1e-6:
        pattern.add_stitch_absolute(pe.STITCH, round(x * 10), round((y0 if top else y1) * 10))
        x, top = x + step / 2, not top


def stitch_file(tmp_path, build, name="design.dst") -> Path:
    pattern = pe.EmbPattern()
    build(pattern)
    pattern.add_command(pe.END)
    path = tmp_path / name
    pe.write(pattern, str(path))
    return path


def test_a_stitch_from_one_letter_to_the_next_is_a_stray_thread(tmp_path):
    def build(p):
        bar(p, 10, 16)
        bar(p, 18, 24)          # the needle walks the 2 mm between them: a thread joining two letters
    found = stray_threads.find(stitch_file(tmp_path, build))
    assert len(found) == 1 and not found[0].jump
    assert 1.2 <= found[0].exposed_mm <= 2.3
    assert abs(found[0].end[0] - found[0].start[0]) > 1.5


def test_a_trim_between_the_letters_leaves_nothing_to_see(tmp_path):
    def build(p):
        bar(p, 10, 16)
        p.add_command(pe.TRIM)
        bar(p, 18, 24)
    assert stray_threads.find(stitch_file(tmp_path, build)) == []


def test_an_untrimmed_jump_is_a_stray_thread_too(tmp_path):
    def build(p):
        bar(p, 10, 16)
        p.add_stitch_absolute(pe.JUMP, 200, 115)   # needle up, no trim: the thread lies across
        bar(p, 24, 30)
    found = stray_threads.find(stitch_file(tmp_path, build))
    assert len(found) == 1 and found[0].jump and found[0].exposed_mm > 6


def test_letters_that_all_but_touch_may_share_a_thread(tmp_path):
    def build(p):
        bar(p, 10, 16)
        bar(p, 16.4, 22)        # 0.4 mm apart: nothing the eye can pick out
    assert stray_threads.find(stitch_file(tmp_path, build)) == []


def test_a_thread_covered_by_what_is_sewn_later_is_hidden(tmp_path):
    def build(p):
        bar(p, 10, 16)
        bar(p, 18, 24)
        p.add_command(pe.COLOR_CHANGE)
        bar(p, 15, 19, y0=9, y1=14)      # a later colour sews over the gap
    assert stray_threads.find(stitch_file(tmp_path, build)) == []


def test_a_thread_lying_on_an_earlier_layer_still_shows(tmp_path):
    def build(p):
        bar(p, 5, 30, y0=6, y1=17)       # the backdrop, sewn first
        p.add_command(pe.COLOR_CHANGE)
        bar(p, 10, 16)
        bar(p, 18, 24)                   # letters on the backdrop, joined by a thread
    found = stray_threads.find(stitch_file(tmp_path, build))
    assert [s.block for s in found] == [1]


def test_a_line_that_is_meant_to_be_a_line_is_not_a_stray(tmp_path):
    def build(p):
        bar(p, 10, 16)
        p.add_command(pe.TRIM)
        for x in range(20, 41, 2):       # a running-stitch underline
            p.add_stitch_absolute(pe.STITCH, x * 10, 200)
    path = stitch_file(tmp_path, build)
    assert len(stray_threads.find(path)) == 10
    blocks = stray_threads.read_blocks(path)
    y = blocks[0][-1][0][1]
    x0 = min(a[0] for a, b, _ in blocks[0][-10:])
    assert stray_threads.find(path, [[(x0, y), (x0 + 20, y)]]) == []


def _job(tmp_path, trimmed):
    """A digitizer stand-in whose engine writes two bars joined by a thread until `a` trims after itself."""
    (tmp_path / "design.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{40 * PX}" height="{30 * PX}" viewBox="0 0 {40 * PX} {30 * PX}">'
        f'<path id="a" fill="#195b3b" d="M{10 * PX} {10 * PX}h{6 * PX}v{3 * PX}h-{6 * PX}z"/>'
        f'<path id="b" fill="#195b3b" d="M{18 * PX} {10 * PX}h{6 * PX}v{3 * PX}h-{6 * PX}z"/></svg>')

    def build(p):
        bar(p, 10, 16)
        if "a" in trimmed:
            p.add_command(pe.TRIM)
        bar(p, 18, 24)

    def run(step, args, **_):
        if args[:2] == ["params", "set"]:
            trimmed.update(args[args.index("--ids") + 1].split(","))
        return {}

    job = SimpleNamespace(ws=SimpleNamespace(work=tmp_path), spec=SimpleNamespace(job_id="j"), P="p",
                          cli=SimpleNamespace(log=[], run=run), strays=None,
                          _export_primary=lambda: stitch_file(tmp_path, build), _ids=lambda kind: [])
    job._stray_threads = lambda *a: Digitizer._stray_threads(job, *a)
    job._elements_at = lambda *a: Digitizer._elements_at(job, *a)
    return job


def test_the_engine_is_told_to_trim_where_a_stray_thread_starts_and_the_file_is_checked_again(tmp_path):
    trimmed: set[str] = set()
    job = _job(tmp_path, trimmed)
    Digitizer.verify_threads(job)
    assert trimmed == {"a"}                    # the shape the thread leaves from, not the one it arrives at
    rounds = [e for e in job.cli.log if e["step"] == "stray threads"]
    assert [e["found"] for e in rounds] == [1, 0] and rounds[0]["trim_after"] == ["a"]
    assert job.strays == []


def test_a_check_that_cannot_read_the_file_never_fails_the_order(tmp_path):
    job = _job(tmp_path, set())
    unreadable = tmp_path / "design.dst"
    job._export_primary = lambda: (unreadable.write_bytes(b"FAKE-dst"), unreadable)[1]
    job._stray_threads = lambda *a: (_ for _ in ()).throw(ValueError("unreadable stitch file"))
    Digitizer.verify_threads(job)
    assert job.strays is None and "note" in job.cli.log[-1]
