"""Small copies of the site's fonts. Run by hand when a page starts using a new icon: python3 tools/fonts_small.py  (needs fonttools, brotli)
Headings: Newsreader at weight 400 on its own, and 500-600 in a second file only the pages that use it fetch. Inter without its
alternate letters. Icons: only the ones the site shows; any other icon still loads from the full file (unicode-range in slim.py)."""
import os
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from slim import ICONS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); F = "conference/assets/fonts/"; OUT = "actlc-assets/fonts/"
UP = "wp-content/uploads/elementor/google-fonts/fonts/inter-ucc73fwrk3iltehus_nvmrmxcp50sjia1zl7.woff2"
BB = "wp-content/plugins/buddyboss-platform/bp-templates/bp-nouveau/icons/fonts/lined.0f5edfe6.woff2"


def save(font, path, chars=None, features=None):
    if chars:
        o = subset.Options(); o.layout_features = features or ["*"]; o.notdef_outline = True; o.name_IDs = ["*"]
        s = subset.Subsetter(o); s.populate(unicodes=chars); s.subset(font)
    if "glyf" in font and "gvar" not in font:                          # the icon font states a left edge of 0 for every icon: give the real one, or they shift
        for g in font.getGlyphOrder():
            xy = font["glyf"][g].getCoordinates(font["glyf"])[0] if font["glyf"][g].numberOfContours else []
            font["hmtx"][g] = (font["hmtx"][g][0], min((x for x, _ in xy), default=0))
    font.flavor = "woff2"; os.makedirs(os.path.dirname(os.path.join(ROOT, path)), exist_ok=True); font.save(os.path.join(ROOT, path)); print(path, os.path.getsize(os.path.join(ROOT, path)) // 1024, "KB")


if __name__ == "__main__":
    font = lambda p: TTFont(os.path.join(ROOT, p))
    save(instancer.instantiateVariableFont(font(F + "newsreader-latin.woff2"), {"wght": 400}), F + "newsreader-400.woff2")
    save(instancer.instantiateVariableFont(font(F + "newsreader-latin.woff2"), {"wght": (500, 600)}), F + "newsreader-500-600.woff2")
    t = font(UP); save(t, OUT + "inter.woff2", list(t.getBestCmap()), ["kern", "liga", "calt", "ccmp", "locl", "mark", "mkmk", "tnum"])
    save(font(BB), OUT + "bb-icons.woff2", [int(x, 16) for x in ICONS])
