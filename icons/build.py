"""Builds icons.otf from the SVG files. Only needed after changing an icon.

Needs fonttools: python3 -m venv /tmp/venv && /tmp/venv/bin/pip install fonttools
"""
import json
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.misc.transform import Transform
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib import SVGPath

HERE = Path(__file__).resolve().parent
FAMILY = "ASCII Quota Icons"
SIZE, WIDTH, MIDDLE = 860, 1000, 365  # MIDDLE is half the height of a capital letter

icons = json.loads((HERE / "icons.json").read_text())
glyphs = {".notdef": T2CharStringPen(WIDTH, None).getCharString()}
for name in icons:
    drawing = DecomposingRecordingPen({})
    SVGPath(str(HERE / f"{name}.svg")).draw(drawing)
    bounds = BoundsPen(None)
    drawing.replay(bounds)
    left, top, right, bottom = bounds.bounds
    scale = SIZE / max(right - left, bottom - top)
    # Centered, and upside down because SVG counts from the top
    place = Transform().translate(WIDTH / 2, MIDDLE).scale(scale, -scale).translate(
        -(left + right) / 2, -(top + bottom) / 2)
    pen = T2CharStringPen(WIDTH, None)
    drawing.replay(TransformPen(pen, place))
    glyphs[name] = pen.getCharString()

font = FontBuilder(1000, isTTF=False)
font.setupGlyphOrder(list(glyphs))
font.setupCharacterMap({ord(char): name for name, char in icons.items()})
font.setupCFF("ASCIIQuotaIcons", {"FullName": FAMILY}, glyphs, {})
font.setupHorizontalMetrics({name: (WIDTH, 0) for name in glyphs})
font.setupHorizontalHeader(ascent=880, descent=-120)
font.setupNameTable({"familyName": FAMILY, "styleName": "Regular", "psName": "ASCIIQuotaIcons"})
font.setupOS2(sTypoAscender=880, sTypoDescender=-120, usWinAscent=880, usWinDescent=120)
font.setupPost()
font.save(HERE / "icons.otf")
