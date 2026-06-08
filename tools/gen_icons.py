#!/usr/bin/env python3
"""Generate toolbar icons for the extension (16px small + 26px big PNGs).

Everything is drawn with geometric primitives — no font glyphs — so the
icons render identically everywhere (special unicode glyphs came out as
tofu boxes on the build machine).

Run: .venv/bin/python tools/gen_icons.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "src" / "icons"
OUT.mkdir(parents=True, exist_ok=True)

GREEN = (0, 122, 94, 255)
GREY = (80, 80, 80, 255)
RED = (176, 0, 32, 255)
BLUE = (21, 101, 192, 255)
WHITE = (255, 255, 255, 255)

SCALE = 8  # supersample then downscale for smooth edges


def _canvas(px):
    big = px * SCALE
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), big


def _finish(img, px):
    return img.resize((px, px), Image.LANCZOS)


def draw_insert(px):
    """Green speech bubble with white quote marks — Insert Citation."""
    img, d, s = _canvas(px)
    m = s // 10
    body = [m, m, s - m, int(s * 0.72)]
    r = s // 6
    d.rounded_rectangle(body, radius=r, fill=GREEN)
    d.polygon([(int(s * 0.30), int(s * 0.70)), (int(s * 0.30), int(s * 0.92)),
               (int(s * 0.52), int(s * 0.70))], fill=GREEN)
    # two white "66" quotation marks
    qr = s // 9
    for cx in (int(s * 0.40), int(s * 0.62)):
        cy = int(s * 0.36)
        d.ellipse([cx - qr, cy - qr, cx + qr, cy + qr], fill=WHITE)
        d.polygon([(cx - qr, cy), (cx + qr // 2, cy),
                   (cx - qr, cy + qr * 2)], fill=WHITE)
    return _finish(img, px)


def draw_edit(px):
    """Pencil over a page — Edit Citation."""
    img, d, s = _canvas(px)
    d.rounded_rectangle([s // 7, s // 7, int(s * 0.78), int(s * 0.93)],
                        radius=s // 10, outline=GREY, width=s // 14)
    # diagonal pencil
    w = s // 7
    x1, y1 = int(s * 0.34), int(s * 0.74)
    x2, y2 = int(s * 0.82), int(s * 0.26)
    d.line([(x1, y1), (x2, y2)], fill=GREEN, width=w)
    # tip
    d.polygon([(x1 - w // 2, y1 - w // 2), (x1 + w, y1 + w // 3),
               (x1 + w // 3, y1 + w)], fill=(40, 40, 40, 255))
    # eraser end
    d.line([(x2 - s // 20, y2 + s // 20), (x2 + s // 12, y2 - s // 12)],
           fill=RED, width=w)
    return _finish(img, px)


def draw_bib(px):
    """Stacked text lines — Insert Bibliography."""
    img, d, s = _canvas(px)
    w = s // 11
    n = 4
    top, bottom = s // 6, int(s * 0.82)
    gap = (bottom - top) / (n - 1)
    for i in range(n):
        y = top + i * gap
        x2 = (s - s // 6) if i % 2 == 0 else int(s * 0.62)
        d.line([(s // 6, y), (x2, y)], fill=GREY, width=w)
        d.ellipse([s // 10 - w, y - w, s // 10 + w, y + w], fill=GREEN)
    return _finish(img, px)


def draw_refresh(px):
    """Circular arrow — Refresh."""
    img, d, s = _canvas(px)
    m = s // 5
    w = s // 8
    d.arc([m, m, s - m, s - m], start=30, end=300, fill=BLUE, width=w)
    cx, cy = s / 2, s / 2
    r = (s - 2 * m) / 2
    a = math.radians(30)
    ex, ey = cx + r * math.cos(a), cy + r * math.sin(a)
    head = s // 6
    d.polygon([(ex - head, ey - head // 2), (ex + head, ey - head // 2),
               (ex, ey + head)], fill=BLUE)
    return _finish(img, px)


def draw_prefs(px):
    """Three slider controls — Document Preferences."""
    img, d, s = _canvas(px)
    w = s // 14
    knob = s // 7
    rows = [int(s * 0.28), int(s * 0.5), int(s * 0.72)]
    knob_x = [int(s * 0.62), int(s * 0.38), int(s * 0.70)]
    for y, kx in zip(rows, knob_x):
        d.line([(s // 6, y), (s - s // 6, y)], fill=GREY, width=w)
        d.ellipse([kx - knob, y - knob, kx + knob, y + knob], fill=GREEN)
    return _finish(img, px)


def draw_unlink(px):
    """Red square with a white X — Unlink Citations."""
    img, d, s = _canvas(px)
    d.rounded_rectangle([s // 6, s // 6, s - s // 6, s - s // 6],
                        radius=s // 8, fill=RED)
    w = s // 9
    a, b = int(s * 0.34), int(s * 0.66)
    d.line([(a, a), (b, b)], fill=WHITE, width=w)
    d.line([(a, b), (b, a)], fill=WHITE, width=w)
    return _finish(img, px)


def draw_open_endnote(px):
    """Open book — Open EndNote."""
    img, d, s = _canvas(px)
    cx = s // 2
    top, bot = int(s * 0.30), int(s * 0.80)
    # two pages forming an open book
    spine_top, spine_bot = top, bot - s // 12
    d.polygon([(cx, spine_top), (s // 7, top + s // 12),
               (s // 7, bot), (cx, spine_bot)], fill=GREEN)
    d.polygon([(cx, spine_top), (s - s // 7, top + s // 12),
               (s - s // 7, bot), (cx, spine_bot)],
              fill=(0, 150, 116, 255))
    # page lines
    w = max(1, s // 40)
    for i in range(3):
        y = top + s // 6 + i * s // 9
        d.line([(int(s * 0.20), y + s // 24), (cx - s // 20, y)],
               fill=WHITE, width=w)
        d.line([(cx + s // 20, y), (int(s * 0.80), y + s // 24)],
               fill=WHITE, width=w)
    return _finish(img, px)


ICONS = {
    "open_endnote": draw_open_endnote,
    "insert_citation": draw_insert,
    "edit_citation": draw_edit,
    "insert_bibliography": draw_bib,
    "refresh": draw_refresh,
    "doc_prefs": draw_prefs,
    "unlink": draw_unlink,
}


def main():
    for name, fn in ICONS.items():
        for px in (16, 26):
            suffix = "" if px == 16 else "_26"
            fn(px).save(OUT / f"{name}{suffix}.png")
    print(f"wrote {len(ICONS) * 2} icons to {OUT}")


if __name__ == "__main__":
    main()
