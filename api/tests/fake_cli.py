#!/usr/bin/env python3
"""Stand-in for cli-anything-inkstitch in tests: records each call and prints
the JSON payload shapes the real CLI returns (skills/cli-anything-inkstitch/
references/commands.md). Set FAKE_CLI_LOG to a file to record calls and
FAKE_CLI_FAIL to "group command" to make that command fail with exit 3."""
import io
import json
import os
import sys
import zipfile
from pathlib import Path

args = sys.argv[1:]
assert args[0] == "--json", "--json must come before the command (SKILL.md rule 1)"
args = args[1:]
group, cmd = args[0], args[1] if len(args) > 1 else ""

if os.environ.get("FAKE_CLI_LOG"):
    with open(os.environ["FAKE_CLI_LOG"], "a") as fh:
        fh.write(json.dumps(args) + "\n")


def opt(name, default=None):
    return args[args.index(name) + 1] if name in args else default


state_file = Path.cwd() / "fake_state.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {"elements": []}


def save():
    state_file.write_text(json.dumps(state))


def out(payload, code=0):
    print(json.dumps(payload))
    sys.exit(code)


if os.environ.get("FAKE_CLI_FAIL") == f"{group} {cmd}":
    out({"error": {"type": "EngineError", "message": "engine exploded"}}, 3)

if group == "document" and cmd == "import-image":
    # one narrow bar (satin) and one big block (fill), fitted to --width-mm
    _w = float(opt("--width-mm") or 100)
    Path(opt("--svg-out")).write_text(
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{_w}mm' height='{_w / 2:g}mm' viewBox='0 0 378 189'>"
        "<path id='color_0' fill='#ff0000' d='M0 0h378v15h-378z'/>"
        "<path id='color_1' fill='#0000ff' d='M0 40h378v149h-378z'/></svg>")
    state["elements"] = [{"id": "color_0", "stitch_type": "auto_fill"}]
    save()
    out({"layers": [{"group": "color_0", "color": "#ff0000"}]})
if group == "document" and cmd == "import-design":
    # a design from the Design Studio: the tests' projects name the stitch file it sews to
    state["design_stitches"] = json.loads(Path(opt("--design")).read_text())["fake_stitches"]
    save()
    out({"svg": opt("--svg-out"), "objects": [], "unsupported": []})
if group == "export" and cmd == "file" and state.get("design_stitches"):
    import pyembroidery
    pyembroidery.write(pyembroidery.read(state["design_stitches"]), opt("--out"))
    out({"out": opt("--out"), "format": opt("--format")})
if group == "artwork" and cmd == "redraw":
    # The real one cleans the model's SVG and compares it with the picture. Here a blue
    # drawing is "another picture"; any other keeps its shapes, without the white page.
    raw = Path(opt("--redraw")).read_text()
    if "#0000ff" in raw:
        out({"accepted": False, "reason": "the redraw doesn't match the picture", "match": 0.41,
             "worst_patch_miss": 1.0, "svg": None})
    import re
    n = iter(range(2, 100))
    shapes = "".join(re.sub("<path", lambda m: f'<path id="redraw-{next(n)}"', shape)
                     for shape in re.findall(r"<path[^>]*/>", raw) if "#ffffff" not in shape)
    Path(opt("--out")).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">{shapes}</svg>')
    Path(opt("--details")).write_text(json.dumps({"lines": []}))
    out({"accepted": True, "reason": None, "match": 1.0, "worst_patch_miss": 0.0, "svg": opt("--out"),
         "colors": 2, "shaded": False, "lettering": []})
if group == "document" and cmd == "open":
    assert Path(opt("--svg")).exists()
    out({"svg": opt("--svg")})
if group == "document" and cmd == "prep":
    # the real prep assigns ids to every element (SKILL.md rule 9)
    import re
    svg = Path.cwd() / "design.svg"
    n = iter(range(1, 1000))
    svg.write_text(re.sub(r"<path(?![^>]*\sid=)", lambda m: f"<path id='elem_{next(n)}'", svg.read_text()))
    out({"ids_assigned": True})
if group == "document" and cmd == "import-machine":
    # the stitch-file resizer: remember the file; `export file` sews it back.
    # FAKE_CLI_MACHINE: "manual" = one run was not recognised; "double-underlay"
    # = a fill with the same underlay angle twice; "shifted" = the rebuilt
    # design sews its second half 3 mm to the side; "shifted-resized" = only
    # once it has been resized.
    mode = os.environ.get("FAKE_CLI_MACHINE", "")
    state.update({"machine": opt("--file"), "scale": 1.0})
    save()
    angle = "90 90" if mode == "double-underlay" else "90"
    Path(opt("--svg-out")).write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' xmlns:inkstitch='http://inkstitch.org/namespace'>"
        f'<path id="fill_1" inkstitch:row_spacing_mm="0.25" inkstitch:fill_underlay_angle="{angle}"/>'
        '<path id="satin_2" inkstitch:zigzag_spacing_mm="0.4"/></svg>')
    elements = {"satin": 1, "fill": 1, "running": 0, "manual": 1 if mode == "manual" else 0}
    out({"svg": opt("--svg-out"), "mode": "recognized", "elements": elements,
         "blocks": [{"block": 1, "color": "#293133", "elements": elements}]})
if group == "document" and cmd == "resize" and "--scale" in args:
    state["scale"] = state.get("scale", 1.0) * float(opt("--scale"))
    save()
    out({"scale": float(opt("--scale")), "recalculated": {}, "kept_hand_set": {}})
if group == "document" and cmd == "resize":
    w, h = (float(x) for x in opt("--fit").split("x"))
    out({"size_mm": {"before": {"width": 10, "height": 10}, "after": {"width": w, "height": h * 0.5}}})
if group == "element" and cmd == "list":
    out({"elements": state["elements"], "count": len(state["elements"])})
if group == "tools" and cmd == "shapes-to-satin":
    assert opt("--ids"), "shapes are chosen by width before shapes-to-satin"
    state["elements"] = [{"id": "s1", "stitch_type": "satin_column"},
                         {"id": "f1", "stitch_type": "auto_fill"},
                         {"id": "r1", "stitch_type": "running_stitch"},
                         {"id": "r2", "stitch_type": "running_stitch"}]
    save()
    out({"shapes": 2})
if group == "tools" and cmd == "text-to-satin":
    assert Path(opt("--font")).exists(), "font file must exist"
    state["elements"] += [{"id": "t1", "stitch_type": "satin_column"},
                          {"id": "t2", "stitch_type": "satin_column"}]
    save()
    out({"letters": 2, "failed_plans": []})
if group == "tools" and cmd == "puff":
    if os.environ.get("FAKE_CLI_NO_PUFF"):
        out({"error": {"type": "UserError", "message": "no column can be puffed: s1: 0.4 mm at "
                       "its narrowest"}}, 1)
    ids = opt("--ids").split(",")
    out({"dry_run": "--dry-run" in args, "columns": [{"id": i} for i in ids], "skipped": [],
         "findings": []})
if group == "validate" and cmd == "lint":
    warnings = [{"severity": "warning", "check": "stitch_long", "message": "a long stitch"}]
    if "trimmed" not in state:
        warnings.append({"severity": "warning", "object": "s1", "check": "jump_untrimmed",
                         "message": "20 mm needle-up move", "after": "s1"})
    out({"ok": True, "errors": [], "warnings": warnings})
if group == "validate" and cmd == "decode":
    out({"format": "dst", "stitches": 4321, "trims": 3, "color_changes": 1, "stops": 0,
         "bounding_box": {"width_mm": 90.0, "height_mm": 45.0}})
if group == "preview" and cmd == "generate":
    from PIL import Image
    png = Path(opt("--out")).with_suffix(".png")
    Image.new("RGBA", (400, 200), (200, 0, 0, 255)).save(png)
    out({"svg": opt("--out"), "raster": str(png), "raster_dpi": 200})
if group == "preview" and cmd == "realistic":
    from PIL import Image
    Image.new("RGB", (400, 200), (40, 60, 90)).save(opt("--out"))
    out({"preview": opt("--out"), "dpi": int(opt("--dpi"))})
if group == "params" and cmd == "set":
    if "--trim-after" in args:
        state["trimmed"] = opt("--ids").split(",")
        save()
    out({"ids": opt("--ids").split(","), "errors": []})
if group == "preview" and cmd == "stats":
    out({"stitch_count": 4300, "color_stops": [{"index": 0, "rgb": "#c8102e", "stitches": 4300}],
         "estimated_time_seconds": 380})
if group == "export" and cmd == "file" and state.get("machine"):
    import pyembroidery
    jef = {"trims": True, "trim_at": 3, "trim_distance": None}
    pattern = pyembroidery.read(state["machine"], jef if state["machine"].endswith(".jef") else None)
    mode = os.environ.get("FAKE_CLI_MACHINE", "")
    scale = state.get("scale", 1.0)
    shift = 30 if mode == "shifted" or (mode == "shifted-resized" and scale != 1.0) else 0  # 3 mm
    half = len(pattern.stitches) // 2
    for i, stitch in enumerate(pattern.stitches):
        stitch[0] = stitch[0] * scale + (shift if i >= half else 0)
        stitch[1] *= scale
    pyembroidery.write(pattern, opt("--out"), {"trims": True} if opt("--format") == "jef" else None)
    out({"out": opt("--out"), "format": opt("--format")})
if group == "export" and cmd == "file":
    Path(opt("--out")).write_bytes(b"FAKE-" + opt("--format").encode())
    out({"stitches": 4321, "engine_check": []})
if group == "document" and cmd == "set-thread-weight":
    # FAKE_CLI_SMALL_TEXT: the height (mm) of small lettering in the design's one colour
    small = os.environ.get("FAKE_CLI_SMALL_TEXT")
    choice = args[2]
    weight = int(choice) if choice != "auto" else 60 if small else 40
    state["weight"] = weight
    save()
    out({"choice": choice, "colors": {"#c8102e": {"weight": weight, "reason": "",
                                                    **({"smallest_text_mm": float(small)} if small else {})}},
         "needle": {40: "75/11", 60: "65/9"}[weight], "changed": {}, "warnings": [], "dry_run": False})
if group == "export" and cmd == "worksheet":
    Path(opt("--out")).write_bytes(b"%%PDF-%d" % state.get("weight", 40))
    out({"out": opt("--out")})
if group == "export" and cmd == "zip":
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in opt("--formats").split(","):
            z.writestr(f"design.{f}", b"%d" % state.get("weight", 40))
    Path(opt("--out")).write_bytes(buf.getvalue())
    out({"files": opt("--formats").split(",")})
out({})
