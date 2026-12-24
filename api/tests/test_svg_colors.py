from app.services.svg_colors import apply_color_overrides, list_colors, normalize

SVG = b"""<svg xmlns="http://www.w3.org/2000/svg">
<style>.a{fill:#C8102E} .b { stroke: rgb(0, 0, 0) }</style>
<path class="a" d="M0 0h10v10z"/>
<path fill="#fff" stroke="navy" d="M0 0h5v5z"/>
<path style="fill:#c8102e;stroke-width:2" d="M1 1h5v5z"/>
<path fill="none" d="M1 1h5v5z"/>
<path fill="url(#g)" d="M1 1h5v5z"/>
</svg>"""


def test_normalize():
    assert normalize("#ABC") == "#aabbcc"
    assert normalize("rgb(255, 0, 10)") == "#ff000a"
    assert normalize("White") == "#ffffff"
    assert normalize("none") is None
    assert normalize("url(#g)") is None


def test_list_colors_reads_attrs_styles_and_css_blocks():
    assert list_colors(SVG) == ["#000000", "#000080", "#c8102e", "#ffffff"]


def test_apply_overrides_everywhere():
    out = apply_color_overrides(SVG, {"#C8102E": "#00ff00", "#000080": "#123456"})
    assert set(list_colors(out)) == {"#00ff00", "#123456", "#ffffff", "#000000"}
    assert b"stroke-width:2" in out


def test_entities_are_not_resolved():
    evil = b"""<?xml version="1.0"?><!DOCTYPE s [<!ENTITY x SYSTEM "file:///etc/passwd">]>
<svg xmlns="http://www.w3.org/2000/svg"><text fill="#000">&x;</text></svg>"""
    out = apply_color_overrides(evil, {"#000": "#fff"})
    assert b"root:" not in out


def test_paint_by_color_marks_chosen_colours():
    from app.services.svg_colors import paint_by_color
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg"><style>.w{fill:#F8FAFC}</style>'
           b'<path fill="#f8fafc"/><path style="fill:#1b2a4a;stroke:white"/><path class="w"/>'
           b'<path fill="none"/></svg>')
    out = paint_by_color(svg, {"#F8FAFC": "#ff0000", "#ffffff": "#00ff00"}, "#000000").decode()
    assert 'fill="#ff0000"' in out and "fill:#000000" in out and "stroke:#00ff00" in out
    assert ".w{fill:#ff0000}" in out and 'fill="none"' in out


def test_picture_size_finds_wrapped_pictures():
    from app.services.svg_colors import picture_size
    img = b'<image xlink:href="data:image/png;base64,AAAA"/>'
    head = b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
    assert picture_size(head + b' viewBox="0 0 675 195">' + img + b'</svg>') == (675.0, 195.0)
    assert picture_size(head + b' width="300px" height="100px">' + img + b'</svg>') == (300.0, 100.0)
    assert picture_size(head + b'>' + img + b'</svg>') == (1.0, 1.0)
    assert picture_size(b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h1v1z"/></svg>') is None
    assert picture_size(b'<svg xmlns="http://www.w3.org/2000/svg"><text>image</text></svg>') is None
    assert picture_size(b'<image not svg') is None
