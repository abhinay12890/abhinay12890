#!/usr/bin/env python3
"""Render the original "X Marks the Signal" GitHub profile artwork.

Every image is hand-built SVG: no third-party cards, no web fonts, no logos or
game assets. Lettering is drawn as outlines from OFL fonts (see licenses/).
Usage (from the profile repo root):  python scripts/render.py
"""
import hashlib
import html
import json
import math
import random
import re
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"
GLYPHS = json.loads((HERE / "glyphs.json").read_text(encoding="utf-8"))["fonts"]
RAW = "https://raw.githubusercontent.com/abhinay12890/abhinay12890/main/assets"
W = 1000

# ---------------------------------------------------------------------------
# Palettes: dark = Odyssey night (obsidian, gold, Aegean teal)
#           light = Uncharted chart (parchment, sepia ink, sea wash, wax)
# ---------------------------------------------------------------------------
DARK = dict(
    page="#0D1117", bg0="#05121B", bg1="#0A1E2A", bg2="#103341",
    panel="#0A1B25", panel2="#103040", panel3="#164353",
    ink="#F4E8D1", ink_soft="#D9CBB0", muted="#98A9AC",
    gold="#D9A94E", gold_hi="#F4D283", gold_lo="#8A6530",
    teal="#4DB5AE", teal_hi="#86DAD2", teal_lo="#1A5D67",
    ember="#EA6A44", ember_hi="#FFA079", ember_deep="#8E2D1C",
    sea1="#1A4E5C", sea2="#0A2431",
    land="#1C5B5B", land_stroke="#D9A94E",
    wax="#A33427", wax_hi="#D86B52", wax_lo="#651A12", wax_text="#F5DCA8",
    mist="#0B2532",
)
LIGHT = dict(
    page="#FFFFFF", bg0="#F4E9CF", bg1="#EBDAB6", bg2="#DCC498",
    panel="#F4E8CE", panel2="#EAD8B4", panel3="#E0CBA2",
    ink="#2B2116", ink_soft="#4B3B27", muted="#7A674B",
    gold="#99641E", gold_hi="#BF8830", gold_lo="#B49A6D",
    teal="#1C6A72", teal_hi="#2E8C92", teal_lo="#7BA9A6",
    ember="#A53425", ember_hi="#C95539", ember_deep="#772015",
    sea1="#D3E3D8", sea2="#B5D0C7",
    land="#E7D2A8", land_stroke="#7C5B2D",
    wax="#9E3024", wax_hi="#C75B43", wax_lo="#6F1D14", wax_text="#F6DDA9",
    mist="#E3EFE7",
)

# ---------------------------------------------------------------------------
# Font outlines
# ---------------------------------------------------------------------------

def gw(s, font, size, track=0.0):
    """Width in px of a string (track in px between glyphs)."""
    f = GLYPHS[font]
    k = size / f["upm"]
    total = 0.0
    for c in s:
        g = f["glyphs"].get(c)
        if g is None:
            raise KeyError(f"Glyph {c!r} missing from font {font!r}")
        total += g[0] * k + track
    return total - track if s else 0.0


def T(s, font, size, x, y, fill, anchor="start", track=0.0, opacity=None, extra=""):
    """Draw text as glyph paths. (x, y) is the baseline origin."""
    if not s:
        return ""
    f = GLYPHS[font]
    k = size / f["upm"]
    if anchor != "start":
        w = gw(s, font, size, track)
        x -= w / 2 if anchor == "middle" else w
    paths, pen = [], 0.0
    step = track / k
    for c in s:
        g = f["glyphs"].get(c)
        if g is None:
            raise KeyError(f"Glyph {c!r} missing from font {font!r}")
        adv, d = g
        if d:
            paths.append(f'<path transform="translate({pen:.1f} 0)" d="{d}"/>')
        pen += adv + step
    op = "" if opacity is None else f' opacity="{opacity}"'
    return (f'<g transform="translate({x:.2f} {y:.2f}) scale({k:.6f} {-k:.6f})" '
            f'fill="{fill}"{op} {extra}>{"".join(paths)}</g>')


def fit(s, font, max_w, start, track=0.0, min_size=8.0):
    """Largest font size <= start that fits max_w."""
    size = start
    while size > min_size and gw(s, font, size, track) > max_w:
        size -= 0.5
    return size


def fit_text(s, font, max_w, start, x, y, fill, anchor="start", track=0.0, min_size=8.0, **kw):
    size = fit(s, font, max_w, start, track, min_size)
    return T(s, font, size, x, y, fill, anchor=anchor, track=track, **kw), size


def ring_text(s, font, size, cx, cy, r, fill, start=-90.0, justify=True, sweep=360.0,
              track=0.0, opacity=None):
    """Place glyphs around a circle, each upright relative to its angle."""
    f = GLYPHS[font]
    k = size / f["upm"]
    widths = []
    for c in s:
        g = f["glyphs"].get(c)
        if g is None:
            raise KeyError(f"Glyph {c!r} missing from font {font!r}")
        widths.append(g[0] * k)
    n = len(s)
    arc = math.radians(sweep) * r
    if justify:
        natural = sum(widths) + track * (n - 1)
        gap = (arc - natural) / n
        if gap < -size * 0.12:  # too tight; retry smaller
            return ring_text(s, font, size - 0.4, cx, cy, r, fill, start, True, sweep, track, opacity)
        step = [math.degrees((w + gap) / r) for w in widths]
        cur = start
    else:
        natural = sum(widths) + track * (n - 1)
        cur = start - math.degrees(natural / r) / 2
        step = [math.degrees((w + track) / r) for w in widths]
    out = []
    op = "" if opacity is None else f' opacity="{opacity}"'
    for c, w, da in zip(s, widths, step):
        mid = cur + math.degrees((w / 2) / r)
        if c != " ":
            out.append(
                f'<g transform="rotate({mid:.3f} {cx} {cy})">'
                f'{T(c, font, size, cx, cy - r, fill, anchor="middle")}</g>')
        cur += da
    return f'<g{op}>{"".join(out)}</g>'


# ---------------------------------------------------------------------------
# Shared ornaments
# ---------------------------------------------------------------------------

def P(d, fill="none", stroke="none", sw=1.5, opacity=None, extra=""):
    op = "" if opacity is None else f' opacity="{opacity}"'
    st = "" if stroke == "none" else f' stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"'
    return f'<path d="{d}" fill="{fill}"{st}{op} {extra}/>'


def line(x1, y1, x2, y2, stroke, sw=1.0, opacity=1.0, dash=None, cap="round"):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" '
            f'stroke-width="{sw}" opacity="{opacity}" stroke-linecap="{cap}"{d}/>')


def circle(cx, cy, r, fill="none", stroke="none", sw=1.5, opacity=1.0, extra=""):
    st = "" if stroke == "none" else f' stroke="{stroke}" stroke-width="{sw}"'
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"{st} opacity="{opacity}" {extra}/>'


def meander(x0, x1, y, color, opacity=0.6, unit=22, h=10, sw=1.4):
    """Greek key frieze: continuous baseline plus squared spiral hooks."""
    parts = [f'<g opacity="{opacity}">', line(x0, y, x1, y, color, sw, 1.0, cap="butt")]
    x = x0 + 3
    while x + unit - 6 <= x1:
        d = (f"M {x:.1f} {y} V {y - h} H {x + unit - 8:.1f} V {y - h + 6:.1f} "
             f"H {x + 6:.1f} V {y - h + 3.2:.1f} H {x + unit - 12:.1f}")
        parts.append(P(d, stroke=color, sw=sw))
        x += unit
    parts.append("</g>")
    return "".join(parts)


def diamond(cx, cy, r, fill, opacity=1.0, stroke="none", sw=1.0):
    pts = f"{cx},{cy-r} {cx+r},{cy} {cx},{cy+r} {cx-r},{cy}"
    return (f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{sw}" opacity="{opacity}"/>')


def compass_rose(cx, cy, r, p, dark, spin=True, opacity=1.0):
    """Faceted eight-point compass rose with outer ring and ticks."""
    g1 = p["gold_hi"] if dark else p["gold"]
    g2 = p["gold_lo"] if dark else "#6F5127"
    g3 = p["teal"] if dark else p["teal"]
    ink = p["ink"] if dark else p["ink"]
    parts = []
    parts.append(circle(cx, cy, r + 5, "none", p["gold"], 1.2, 0.85))
    parts.append(circle(cx, cy, r + 1.5, "none", p["gold"], 0.8, 0.5))
    for i in range(24):
        a = math.radians(i * 15)
        r1 = r + 1.5
        r2 = r + (4.2 if i % 6 == 0 else 2.8)
        parts.append(line(cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                          cx + r2 * math.cos(a), cy + r2 * math.sin(a), p["gold"], 1.0, 0.8))
    # 16 vertices: 8 tips + 8 inner valleys
    verts = []
    for i in range(16):
        ang = math.radians(i * 22.5 - 90)
        if i % 2 == 0:
            rad = r if (i // 2) % 2 == 0 else r * 0.62
        else:
            rad = r * 0.22
        verts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    for i in range(16):
        ax, ay = verts[i]
        bx, by = verts[(i + 1) % 16]
        col = (g1 if i % 2 == 0 else g2) if (i // 2) % 2 == 0 else (g3 if i % 2 == 0 else p["teal_lo"])
        parts.append(f'<polygon points="{cx},{cy} {ax:.2f},{ay:.2f} {bx:.2f},{by:.2f}" fill="{col}"/>')
    parts.append(circle(cx, cy, r * 0.07, p["panel"] if dark else p["bg0"], p["gold"], 1.0, 1.0))
    anim = ""
    if spin:
        anim = (f'<animateTransform attributeName="transform" attributeType="XML" type="rotate" '
                f'from="0 {cx} {cy}" to="360 {cx} {cy}" dur="200s" repeatCount="indefinite"/>')
    return f'<g opacity="{opacity}">{"".join(parts)}{anim}</g>'


def wax_seal(cx, cy, r, p, dark, spin=False):
    """Scalloped wax seal with an embossed KA monogram."""
    pts = []
    n = 40
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = r + (r * 0.075 if i % 2 == 0 else -r * 0.035)
        # slightly irregular wax puddle
        rr += r * 0.03 * math.sin(a * 3 + 0.7)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d = "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"
    gid = f"waxg{int(cx)}{int(cy)}"
    body = [
        f'<defs><radialGradient id="{gid}" cx="0.35" cy="0.3" r="0.85">'
        f'<stop offset="0" stop-color="{p["wax_hi"]}"/><stop offset="0.55" stop-color="{p["wax"]}"/>'
        f'<stop offset="1" stop-color="{p["wax_lo"]}"/></radialGradient></defs>',
        f'<ellipse cx="{cx + r*0.07:.1f}" cy="{cy + r*0.12:.1f}" rx="{r*1.02:.1f}" ry="{r*0.96:.1f}" fill="#000" opacity="{0.28 if dark else 0.18}"/>',
        f'<path d="{d}" fill="url(#{gid})" stroke="{p["wax_lo"]}" stroke-width="1.3"/>',
        circle(cx, cy, r * 0.76, "none", p["wax_text"], 1.1, 0.55),
        circle(cx, cy, r * 0.69, "none", p["wax_lo"], 1.6, 0.7),
        T("KA", "display", r * 0.74, cx, cy + r * 0.235, p["wax_text"], anchor="middle", track=0.6),
        diamond(cx, cy - r * 0.47, r * 0.06, p["wax_text"], 0.8),
    ]
    anim = ""
    if spin:
        anim = (f'<animateTransform attributeName="transform" attributeType="XML" type="rotate" '
                f'from="0 {cx} {cy}" to="360 {cx} {cy}" dur="150s" repeatCount="indefinite"/>')
    return f'<g>{"".join(body)}{anim}</g>'


def icon(name, x, y, size, color):
    """Simple original line icons drawn in a 24x24 box at (x, y)."""
    k = size / 24.0
    g = f'<g transform="translate({x:.2f} {y:.2f}) scale({k:.4f})" fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
    if name == "mail":
        s = '<rect x="3" y="5" width="18" height="14" rx="2.2"/><path d="M3.6 7.2 12 13.4l8.4-6.2"/>'
    elif name == "play":
        s = '<circle cx="12" cy="12" r="9.2"/><path d="M10 8.3 16 12l-6 3.7z" fill="' + color + '" stroke="none"/>'
    elif name == "github":
        s = '<circle cx="7" cy="5.5" r="2.1"/><circle cx="7" cy="18.5" r="2.1"/><circle cx="17" cy="8.5" r="2.1"/><path d="M7 7.6v8.8M17 10.6v1.6c0 3.3-10 1.4-10 4.2"/>'
    elif name == "linkedin":
        s = '<rect x="3" y="3" width="18" height="18" rx="3.2"/><path d="M8 10.6v6M8 7.6v.2M12 16.6v-6M12 13.1c0-2.6 4-2.9 4 .1v3.4"/>'
    elif name == "code":
        s = '<path d="M8.5 6.5 3 12l5.5 5.5M15.5 6.5 21 12l-5.5 5.5M13.6 4.5l-3.2 15"/>'
    elif name == "constellation":
        s = '<path d="M4.5 6.5 11 3.5l7.5 4-3.5 7-8.5 4-3-7.5zM11 3.5l1 10.5 5.5 7M5.5 18.2 12 14l4.5 9"/>'
        s = '<path d="M5 7 11 3.5l7 4.5-3 7.5-7.5 3.5L4.5 12zM11 3.5l.5 4M8.5 15l2-4 4.5 4.5"/>'
    elif name == "scales":
        s = '<path d="M12 4v16M7.5 20h9M5 8h14M5 8l-2.6 5.5a3 3 0 0 0 5.2 0zM19 8l-2.6 5.5a3 3 0 0 0 5.2 0z"/><circle cx="12" cy="4" r="1.2"/>'
    elif name == "bars":
        s = '<path d="M4 20h16M6.5 20v-5.5M11 20V9.5M15.5 20V13M20 20V5.5"/>'
    elif name == "ship":
        s = '<path d="M3 15.5h18l-3.2 4.5H6.4zM12 15.5V4M12 5.2l6.8 6.8H12zM2.5 22c2-1 3.5-1 5.5 0s3.5 1 5.5 0 3.5-1 5.5 0 2.5 1 3.5.7"/>'
    elif name == "arrow":
        s = '<path d="M4 12h15M13.5 6.5 19.5 12l-6 5.5"/>'
    else:
        s = ""
    return g + s + "</g>"


def ship(x, y, scale, p, dark, opacity=1.0, bob=True):
    """Original stylised Greek trireme. Local origin: waterline at the keel."""
    ink = p["ink"] if dark else p["ink"]
    gold = p["gold"]
    gold_hi = p["gold_hi"] if dark else p["gold"]
    wood = "#13313F" if dark else "#4A3521"
    hull = p["gold"] if dark else "#3B2A19"
    sail = p["ink"] if dark else "#EFE0C0"
    stripe = p["ember"] if dark else p["ember"]
    teal = p["teal"]
    parts = [
        # reflection / shadow
        f'<ellipse cx="6" cy="8" rx="88" ry="7" fill="{p["teal_lo"]}" opacity="{0.28 if dark else 0.2}"/>',
        # stern post curling up
        P("M -78 -22 C -88 -38 -82 -56 -68 -60 C -74 -48 -68 -38 -56 -32", stroke=hull, sw=5),
        # bow post with eye
        P("M 68 -24 C 82 -36 84 -54 72 -62 C 88 -54 92 -34 80 -20", stroke=hull, sw=5),
        # oars
    ]
    for i in range(8):
        ox = -46 + i * 13
        parts.append(line(ox, -8, ox - 13, 7, p["gold_lo"] if dark else "#6B512B", 2.2, 0.9))
    # hull: crescent
    parts.append(P("M -86 -24 C -66 2 -38 14 4 14 C 42 14 68 4 86 -26 C 66 -12 40 -4 6 -4 C -30 -4 -62 -10 -86 -24 Z",
                   fill=hull, stroke=hull, sw=2))
    parts.append(P("M -82 -19 C -62 -6 -32 0 4 0 C 40 0 64 -8 82 -21", stroke=gold_hi, sw=1.6, opacity=0.65))
    # shield row along the rail
    for i in range(7):
        sx = -52 + i * 17.5
        parts.append(circle(round(sx, 1), -11 - 0.045 * i, 4.6, p["ember"] if i % 2 == 0 else gold_hi,
                            p["gold_lo"], 0.8, 0.95))
    # mast
    parts.append(line(-6, -6, -6, -92, hull, 4.2, 1.0))
    # yard
    parts.append(line(-50, -86, 40, -78, hull, 4.2, 1.0))
    # square sail with curved foot
    parts.append(P("M -45 -84 C -22 -92 8 -90 35 -78 C 32 -58 22 -40 10 -30 C -10 -22 -32 -30 -48 -44 C -44 -58 -44 -72 -45 -84 Z",
                   fill=sail, stroke=gold, sw=1.3, opacity=0.96))
    parts.append(P("M -42 -62 C -18 -68 10 -64 32 -56", stroke=stripe, sw=5, opacity=0.92))
    parts.append(P("M -44 -51 C -20 -58 8 -54 26 -47", stroke=gold, sw=1.6, opacity=0.8))
    # emblem on sail: four-point star
    parts.append(diamond(-6, -73, 6.5, stripe if dark else p["teal"], 0.95))
    # pennant
    parts.append(P("M -6 -92 L 22 -97 L 10 -86 Z", fill=stripe))
    # little figurehead curl / crest
    parts.append(circle(72, -48, 3.0, gold_hi))
    g = f'<g transform="translate({x} {y}) scale({scale})" opacity="{opacity}">{"".join(parts)}</g>'
    if bob:
        g = (f'<g>{g}<animateTransform attributeName="transform" attributeType="XML" type="translate" '
             f'values="0 0; 0 -3.2; 0 0" dur="7s" repeatCount="indefinite"/></g>')
    return g


def waves(x0, x1, y, color, sw=1.5, opacity=0.5, gap=7.5, amp=2.6, period=30, shift=False):
    parts = [f'<g opacity="{opacity}">']
    n = int((x1 - x0) / period) + 1
    d = f"M {x0} {y}"
    for i in range(n):
        xa = x0 + i * period
        d += f" q {period/4} {-amp} {period/2} 0 t {period/2} 0"
    parts.append(P(d, stroke=color, sw=sw))
    parts.append(P(f"M {x0+10} {y+gap} q {period/4} {-amp} {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0 t {period/2} 0",
                   stroke=color, sw=sw * 0.8))
    parts.append("</g>")
    return "".join(parts)


def temple(x, y, w, h, color, fill="none", opacity=1.0, sw=1.6):
    """Tiny classical temple line drawing, top-left at (x, y)."""
    cols = 4
    parts = [f'<g opacity="{opacity}">']
    # pediment
    parts.append(P(f"M {x} {y+h*0.30} L {x+w/2} {y} L {x+w} {y+h*0.30} Z", fill=fill, stroke=color, sw=sw))
    parts.append(line(x - w * 0.04, y + h * 0.36, x + w * 1.04, y + h * 0.36, color, sw))
    parts.append(line(x, y + h * 0.34, x + w, y + h * 0.34, color, sw * 1.8, 0.9))
    # columns
    gap = w * 0.78 / (cols - 1)
    for i in range(cols):
        cx = x + w * 0.11 + i * gap
        parts.append(line(cx, y + h * 0.44, cx, y + h * 0.88, color, sw * 1.9))
        parts.append(line(cx - w * 0.035, y + h * 0.44, cx + w * 0.035, y + h * 0.44, color, sw))
    # steps
    parts.append(line(x - w * 0.06, y + h * 0.90, x + w * 1.06, y + h * 0.90, color, sw * 1.4))
    parts.append(line(x - w * 0.12, y + h, x + w * 1.12, y + h, color, sw * 1.4))
    parts.append("</g>")
    return "".join(parts)


def star4(x, y, r, fill, opacity=1.0, thin=0.28):
    pts = []
    for i in range(8):
        a = math.radians(i * 45 - 90)
        rad = r if i % 2 == 0 else r * thin
        pts.append(f"{x + rad*math.cos(a):.1f},{y + rad*math.sin(a):.1f}")
    return f'<polygon points="{" ".join(pts)}" fill="{fill}" opacity="{opacity}"/>'


# ---------------------------------------------------------------------------
# Hero
# ---------------------------------------------------------------------------

def island(cx, cy, s, seed, p, dark, opacity=1.0):
    """Blobby hand-drawn island centred on (cx, cy)."""
    rnd = random.Random(seed)
    n = 10
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rad = s * (0.72 + 0.32 * rnd.random())
        pts.append((cx + rad * math.cos(a) * 1.15, cy + rad * math.sin(a) * 0.72))
    d = f"M {pts[0][0]:.1f},{pts[0][1]:.1f} "
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        d += f"Q {x0:.1f},{y0:.1f} {mx:.1f},{my:.1f} "
    d += "Z"
    return P(d, fill=p["land"], stroke=p["land_stroke"], sw=1.1, opacity=(0.62 if dark else 0.72))


def hero(p, dark):
    CW, CH = 1000, 650
    cx, cy, R = 796, 290, 176
    clip_r = 144
    ink, gold, gold_hi, teal, ember = p["ink"], p["gold"], p["gold_hi"], p["teal"], p["ember"]
    defs = f'''
      <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="{p['bg0']}"/><stop offset="0.58" stop-color="{p['bg1']}"/><stop offset="1" stop-color="{p['bg2']}"/>
      </linearGradient>
      <radialGradient id="halo" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{teal}" stop-opacity="{0.36 if dark else 0.20}"/>
        <stop offset="0.55" stop-color="{gold}" stop-opacity="{0.16 if dark else 0.12}"/>
        <stop offset="1" stop-color="{teal}" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="moon" cx="0.4" cy="0.36" r="0.72">
        <stop offset="0" stop-color="{gold_hi}" stop-opacity="{0.34 if dark else 0.42}"/>
        <stop offset="0.75" stop-color="{gold}" stop-opacity="{0.16 if dark else 0.24}"/>
        <stop offset="1" stop-color="{gold}" stop-opacity="0.02"/>
      </radialGradient>
      <radialGradient id="sea" cx="0.42" cy="0.36" r="0.78">
        <stop offset="0" stop-color="{p['sea1']}"/><stop offset="1" stop-color="{p['sea2']}"/>
      </radialGradient>
      <radialGradient id="xglow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{p['ember_hi']}" stop-opacity="0.85"/>
        <stop offset="0.45" stop-color="{ember}" stop-opacity="0.38"/>
        <stop offset="1" stop-color="{ember}" stop-opacity="0"/>
      </radialGradient>
      <clipPath id="round"><rect x="0" y="0" width="{CW}" height="{CH}" rx="20"/></clipPath>
      <clipPath id="chart"><circle cx="{cx}" cy="{cy}" r="{clip_r}"/></clipPath>
      <linearGradient id="titleGold" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="{p['gold_hi']}"/><stop offset="1" stop-color="{gold}"/>
      </linearGradient>
    '''
    b = []
    b.append(f'<g clip-path="url(#round)">')
    b.append(f'<rect width="{CW}" height="{CH}" fill="url(#bg)"/>')

    # ---- wallpaper: stars (dark) or parchment grain (light) ----
    rnd = random.Random(11)
    if dark:
        for i in range(85):
            sx, sy = rnd.uniform(24, 976), rnd.uniform(34, 610)
            # keep the text block clean
            if sx < 600 and 50 < sy < 590 and rnd.random() < 0.86:
                continue
            sr = rnd.choice([0.8, 0.9, 1.0, 1.2, 1.5, 1.8])
            so = rnd.uniform(0.2, 0.75)
            tw = rnd.random() < 0.28
            an = (f'<animate attributeName="opacity" values="{so:.2f};{min(1, so+0.45):.2f};{so:.2f}" '
                  f'dur="{rnd.uniform(3.5, 8):.1f}s" begin="{rnd.uniform(0, 4):.1f}s" repeatCount="indefinite"/>') if tw else ""
            b.append(f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="{sr}" fill="{p["ink"]}" opacity="{so:.2f}">{an}</circle>')
        # a few four-point glints
        for gx, gy, gr in [(948, 78, 6), (612, 470, 4.5), (950, 398, 4), (40, 612, 3.5)]:
            b.append(star4(gx, gy, gr, gold_hi, 0.65))
    else:
        # warm stains + fibres + ink flecks
        b.append(f'<ellipse cx="270" cy="250" rx="330" ry="240" fill="#FFF6DF" opacity="0.35"/>')
        b.append(f'<ellipse cx="870" cy="560" rx="280" ry="170" fill="#C9A972" opacity="0.22"/>')
        rnd2 = random.Random(7)
        for i in range(170):
            fx, fy = rnd2.uniform(8, 992), rnd2.uniform(8, 642)
            ln = rnd2.uniform(4, 26)
            ang = rnd2.uniform(-0.35, 0.35)
            b.append(line(round(fx, 1), round(fy, 1), round(fx + ln, 1), round(fy + ln * ang, 1),
                          "#8A6B3D", rnd2.choice([0.5, 0.7, 0.9]), rnd2.uniform(0.05, 0.16)))
        for i in range(95):
            fx, fy = rnd2.uniform(10, 990), rnd2.uniform(10, 640)
            b.append(f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="{rnd2.uniform(0.5, 1.5):.1f}" fill="#6B4E2A" opacity="{rnd2.uniform(0.06, 0.18):.2f}"/>')

    # ---- halo + moon/sun behind chart ----
    b.append(circle(cx, cy, 300, "url(#halo)"))
    b.append(circle(cx, cy, 214, "url(#moon)"))
    b.append(circle(cx, cy, 204, "none", gold, 1.0, 0.35 if dark else 0.45))
    for i in range(72):
        a = math.radians(i * 5)
        r1 = 204
        r2 = 214 if i % 6 == 0 else 209
        b.append(line(cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                      cx + r2 * math.cos(a), cy + r2 * math.sin(a), gold, 1.1, 0.32 if dark else 0.45))

    # ---- medallion / sea chart ----
    b.append(circle(cx, cy, R, p["panel"], gold, 1.8, 1.0))
    b.append(circle(cx, cy, R - 5, "none", gold, 0.8, 0.45))
    b.append(circle(cx, cy, clip_r, "url(#sea)", gold, 1.4, 1.0))

    chart = []
    # sea texture rings / rhumb lines
    chart.append(circle(0, 0, 34, "none", teal, 0.8, 0.28))
    chart.append(circle(0, 0, 72, "none", teal, 0.8, 0.24))
    chart.append(circle(0, 0, 110, "none", teal, 0.8, 0.20))
    for i in range(12):
        a = math.radians(i * 30 + 12)
        chart.append(line(0, 0, 142 * math.cos(a), 142 * math.sin(a), teal, 0.7, 0.17))
    # tiny wave marks
    for wy, wx0 in [(-92, -10), (-70, 28), (52, -112), (84, -62), (28, 72), (96, 28), (-26, -118), (-98, 52)]:
        chart.append(P(f"M {wx0} {wy} q 5 -4.5 10 0 t 10 0", stroke=teal, sw=1.0, opacity=0.45))
    # islands
    chart.append(island(-66, -58, 37, 3, p, dark))
    chart.append(island(64, 38, 41, 8, p, dark))
    chart.append(island(8, 76, 25, 5, p, dark))
    chart.append(island(-88, 50, 22, 12, p, dark))
    # temple on the big north-west island
    chart.append(temple(-79, -76, 30, 26, gold_hi if dark else p["ink"], fill="none", opacity=0.95, sw=1.1))
    # hills on east island
    chart.append(P("M 42 39 L 53 23 L 61 34 L 70 20 L 83 39", stroke=p["gold"] if dark else p["ink"], sw=1.2, opacity=0.85))
    chart.append(P("M 50 42 L 58 32 L 64 39", stroke=p["gold"] if dark else p["ink"], sw=0.9, opacity=0.65))
    # dotted treasure route to the X
    route = "M -106 82 C -88 96 -48 94 -34 64 C -22 38 -62 22 -72 -2 C -80 -24 -48 -46 -24 -34 C -4 -24 -10 2 12 6 C 36 10 34 -26 58 -32"
    chart.append(f'<path d="{route}" fill="none" stroke="{p["gold_hi"] if dark else p["ink"]}" stroke-width="2.3" opacity="0.92" stroke-linecap="round" stroke-dasharray="0.5 9.5"/>')
    chart.append(f'<path d="{route}" fill="none" stroke="{gold_hi}" stroke-width="2.6" opacity="0.95" stroke-linecap="round" stroke-dasharray="14 232"><animate attributeName="stroke-dashoffset" values="246;0" dur="6.5s" repeatCount="indefinite"/></path>')
    for wpx, wpy in [(-106, 82), (-34, 64), (-72, -2), (12, 6)]:
        chart.append(circle(wpx, wpy, 3.4, p["panel"], gold_hi, 1.2, 1.0))
        chart.append(circle(wpx, wpy, 1.3, gold_hi))
    # the X: beacon
    X, Y = 58, -32
    chart.append(circle(X, Y, 34, "url(#xglow)"))
    for d0, r0, r1, dur in [("0s", 9, 42, "3.2s"), ("1.6s", 9, 42, "3.2s")]:
        chart.append(f'<circle cx="{X}" cy="{Y}" r="{r0}" fill="none" stroke="{p["ember_hi"]}" stroke-width="1.8" opacity="0.7">'
                     f'<animate attributeName="r" values="{r0};{r1}" dur="{dur}" begin="{d0}" repeatCount="indefinite"/>'
                     f'<animate attributeName="opacity" values="0.75;0" dur="{dur}" begin="{d0}" repeatCount="indefinite"/></circle>')
    chart.append(f'<g transform="translate({X} {Y})"><path d="M -10 -10 L 10 10 M 10 -10 L -10 10" stroke="{p["ember_deep"]}" stroke-width="8.5" stroke-linecap="round" fill="none" opacity="0.55"/><path d="M -8.5 -8.5 L 8.5 8.5 M 8.5 -8.5 L -8.5 8.5" stroke="{p["ember_hi"] if dark else p["ember"]}" stroke-width="4.4" stroke-linecap="round" fill="none"/></g>')
    # little glint near the X
    chart.append(star4(X + 16, Y - 16, 5, gold_hi, 0.9))
    b.append(f'<g clip-path="url(#chart)"><g transform="translate({cx} {cy})">{"".join(chart)}</g></g>')

    # decorative ring between chart and text
    b.append(circle(cx, cy, clip_r + 2, "none", gold, 1.5, 1.0))
    # bead ring
    for i in range(48):
        a = math.radians(i * 7.5)
        rr = 133
        b.append(circle(round(cx + rr * math.cos(a), 2), round(cy + rr * math.sin(a), 2), 1.25, gold, "none", 1, 0.8 if dark else 0.7))
    # ring inscription (justified full circle)
    ring_txt = "X MARKS THE SIGNAL  ·  KALAVAKURI ABHINAY  ·  FIELD CHART NO. I  ·  HYDERABAD, INDIA  ·  "
    b.append(ring_text(ring_txt, "mono", 9.3, cx, cy, 167, gold_hi if dark else p["ink"], start=-90, justify=True, track=0.2))

    # balls at cardinal points
    for ang, rr in [(0, 176), (90, 176), (180, 176), (270, 176), (45, R * 1.0), (135, R * 1.0), (225, R * 1.0), (315, R * 1.0)]:
        a = math.radians(ang)
        b.append(circle(round(cx + rr * math.cos(a), 2), round(cy + rr * math.sin(a), 2), 3.0, p["panel"], gold, 1.2, 1.0))

    # compass rose upper-left of chart
    b.append(compass_rose(646, 124, 41, p, dark))

    # ship + waves below the chart
    b.append(waves(590, 968, 548, teal, 1.5, 0.42))
    b.append(waves(576, 964, 568, gold if dark else p["ink"], 1.2, 0.26))
    b.append(ship(706, 540, 0.82, p, dark))
    # wax seal bottom-right
    b.append(wax_seal(930, 562, 31, p, dark, spin=False))
    # hand-written note
    b.append(f'<g transform="rotate(-2.4 606 596)">{T("X = the rare case that matters", "note", 26, 602, 598, teal if dark else p["ember"])}</g>')

    # frame friezes
    b.append(meander(34, 966, 31, gold, 0.42 if dark else 0.55, unit=22, h=9, sw=1.2))
    b.append(meander(34, 966, 630, gold, 0.42 if dark else 0.55, unit=22, h=9, sw=1.2))
    b.append(line(34, 37.5, 966, 37.5, gold, 0.8, 0.28))
    b.append(line(34, 616.5, 966, 616.5, gold, 0.8, 0.28))

    # ---- hero copy ----
    # eyebrow
    b.append(diamond(61, 74, 4.2, teal if dark else p["ember"]))
    b.append(T("FIELD JOURNAL  ·  VOL. I", "monob", 11.8, 74, 78.5, gold_hi if dark else p["gold"], track=2.6))
    # title line 1: X MARKS
    s1 = "X MARKS"
    size1 = fit(s1, "display", 496, 100, track=1.0)
    b.append(T("X", "display", size1, 51, 182, ember if dark else p["ember"], track=1.0))
    b.append(T(" MARKS", "display", size1, 51 + gw("X", "display", size1, 1.0), 182, p["ink"], track=1.0))
    # title line 2: THE SIGNAL.
    s2 = "THE SIGNAL."
    size2 = fit(s2, "display", 500, 88, track=0.8)
    if not dark:
        b.append(f'<rect x="52" y="{262-size2*0.84:.0f}" width="{gw(s2,"display",size2,0.8)+6:.0f}" height="{size2*0.9:.0f}" fill="{gold}" opacity="0.13" transform="rotate(-1.2 300 235)"/>')
    b.append(T(s2, "display", size2, 52, 262, "url(#titleGold)" if dark else p["ink"], track=0.8))
    # underline flourish
    b.append(line(54, 280, 152, 280, teal, 2.2, 0.95))
    b.append(diamond(160, 280, 3.5, teal, 1.0))
    # body
    body = ["Rare failures. Hidden lesions. Quiet revenue leaks.",
            "I build models and analyses that go looking for them,",
            "then show the evidence and state the limits."]
    for i, ln in enumerate(body):
        b.append(T(ln, "fell" if i == 0 else "felli", 21.5, 54, 325 + i * 29.5, p["ink"], opacity=0.94 if i == 0 else 0.86))
    # rule
    b.append(line(54, 422, 470, 422, gold, 0.9, 0.35))
    b.append(diamond(481, 422, 3.2, gold, 0.8))
    # name plate
    b.append(T("KALAVAKURI ABHINAY", "display", 31, 53, 470, gold_hi if dark else p["gold"], track=1.4))
    b.append(T("DATA SCIENTIST / ML ENGINEER  ·  IIT BHILAI ’24", "mono", 11.4, 54, 499, p["muted"], track=2.0))
    # pills
    def pill(label, x, y, fill, text_fill, stroke):
        wpx = gw(label, "monob", 10.2, 1.9) + 30
        return (f'<rect x="{x}" y="{y}" width="{wpx:.1f}" height="29" rx="14.5" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
                + T(label, "monob", 10.2, x + wpx / 2, y + 19.2, text_fill, anchor="middle", track=1.9)), wpx
    p1, w1 = pill("OPEN TO ENTRY-LEVEL ROLES", 54, 518, p["ember"] if not dark else p["gold"], p["wax_text"] if not dark else "#07161F", p["ember"] if not dark else p["gold_hi"])
    b.append(p1)
    p2, w2 = pill("HYDERABAD · INDIA", 54 + w1 + 11, 518, "none", gold_hi if dark else p["ink"], gold if dark else p["gold"])
    b.append(p2)

    # corner ornaments
    for (ox, oy, sx, sy) in [(26, 45, 1, 1), (974, 45, -1, 1), (26, 605, 1, -1), (974, 605, -1, -1)]:
        b.append(diamond(ox, oy, 3.4, gold, 0.75))
        b.append(line(ox, oy + sy * 7, ox, oy + sy * 19, gold, 1.0, 0.45))
        b.append(line(ox + sx * 7, oy, ox + sx * 19, oy, gold, 1.0, 0.45))

    b.append("</g>")
    b.append(f'<rect x="0.75" y="0.75" width="{CW-1.5}" height="{CH-1.5}" rx="19.25" fill="none" stroke="{gold}" stroke-width="1.5" opacity="0.55"/>')
    label = ("X marks the signal. Field journal of Kalavakuri Abhinay, data scientist and ML engineer, "
             "IIT Bhilai 2024, Hyderabad. Open to entry-level roles. A gold dotted route crosses an Aegean sea chart to a glowing X.")
    return svg(CW, CH, label, "".join(b), defs)


def svg(w, h, label, body, defs="", css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{xml_escape(label)}">'
            f'<defs>{defs}</defs><style>{css}</style>{body}</svg>\n')


# ---------------------------------------------------------------------------
# Link chips
# ---------------------------------------------------------------------------

CHIPS = [
    ("linkedin", "LINKEDIN", "https://www.linkedin.com/in/kalavakuri-abhinay", False),
    ("github", "GITHUB", "https://github.com/abhinay12890", False),
    ("mail", "EMAIL ME", "mailto:kalavakuriabhinay@iitbhilai.ac.in", True),
    ("play", "SKIN DEMO", "https://huggingface.co/spaces/abhinay1289/AI-Skin-Cancer-Detection", False),
]


def chip(label, icon_name, p, dark, solid=False):
    h = 40
    fs = 11.0
    tr = 1.9
    tw = gw(label, "monob", fs, tr)
    w = int(math.ceil(15 + 21 + 9 + tw + 17))
    if solid:
        fill, stroke, fg = (p["gold"], p["gold_hi"], "#07161F") if dark else (p["ember"], p["ember"], p["wax_text"])
        ic = "#07161F" if dark else p["wax_text"]
    else:
        fill, stroke = (p["panel2"], p["gold"]) if dark else ("#F6EBCF", p["gold"])
        fg = p["ink"]
        ic = p["gold_hi"] if dark else p["teal"]
    pts = f"9,1 {w-1},1 {w-1},{h-9} {w-9},{h-1} 1,{h-1} 1,9"
    body = [
        f'<polygon points="{pts}" fill="{fill}" fill-opacity="{0.96 if dark else 1}" stroke="{stroke}" stroke-width="1.4"/>',
        f'<polygon points="11,4.5 {w-4.5},4.5 {w-4.5},{h-13} {w-13},{h-4.5} 4.5,{h-4.5} 4.5,11" fill="none" stroke="{stroke}" stroke-width="0.7" opacity="0.35"/>',
        icon(icon_name, 15, 10, 20, ic),
        T(label, "monob", fs, 45, 25.3, fg, track=tr),
        diamond(w - 9, 9, 2.1, stroke, 0.8) if not solid else "",
    ]
    alt = label
    return svg(w, h, alt, "".join(body)), w


# ---------------------------------------------------------------------------
# Frieze ticker
# ---------------------------------------------------------------------------

def ticker(p, dark):
    CW, CH = 1000, 64
    gold = p["gold"]
    band = p["panel"] if dark else "#EAD9B5"
    items = ["OPEN TO ENTRY-LEVEL ROLES", "DATA SCIENTIST", "ML ENGINEER",
             "APPLIED AI ENGINEER", "HYDERABAD, INDIA"]
    fs, tr = 15.2, 2.5
    pieces, x = [], 0.0
    for i, s in enumerate(items):
        col = (p["ember_hi"] if dark else p["ember"]) if i == 0 else (p["gold_hi"] if dark else p["ink"])
        pieces.append(T(s, "display", fs, x, 38.5, col, track=tr))
        x += gw(s, "display", fs, tr)
        if i < len(items) - 1:
            pieces.append(star4(x + 18, 33, 4.3, gold, 0.9))
            x += 36
        else:
            pieces.append(star4(x + 18, 33, 4.3, gold, 0.9))
            x += 42
    run_w = x
    run = "".join(pieces)
    body = [
        f'<rect x="0" y="0" width="{CW}" height="{CH}" fill="{band}"/>',
        f'<rect x="0" y="0" width="{CW}" height="{CH}" fill="none" stroke="{gold}" stroke-width="1"/>',
        meander(0, 1000, 13.5, gold, 0.55 if dark else 0.65, unit=22, h=9, sw=1.25),
        meander(0, 1000, 58, gold, 0.55 if dark else 0.65, unit=22, h=9, sw=1.25),
        line(0, 15.5, 1000, 15.5, gold, 0.7, 0.3, cap="butt"),
        line(0, 55.5, 1000, 55.5, gold, 0.7, 0.3, cap="butt"),
        f'<g><animateTransform attributeName="transform" attributeType="XML" type="translate" from="0 0" to="{-run_w:.1f} 0" dur="38s" repeatCount="indefinite"/>'
        f'<g transform="translate(18 0)">{run}</g>'
        f'<g transform="translate({18 + run_w:.1f} 0)">{run}</g></g>',
    ]
    label = "Open to entry-level roles: Data Scientist, ML Engineer, Applied AI Engineer. Hyderabad, India."
    return svg(CW, CH, label, "".join(body))


# ---------------------------------------------------------------------------
# Section headings
# ---------------------------------------------------------------------------

def section(num, title, tag, p, dark):
    CW, CH = 1000, 122
    ink, gold = p["ink"], p["gold"]
    gold_hi = p["gold_hi"] if dark else p["gold"]
    num_size = 58
    num_w = gw(num, "cap", num_size, 1.0)
    body = []
    body.append(T(num, "cap", num_size, 42, 86, gold_hi, track=1.0))
    vx = 42 + num_w + 22
    body.append(line(vx, 38, vx, 92, gold, 1.3, 0.55))
    body.append(diamond(vx, 65, 4.2, gold_hi))
    body.append(diamond(vx, 47, 2.2, gold, 0.7))
    body.append(diamond(vx, 83, 2.2, gold, 0.7))
    tx = vx + 22
    title_size = fit(title, "display", 600, 44, track=2.2)
    body.append(T(title, "display", title_size, tx, 74, ink, track=2.2))
    body.append(T(tag, "mono", 10.8, tx + 2, 101, p["muted"], track=2.25))
    tw = gw(title, "display", title_size, 2.2)
    ox = tx + tw + 30
    if ox < 790:
        body.append(line(ox, 63, 892, 63, gold, 1.0, 0.4))
        body.append(star4(914, 63, 8.5, gold_hi, 0.9))
        body.append(diamond(938, 63, 3.6, gold, 0.8))
        body.append(diamond(950, 63, 2.2, gold, 0.55))
    else:
        body.append(star4(934, 63, 8.5, gold_hi, 0.9))
        body.append(diamond(954, 63, 3.2, gold, 0.8))
    label = f"Section {num}: {title}. {tag}"
    return svg(CW, CH, label, "".join(body))


# ---------------------------------------------------------------------------
# Field kit panel
# ---------------------------------------------------------------------------

KIT_ROWS = [
    ("code", "LANGUAGES & DATA", ["Python", "SQL", "Pandas", "NumPy", "Git"]),
    ("constellation", "MODELS", ["scikit-learn", "CatBoost", "XGBoost", "LightGBM", "TensorFlow / Keras", "EfficientNetB0"]),
    ("scales", "RIGOR & EXPLAINABILITY", ["Leakage-safe splits", "PR-AUC", "Validation-only thresholds", "Optuna", "Grad-CAM"]),
    ("bars", "ANALYTICS & BI", ["CTEs", "Window functions", "Power BI", "DAX"]),
    ("ship", "DELIVERY", ["FastAPI", "Docker", "pytest", "GitHub Actions", "Streamlit"]),
]


def kit(p, dark):
    CW, CH = 1000, 414
    gold, gold_hi, ink = p["gold"], (p["gold_hi"] if dark else p["gold"]), p["ink"]
    defs = f'''
      <linearGradient id="kb" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="{p['panel']}"/><stop offset="0.62" stop-color="{p['panel2']}"/><stop offset="1" stop-color="{p['panel'] if dark else p['panel2']}"/>
      </linearGradient>
      <radialGradient id="kglow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{p['teal']}" stop-opacity="{0.16 if dark else 0.12}"/><stop offset="1" stop-color="{p['teal']}" stop-opacity="0"/>
      </radialGradient>
      <clipPath id="kclip"><rect x="1" y="1" width="998" height="412" rx="17"/></clipPath>
    '''
    b = ['<g clip-path="url(#kclip)">']
    b.append(f'<rect width="{CW}" height="{CH}" fill="url(#kb)"/>')
    b.append(circle(868, 70, 260, "url(#kglow)"))
    # faint compass watermark bottom right
    b.append(f'<g opacity="0.10">{compass_rose(902, 342, 96, p, dark, spin=False, opacity=1.0)}</g>')
    # faint meander top
    b.append(meander(38, 962, 24, gold, 0.30 if dark else 0.38, unit=22, h=8, sw=1.1))
    top, rh = 42, 69
    text_x = 114
    max_w = 936 - text_x
    for i, (ic, label, items) in enumerate(KIT_ROWS):
        y0 = top + i * rh
        cy = y0 + 36
        b.append(circle(78, cy, 19.5, gold, "none", 1, 0.08))
        b.append(circle(78, cy, 19.5, "none", gold, 1.2, 0.75))
        b.append(icon(ic, 67.5, cy - 10.5, 21, gold_hi if dark else p["teal"]))
        b.append(T(label, "monob", 10.6, text_x, y0 + 22, gold_hi, track=2.5))
        # items line with gold separators, auto-fit
        def line_width(size):
            wpx = 0.0
            for j, it in enumerate(items):
                wpx += gw(it, "fell", size, 0.2)
                if j < len(items) - 1:
                    wpx += gw("  ·  ", "fell", size)
            return wpx
        size = 20.5
        while size > 15 and line_width(size) > max_w:
            size -= 0.25
        xx = text_x
        for j, it in enumerate(items):
            b.append(T(it, "fell", size, xx, y0 + 50, ink, track=0.2))
            xx += gw(it, "fell", size, 0.2)
            if j < len(items) - 1:
                b.append(T("  ·  ", "fell", size, xx, y0 + 50, gold))
                xx += gw("  ·  ", "fell", size)
        if i < len(KIT_ROWS) - 1:
            b.append(line(54, y0 + rh, 946, y0 + rh, gold, 0.9, 0.22))
            b.append(diamond(62, y0 + rh, 2.8, gold, 0.65))
            b.append(diamond(938, y0 + rh, 2.8, gold, 0.65))
    b.append("</g>")
    b.append(f'<rect x="0.75" y="0.75" width="{CW-1.5}" height="{CH-1.5}" rx="17.25" fill="none" stroke="{gold}" stroke-width="1.5" opacity="0.6"/>')
    b.append(f'<rect x="9" y="9" width="{CW-18}" height="{CH-18}" rx="12" fill="none" stroke="{gold}" stroke-width="0.8" opacity="0.25"/>')
    # corner diamonds
    for cx0, cy0 in [(24, 38), (976, 38), (24, 376), (976, 376)]:
        b.append(diamond(cx0, cy0, 3.0, gold, 0.75))
    label = ("Field kit. Languages and data: Python, SQL, Pandas, NumPy, Git. Models: scikit-learn, CatBoost, XGBoost, "
             "LightGBM, TensorFlow/Keras, EfficientNetB0. Rigor and explainability: leakage-safe splits, PR-AUC, "
             "validation-only thresholds, Optuna, Grad-CAM. Analytics and BI: CTEs, window functions, Power BI, DAX. "
             "Delivery: FastAPI, Docker, pytest, GitHub Actions, Streamlit.")
    return svg(CW, CH, label, "".join(b), defs)


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------

def footer(p, dark):
    CW, CH = 1000, 258
    gold, gold_hi, ink, teal = p["gold"], (p["gold_hi"] if dark else p["gold"]), p["ink"], p["teal"]
    defs = f'''
      <linearGradient id="fb" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="{p['bg0']}"/><stop offset="0.6" stop-color="{p['bg1']}"/><stop offset="1" stop-color="{p['bg2']}"/>
      </linearGradient>
      <clipPath id="fr"><rect x="0" y="0" width="{CW}" height="{CH}" rx="20"/></clipPath>
      <radialGradient id="fglow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{gold}" stop-opacity="{0.18 if dark else 0.20}"/><stop offset="1" stop-color="{gold}" stop-opacity="0"/>
      </radialGradient>
    '''
    b = ['<g clip-path="url(#fr)">']
    b.append(f'<rect width="{CW}" height="{CH}" fill="url(#fb)"/>')
    b.append(f'<ellipse cx="500" cy="118" rx="380" ry="120" fill="url(#fglow)"/>')
    if dark:
        rnd = random.Random(41)
        for i in range(48):
            sx, sy = rnd.uniform(20, 980), rnd.uniform(34, 230)
            if 160 < sx < 840 and 40 < sy < 228 and rnd.random() < 0.9:
                continue
            b.append(f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="{rnd.choice([0.8,1.0,1.2,1.5])}" fill="{p["ink"]}" opacity="{rnd.uniform(0.2,0.6):.2f}"/>')
    else:
        rnd2 = random.Random(43)
        for i in range(110):
            fx, fy = rnd2.uniform(8, 992), rnd2.uniform(8, 250)
            b.append(line(round(fx, 1), round(fy, 1), round(fx + rnd2.uniform(5, 22), 1), round(fy + rnd2.uniform(-4, 4), 1), "#8A6B3D", 0.7, rnd2.uniform(0.05, 0.13)))
        b.append(f'<ellipse cx="120" cy="40" rx="190" ry="90" fill="#FFF6DF" opacity="0.35"/>')
        b.append(f'<ellipse cx="900" cy="230" rx="220" ry="100" fill="#C9A972" opacity="0.18"/>')
    # waves along the bottom
    b.append(waves(40, 960, 236, teal, 1.4, 0.42))
    b.append(waves(30, 970, 247, gold, 1.1, 0.28))
    # frame friezes
    b.append(meander(30, 970, 26, gold, 0.42 if dark else 0.55, unit=22, h=9, sw=1.2))
    b.append(line(30, 32.5, 970, 32.5, gold, 0.8, 0.28))
    # compass left, seal right
    b.append(compass_rose(88, 100, 35, p, dark, spin=True))
    b.append(wax_seal(912, 98, 31, p, dark))
    # motto
    l1, l2 = "EVERY MAP HAS AN EDGE.", "EVERY CLAIM HAS A LIMIT."
    s = 35.5
    b.append(T(l1, "display", s, 500, 96, p["ink"], anchor="middle", track=2.0))
    b.append(T(l2, "display", s, 500, 139, gold_hi, anchor="middle", track=2.0))
    # flanking ornaments for line 2
    w2 = gw(l2, "display", s, 2.0)
    b.append(line(500 - w2 / 2 - 72, 127, 500 - w2 / 2 - 20, 127, gold, 1.0, 0.5))
    b.append(diamond(500 - w2 / 2 - 78, 127, 3.0, gold, 0.8))
    b.append(line(500 + w2 / 2 + 20, 127, 500 + w2 / 2 + 72, 127, gold, 1.0, 0.5))
    b.append(diamond(500 + w2 / 2 + 78, 127, 3.0, gold, 0.8))
    # identity + hand line
    b.append(T("KALAVAKURI ABHINAY  ·  DATA SCIENTIST / ML ENGINEER  ·  HYDERABAD, INDIA", "mono", 10.6, 500, 177, p["muted"], anchor="middle", track=2.2))
    b.append(T("still hunting the signal.", "note", 25, 500, 214, teal if dark else p["ember"], anchor="middle"))
    # tiny route + X on the waterline (sides)
    # bottom frame line
    b.append(line(30, 252, 970, 252, gold, 0.8, 0.25))
    b.append("</g>")
    b.append(f'<rect x="0.75" y="0.75" width="{CW-1.5}" height="{CH-1.5}" rx="19.25" fill="none" stroke="{gold}" stroke-width="1.5" opacity="0.55"/>')
    label = ("Every map has an edge. Every claim has a limit. Kalavakuri Abhinay, Data Scientist / ML Engineer, "
             "IIT Bhilai 2024, Hyderabad, India. Still hunting the signal.")
    return svg(CW, CH, label, "".join(b), defs)


# ---------------------------------------------------------------------------
# Chapter cards
# ---------------------------------------------------------------------------

CHAPTERS = {
    "secom": dict(
        kicker="CHAPTER I  ·  MANUFACTURING",
        title1="SECOM",
        title2="FAILURE CLASSIFICATION",
        deck=["104 failures in 1,567 wafers. Guess “pass” every time",
              "and you score 93% accuracy while catching none of them."],
        metrics=[("0.170", "PR-AUC"), ("0.656", "ROC-AUC"), ("15 / 42", "FAILURES CAUGHT")],
        tags=["PYTHON · CATBOOST · OPTUNA · RFECV · FASTAPI · DOCKER · PYTEST"],
        note="the rare case leaves a mark",
        ring="SECOM · 1,567 WAFERS · 104 FAILURES · 590 SENSORS · 169 FEATURES · 50 OPTUNA TRIALS · ",
        cta="OPEN THE FIELD REPORT  →",
        label=("Chapter I, SECOM failure classification. 104 failures in 1,567 wafers. Test PR-AUC 0.170, "
               "ROC-AUC 0.656, 15 of 42 failures caught. Hand note: the rare case leaves a mark."),
    ),
    "skin": dict(
        kicker="CHAPTER II  ·  MEDICAL IMAGING",
        title1="SKIN CANCER",
        title2="CLASSIFICATION + GRAD-CAM",
        deck=["One lesion, many images. A random split leaks it across",
              "the sets. The test has to measure unseen lesions."],
        metrics=[("0.707", "PR-AUC"), ("0.804", "ROC-AUC"), ("72.8%", "CANCER RECALL")],
        tags=["TENSORFLOW / KERAS · EFFICIENTNETB0 · STRATIFIEDGROUPKFOLD",
              "GRAD-CAM · STREAMLIT · HUGGING FACE SPACES"],
        note="look where it looked",
        ring="SKIN CANCER · 5,340 HISTOLOGY-CONFIRMED IMAGES · LESION-GROUPED SPLIT · 1,068 HELD-OUT IMAGES · ",
        cta="OPEN THE FIELD REPORT  →",
        label=("Chapter II, skin cancer classification with Grad-CAM. 5,340 histology-confirmed images, "
               "lesion-grouped split. Test PR-AUC 0.707, ROC-AUC 0.804, cancer recall 72.8 percent. "
               "Hand note: look where it looked."),
    ),
    "olist": dict(
        kicker="CHAPTER III  ·  COMMERCE",
        title1="OLIST",
        title2="E-COMMERCE ANALYTICS",
        deck=["100K orders across five tables. “Where does the money",
              "come from?” is a joins-and-windows question first."],
        metrics=[("13.59M", "REVENUE"), ("~99K", "ORDERS"), ("136.68", "AVG. ORDER VALUE")],
        tags=["SQL · CTES · WINDOW FUNCTIONS · POWER BI · DAX"],
        note="follow the revenue",
        ring="OLIST COMMERCE · ~100K ORDERS · ~96K CUSTOMERS · 13.59M REVENUE · AOV 136.68 · ",
        cta="OPEN THE FIELD REPORT  →",
        label=("Chapter III, Olist e-commerce analytics with SQL and Power BI. 13.59M revenue, about 99K orders, "
               "about 96K customers, average order value 136.68. Hand note: follow the revenue."),
    ),
}


def blob_path(cx, cy, r, seed=5, n=16, var=0.16):
    rnd = random.Random(seed)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rad = r * (1 + var * math.sin(3 * a + 0.7) + var * 0.6 * math.sin(5 * a + 2.1) + rnd.uniform(-0.045, 0.045))
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a) * 0.94))
    def mid(p, q):
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    m = mid(pts[-1], pts[0])
    d = f"M {m[0]:.2f},{m[1]:.2f} "
    for i in range(n):
        p1 = pts[i]
        m = mid(p1, pts[(i + 1) % n])
        d += f"Q {p1[0]:.2f},{p1[1]:.2f} {m[0]:.2f},{m[1]:.2f} "
    return d + "Z"


def art_secom(p, dark):
    gold, gold_hi, teal = p["gold"], (p["gold_hi"] if dark else p["gold"]), p["teal"]
    ember, ember_hi = p["ember"], p["ember_hi"]
    parts = []
    # sea-chart rhumb lines inside the wafer
    for rr, op in [(112, 0.24), (84, 0.18), (56, 0.15), (28, 0.12)]:
        parts.append(circle(0, 0, rr, "none", teal, 0.8, op))
    for i in range(12):
        a = math.radians(i * 30 + 9)
        parts.append(line(0, 0, 123 * math.cos(a), 123 * math.sin(a), teal, 0.7, 0.12))
    # wafer dies: a low-opacity dot lattice
    target = (34, -30)
    flags = {(63, -60), (-3, 78), (78, 18)}
    for gx in range(-105, 106, 15):
        for gy in range(-105, 106, 15):
            if gx * gx + gy * gy > 110 * 110:
                continue
            if (gx, gy) == target:
                continue
            if (gx, gy) in flags:
                parts.append(f'<circle cx="{gx}" cy="{gy}" r="3.6" fill="{ember}" opacity="0.9"><animate attributeName="opacity" values="0.9;0.35;0.9" dur="3.6s" begin="{0.4*(gx%7)}s" repeatCount="indefinite"/></circle>')
            else:
                col = gold if dark else p["ink"]
                parts.append(circle(gx, gy, 1.9, col, "none", 1, 0.30 if (gx // 15 + gy // 15) % 3 else 0.42))
    # sensor waveform in the lower arc
    wave_pts = [(-74, 0), (-68, 0), (-64, -5), (-60, 7), (-56, -11), (-52, 12), (-48, -7), (-44, 4), (-40, -9),
                (-36, 5), (-32, -13), (-28, 15), (-24, -8), (-20, 9), (-16, -4), (-12, 3), (-8, -8), (-4, 6),
                (0, -2), (4, 4), (8, -6), (12, 5), (16, -2), (20, 3), (24, -5), (28, 4), (32, -1), (36, 2),
                (40, -3), (44, 2), (48, 0), (54, 0), (60, 0), (66, 0), (72, 0)]
    d = "M " + " L ".join(f"{x} {96 + y}" for x, y in wave_pts)
    parts.append(P(d, stroke=teal, sw=1.8, opacity=0.9))
    parts.append(P(d, stroke=teal, sw=5.0, opacity=0.10))
    # dotted route to the failing die
    route = "M -104 80 C -86 96 -44 86 -28 58 C -14 34 -58 22 -64 0 C -70 -24 -40 -46 -14 -38 C 8 -30 4 -10 22 -14 C 34 -18 26 -30 34 -30"
    parts.append(f'<path d="{route}" fill="none" stroke="{gold_hi}" stroke-width="2.2" opacity="0.92" stroke-linecap="round" stroke-dasharray="0.5 9"/>')
    parts.append(f'<path d="{route}" fill="none" stroke="{p["ember_hi"]}" stroke-width="2.6" opacity="0.95" stroke-linecap="round" stroke-dasharray="13 232"><animate attributeName="stroke-dashoffset" values="245;0" dur="6s" repeatCount="indefinite"/></path>')
    for wpx, wpy in [(-104, 80), (-28, 58), (-64, 0), (22, -14)]:
        parts.append(circle(wpx, wpy, 3.2, p["panel"] if dark else "#E7D3AB", gold_hi, 1.2, 1.0))
        parts.append(circle(wpx, wpy, 1.2, gold_hi))
    # the X beacon
    X, Y = target
    parts.append(circle(X, Y, 36, "url(#xglow)"))
    for d0 in ("0s", "1.7s"):
        parts.append(f'<circle cx="{X}" cy="{Y}" r="8" fill="none" stroke="{ember_hi}" stroke-width="1.8" opacity="0.75">'
                     f'<animate attributeName="r" values="8;40" dur="3.4s" begin="{d0}" repeatCount="indefinite"/>'
                     f'<animate attributeName="opacity" values="0.8;0" dur="3.4s" begin="{d0}" repeatCount="indefinite"/></circle>')
    parts.append(f'<g transform="translate({X} {Y})"><path d="M -9.5 -9.5 L 9.5 9.5 M 9.5 -9.5 L -9.5 9.5" stroke="{p["ember_deep"]}" stroke-width="8" stroke-linecap="round" fill="none" opacity="0.6"/><path d="M -8 -8 L 8 8 M 8 -8 L -8 8" stroke="{ember_hi if dark else ember}" stroke-width="4.2" stroke-linecap="round" fill="none"/></g>')
    parts.append(star4(X + 16, Y - 16, 4.6, gold_hi, 0.9))
    return "".join(parts)


def art_skin(p, dark):
    gold, gold_hi, teal = p["gold"], (p["gold_hi"] if dark else p["gold"]), p["teal"]
    ember, ember_hi = p["ember"], p["ember_hi"]
    LX, LY, LR = -2, 2, 86
    lesion = blob_path(LX, LY, 60, seed=9, var=0.13)
    defs = f'''
      <radialGradient id="lesiong" cx="0.38" cy="0.34" r="0.8">
        <stop offset="0" stop-color="{"#7A4C34" if dark else "#A76E48"}"/>
        <stop offset="0.55" stop-color="{"#4A2A1C" if dark else "#7B4E33"}"/>
        <stop offset="1" stop-color="{"#24120D" if dark else "#4E2F1E"}"/>
      </radialGradient>
      <radialGradient id="camg" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{ember_hi}" stop-opacity="0.85"/>
        <stop offset="0.42" stop-color="{p["gold_hi"] if dark else "#D59A2E"}" stop-opacity="0.48"/>
        <stop offset="0.8" stop-color="{p["gold_hi"] if dark else "#D59A2E"}" stop-opacity="0.12"/>
        <stop offset="1" stop-color="{p["gold_hi"] if dark else "#D59A2E"}" stop-opacity="0"/>
      </radialGradient>
      <clipPath id="lesclip"><path d="{lesion}"/></clipPath>
    '''
    parts = [defs]
    # faint chart rings behind the lens
    parts.append(circle(0, 0, 112, "none", teal, 0.8, 0.2))
    parts.append(circle(0, 0, 96, "none", teal, 0.8, 0.14))
    for i in range(24):
        a = math.radians(i * 15)
        parts.append(line(113 * math.cos(a), 113 * math.sin(a), 121 * math.cos(a), 121 * math.sin(a), gold, 0.9, 0.35))
    # magnifier handle (down-right)
    hx0, hy0 = LX + math.cos(math.radians(45)) * (LR + 7), LY + math.sin(math.radians(45)) * (LR + 7)
    hx1, hy1 = LX + math.cos(math.radians(45)) * (LR + 40), LY + math.sin(math.radians(45)) * (LR + 40)
    parts.append(line(round(hx0, 1), round(hy0, 1), round(hx1, 1), round(hy1, 1), p["gold_lo"] if dark else p["ink"], 11.5, 1.0))
    parts.append(line(round(hx0 + 1, 1), round(hy0 - 1, 1), round(hx1 - 1, 1), round(hy1 + 1, 1), gold_hi, 3.2, 0.9))
    parts.append(circle(round(hx1, 1), round(hy1, 1), 7.2, gold, gold_hi, 1.2, 1.0))
    # lens interior
    parts.append(circle(LX, LY, LR, p["mist"] if not dark else "#0A222F", gold, 1.0, 0.95))
    # lesion group
    parts.append(f'<g clip-path="url(#lesclip)">')
    parts.append(P(lesion, fill="url(#lesiong)", stroke=p["gold_lo"] if dark else "#3B2114", sw=1.6))
    # organic pigment network
    rnd = random.Random(17)
    dark_dots = ["#1B0D08", "#2A130C", "#3A1D12"] if dark else ["#3B1F12", "#5A321F", "#7B4E33"]
    light_dots = ["#D89A55", "#E8B975", "#B9783E"] if dark else ["#E3B77E", "#D9A05F", "#F0CD9B"]
    for i in range(34):
        ang = rnd.uniform(0, 2 * math.pi)
        rr = 50 * math.sqrt(rnd.random()) * 0.9
        dx, dy = LX + rr * math.cos(ang), LY + rr * math.sin(ang) * 0.92
        r = rnd.choice([1.3, 1.8, 2.2, 2.8, 3.4, 4.2])
        col = rnd.choice(dark_dots if rnd.random() < 0.58 else light_dots)
        parts.append(circle(round(dx, 1), round(dy, 1), r, col, "none", 1, rnd.uniform(0.55, 0.9)))
    # a few network lines
    for i in range(10):
        ang = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(10, 46)
        x0, y0 = LX + rr * math.cos(ang), LY + rr * math.sin(ang)
        x1, y1 = x0 + rnd.uniform(-18, 18), y0 + rnd.uniform(-14, 14)
        parts.append(line(round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1), "#1B0D08" if dark else "#3B1F12", 1.0, 0.42))
    # Grad-CAM heat + contours clipped to the lesion
    HX, HY = LX + 22, LY - 18
    parts.append(circle(HX, HY, 66, "url(#camg)"))
    for i, (rr, op) in enumerate([(14, 0.8), (27, 0.58), (41, 0.36)]):
        parts.append(f'<circle cx="{HX}" cy="{HY}" r="{rr}" fill="none" stroke="{ember_hi}" stroke-width="1.25" stroke-dasharray="4 3" opacity="{op}">'
                     f'<animate attributeName="opacity" values="{op};{op*0.45:.2f};{op}" dur="{4.2 + i*0.8:.1f}s" begin="{i*0.5}s" repeatCount="indefinite"/></circle>')
    parts.append(star4(HX, HY, 5, "#FFF1D6" if dark else "#FFF8E8", 0.95))
    parts.append("</g>")
    # lens rings
    parts.append(circle(LX, LY, LR, "none", p["gold_lo"] if dark else p["ink"], 9.5, 0.95))
    parts.append(circle(LX, LY, LR, "none", gold_hi, 5.4, 1.0))
    parts.append(circle(LX, LY, LR + 5.5, "none", gold, 1.2, 0.85))
    parts.append(circle(LX, LY, LR - 5.5, "none", gold_hi, 0.9, 0.5))
    # lens ticks + glints
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        parts.append(line(LX + (LR - 4) * math.cos(a), LY + (LR - 4) * math.sin(a),
                          LX + (LR + 5) * math.cos(a), LY + (LR + 5) * math.sin(a), gold_hi, 1.4, 0.85))
    parts.append(star4(LX - 52, LY - 58, 9, "#FFF4DA" if dark else "#FFFFFF", 0.9))
    parts.append(star4(LX + 56, LY + 48, 5, gold_hi, 0.8))
    return "".join(parts)


def art_olist(p, dark):
    gold, gold_hi, teal = p["gold"], (p["gold_hi"] if dark else p["gold"]), p["teal"]
    ember, ember_hi = p["ember"], p["ember_hi"]
    parts = []
    # map rings
    for rr, op in [(114, 0.2), (88, 0.16), (62, 0.12)]:
        parts.append(circle(0, 0, rr, "none", teal, 0.8, op))
    for i in range(12):
        a = math.radians(i * 30 + 6)
        parts.append(line(0, 0, 123 * math.cos(a), 123 * math.sin(a), teal, 0.7, 0.10))
    # coin-sun behind the pediment
    SX, SY = 68, -70
    parts.append(f'<circle cx="{SX}" cy="{SY}" r="34" fill="url(#xglow)" opacity="0.55"><animate attributeName="opacity" values="0.4;0.7;0.4" dur="5s" repeatCount="indefinite"/></circle>')
    for i in range(12):
        a = math.radians(i * 30)
        r1, r2 = 20, (27 if i % 2 == 0 else 24)
        parts.append(line(round(SX + r1 * math.cos(a), 1), round(SY + r1 * math.sin(a), 1),
                          round(SX + r2 * math.cos(a), 1), round(SY + r2 * math.sin(a), 1), gold_hi, 1.4, 0.8))
    parts.append(circle(SX, SY, 16, gold, gold_hi, 1.6, 1.0))
    parts.append(circle(SX, SY, 11.5, "none", p["panel"] if dark else "#B27A24", 0.9, 0.55))
    parts.append(star4(SX, SY, 8.5, p["panel"] if dark else "#F5E1B9", 0.95))
    # temple steps
    base = 58
    for i, (half, yy) in enumerate([(90, 50), (98, 58), (106, 66)]):
        parts.append(f'<rect x="{-half}" y="{yy}" width="{2*half}" height="8" fill="{gold}" fill-opacity="0.16" stroke="{gold}" stroke-width="1.3"/>')
    # columns (five bays)
    centers = [-68, -34, 0, 34, 68]
    top, bottom = -38, 50
    for cx in centers:
        parts.append(f'<rect x="{cx-11}" y="{top}" width="22" height="{bottom-top}" fill="{gold}" fill-opacity="0.13" stroke="{gold}" stroke-width="1.5"/>')
        parts.append(line(cx - 3.5, top + 8, cx - 3.5, bottom - 8, gold, 0.9, 0.45))
        parts.append(line(cx + 3.5, top + 8, cx + 3.5, bottom - 8, gold, 0.9, 0.45))
        parts.append(f'<rect x="{cx-14}" y="{top-5}" width="28" height="6" fill="{gold_hi}" fill-opacity="0.65" stroke="{gold}" stroke-width="1.0"/>')
        parts.append(f'<rect x="{cx-14}" y="{bottom-2}" width="28" height="6" fill="{gold_hi}" fill-opacity="0.65" stroke="{gold}" stroke-width="1.0"/>')
    # entablature + pediment
    parts.append(f'<rect x="-92" y="-49" width="184" height="11" fill="{gold}" fill-opacity="0.28" stroke="{gold}" stroke-width="1.4"/>')
    parts.append(P("M -92 -49 L 0 -96 L 92 -49 Z", fill=gold, stroke=gold_hi, sw=1.9, opacity=0.30))
    parts.append(P("M -92 -49 L 0 -96 L 92 -49", stroke=gold_hi, sw=1.9))
    parts.append(P("M -72 -50 L 0 -86 L 72 -50", stroke=gold, sw=1.0, opacity=0.65))
    parts.append(circle(0, -67, 9.5, "none", gold_hi, 1.2, 0.9))
    parts.append(star4(0, -67, 6, gold_hi, 0.95))
    # rising growth line over the temple
    gp = [(-86, 36), (-54, 22), (-22, 14), (8, 0), (36, -14), (62, -34), (82, -54)]
    gd = "M " + " L ".join(f"{x} {y}" for x, y in gp)
    parts.append(P(gd, stroke=ember_hi if dark else ember, sw=10, opacity=0.12))
    parts.append(P(gd, stroke=ember_hi if dark else ember, sw=2.8, opacity=0.98))
    for i, (gx, gy) in enumerate(gp):
        parts.append(circle(gx, gy, 4.2, p["panel"] if dark else "#F1E3C7", ember_hi if dark else ember, 1.7, 1.0))
    # arrow head at the end
    ax, ay = gp[-1]
    parts.append(P(f"M {ax-11} {ay-2} L {ax} {ay} L {ax-4} {ay+11}", stroke=ember_hi if dark else ember, sw=2.8))
    # sea waves at the foot of the steps
    parts.append(P("M -104 86 q 8 -5 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0", stroke=teal, sw=1.4, opacity=0.55))
    parts.append(P("M -96 96 q 8 -5 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0 t 16 0", stroke=gold, sw=1.1, opacity=0.4))
    return "".join(parts)


ART = {"secom": art_secom, "skin": art_skin, "olist": art_olist}


def chapter(kind, p, dark):
    d = CHAPTERS[kind]
    CW, CH = 1000, 474
    gold, gold_hi = p["gold"], (p["gold_hi"] if dark else p["gold"])
    ink, teal = p["ink"], p["teal"]
    cx, cy, R = 796, 204, 150
    defs = f'''
      <linearGradient id="cbg" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="{p['bg1'] if dark else p['panel']}"/>
        <stop offset="0.58" stop-color="{p['panel'] if dark else p['panel2']}"/>
        <stop offset="1" stop-color="{p['bg2'] if dark else p['panel3']}"/>
      </linearGradient>
      <radialGradient id="seacard" cx="0.4" cy="0.34" r="0.8">
        <stop offset="0" stop-color="{p['sea1']}"/><stop offset="1" stop-color="{p['sea2']}"/>
      </radialGradient>
      <radialGradient id="halo2" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{p['teal']}" stop-opacity="{0.24 if dark else 0.16}"/>
        <stop offset="1" stop-color="{p['teal']}" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="xglow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stop-color="{p['ember_hi']}" stop-opacity="0.9"/>
        <stop offset="0.45" stop-color="{p['ember']}" stop-opacity="0.35"/>
        <stop offset="1" stop-color="{p['ember']}" stop-opacity="0"/>
      </radialGradient>
      <clipPath id="chartclip"><circle cx="0" cy="0" r="123"/></clipPath>
      <clipPath id="cardclip"><rect x="0" y="0" width="{CW}" height="{CH}" rx="20"/></clipPath>
    '''
    b = ['<g clip-path="url(#cardclip)">']
    b.append(f'<rect width="{CW}" height="{CH}" fill="url(#cbg)"/>')
    # texture
    if dark:
        rnd = random.Random(sum(ord(ch) for ch in kind) + 7)
        for i in range(30):
            sx, sy = rnd.uniform(20, 980), rnd.uniform(20, 450)
            if sx < 600 and 40 < sy < 440 and rnd.random() < 0.85:
                continue
            b.append(f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="{rnd.choice([0.7, 0.9, 1.1, 1.4])}" fill="{p["ink"]}" opacity="{rnd.uniform(0.14, 0.45):.2f}"/>')
    else:
        rnd = random.Random(31)
        b.append(f'<ellipse cx="200" cy="120" rx="320" ry="200" fill="#FFF6DF" opacity="0.32"/>')
        b.append(f'<ellipse cx="900" cy="430" rx="260" ry="150" fill="#C9A972" opacity="0.2"/>')
        for i in range(120):
            fx, fy = rnd.uniform(8, 992), rnd.uniform(8, 466)
            b.append(line(round(fx, 1), round(fy, 1), round(fx + rnd.uniform(4, 20), 1), round(fy + rnd.uniform(-4, 4), 1), "#8A6B3D", 0.65, rnd.uniform(0.04, 0.11)))
    # faint watermark compass bottom-left
    b.append(f'<g opacity="{0.08 if dark else 0.10}">{compass_rose(84, 402, 74, p, dark, spin=False)}</g>')
    # top frieze
    b.append(meander(32, 968, 30, gold, 0.32 if dark else 0.42, unit=22, h=8, sw=1.15))
    b.append(line(32, 35.5, 968, 35.5, gold, 0.7, 0.25))
    # divider
    b.append(line(592, 54, 592, 426, gold, 0.9, 0.25))
    b.append(diamond(592, 62, 3.2, gold, 0.8))
    b.append(diamond(592, 418, 3.2, gold, 0.8))
    b.append(diamond(592, 240, 2.4, gold, 0.55))

    # ---------------- left column: editorial copy ----------------
    b.append(diamond(48, 58, 3.6, p["teal"] if dark else p["teal"]))
    b.append(T(d["kicker"], "monob", 11.2, 60, 62, p["teal"] if dark else p["teal"], track=2.5))
    t1 = d["title1"]
    s1 = fit(t1, "display", 496, 64, track=1.4)
    b.append(T(t1, "display", s1, 52, 132, ink, track=1.4))
    t2 = d["title2"]
    s2 = fit(t2, "display", 492, 25, track=2.6)
    b.append(T(t2, "display", s2, 55, 168, gold_hi, track=2.6))
    # hand underline flourish
    b.append(P(f"M 55 180 q {gw(t2,'display',s2,2.6)*0.28:.0f} -5 {gw(t2,'display',s2,2.6)*0.56:.0f} 0", stroke=gold, sw=1.2, opacity=0.5))
    # deck
    deck = d["deck"]
    ds = 20.5
    for ln in deck:
        ds = min(ds, fit(ln, "felli", 514, ds, track=0.1))
    for i, ln in enumerate(deck):
        b.append(T(ln, "felli", ds, 54, 216 + i * 28.5, p["ink"], opacity=0.9, track=0.1))
    # metrics
    b.append(line(54, 272, 568, 272, gold, 0.8, 0.28))
    b.append(diamond(562, 272, 2.6, gold, 0.65))
    xs = [54, 224, 394]
    colw = [152, 152, 168]
    for i, (val, lab) in enumerate(d["metrics"]):
        vs = fit(val, "display", colw[i], 40, track=0.6)
        b.append(T(val, "display", vs, xs[i], 314, gold_hi, track=0.6))
        b.append(T(lab, "monob", 9.6, xs[i] + 1, 336, p["muted"], track=1.55))
        if i < 2:
            b.append(line(xs[i] + 158, 286, xs[i] + 158, 340, gold, 0.8, 0.22))
    # tags
    ty = 370
    for tl in d["tags"]:
        ts = fit(tl, "mono", 520, 9.8, track=1.65, min_size=8.2)
        b.append(T(tl, "mono", ts, 54, ty, p["muted"], track=1.65))
        ty += 18
    # CTA
    cw = gw(d["cta"], "monob", 10.4, 2.2)
    cta_col = gold_hi if dark else p["ember"]
    b.append(T(d["cta"], "monob", 10.4, 54, 434, cta_col, track=2.2))
    b.append(line(54, 439.5, 54 + cw, 439.5, cta_col, 1.0, 0.5))

    # ---------------- right column: medallion ----------------
    b.append(circle(cx, cy, 232, "url(#halo2)"))
    b.append(circle(cx, cy, R, p["panel"] if dark else "#EAD9B6", gold, 1.8, 1.0))
    b.append(circle(cx, cy, R - 4.5, "none", gold, 0.8, 0.45))
    b.append(circle(cx, cy, 124, "url(#seacard)", gold, 1.4, 1.0))
    b.append(f'<g transform="translate({cx} {cy})"><g clip-path="url(#chartclip)">{ART[kind](p, dark)}</g></g>')
    b.append(circle(cx, cy, 126.5, "none", gold, 1.3, 0.95))
    # bead ring
    for i in range(60):
        a = math.radians(i * 6)
        b.append(circle(round(cx + 129.5 * math.cos(a), 2), round(cy + 129.5 * math.sin(a), 2), 0.95, gold, "none", 1, 0.55 if dark else 0.5))
    b.append(ring_text(d["ring"], "mono", 9.2, cx, cy, 139.5, gold_hi if dark else p["ink"], start=-90, justify=True, track=0.15))
    # cardinal studs
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        b.append(circle(round(cx + R * math.cos(a), 2), round(cy + R * math.sin(a), 2), 3.2, p["panel"] if dark else "#EAD9B6", gold, 1.2, 1.0))
    # hand note
    note = d["note"]
    ncol = p["teal"] if dark else p["ember"]
    b.append(f'<g transform="rotate(-2.2 {cx} 410)">{T(note, "note", 25.5, cx, 413, ncol, anchor="middle")}</g>')
    nw = gw(note, "note", 25.5, 0)
    b.append(P(f"M {cx - nw/2 + 6:.1f} 420 q {nw*0.25:.1f} 5 {nw*0.5:.1f} 1 t {nw*0.38:.1f} -1", stroke=gold, sw=1.1, opacity=0.55))
    b.append("</g>")
    # frame
    b.append(f'<rect x="0.75" y="0.75" width="{CW-1.5}" height="{CH-1.5}" rx="19.25" fill="none" stroke="{gold}" stroke-width="1.5" opacity="0.58"/>')
    b.append(f'<rect x="9" y="9" width="{CW-18}" height="{CH-18}" rx="13" fill="none" stroke="{gold}" stroke-width="0.8" opacity="0.22"/>')
    for ox, oy in [(26, 44), (974, 44), (26, 430), (974, 430)]:
        b.append(diamond(ox, oy, 3.0, gold, 0.75))
    return svg(CW, CH, d["label"], "".join(b), defs)


# ---------------------------------------------------------------------------
# Build assets and fill README markers
# ---------------------------------------------------------------------------

CHAPTER_LINKS = {
    "secom": "https://github.com/abhinay12890/Secom_Failure_Classification",
    "skin": "https://github.com/abhinay12890/Skin_Cancer_Detection_using_EfficientNetB0",
    "olist": "https://github.com/abhinay12890/ecommerce-analytics-sql-powerbi",
}
SECTION_ALTS = [
    "01 · The Premise: why rare signals are worth hunting",
    "02 · The Field Kit: instruments I actually use",
    "03 · The Expeditions: three chapters, evidence and limits",
    "04 · The Road Ahead: what I am sharpening next",
]


def alt_text(svg_text):
    m = re.search(r'aria-label="([^"]*)"', svg_text)
    return html.unescape(m.group(1)) if m else ""


def build():
    ASSETS.mkdir(exist_ok=True)
    tags, alts, widths = {}, {}, {}
    for mode, p in (("dark", DARK), ("light", LIGHT)):
        dark = mode == "dark"
        for name, fn in (("hero", hero), ("ticker", ticker), ("kit", kit), ("footer", footer)):
            txt = fn(p, dark)
            (ASSETS / f"{name}-{mode}.svg").write_text(txt, encoding="utf-8")
            tags[f"{name}-{mode}"] = hashlib.sha1(txt.encode("utf-8")).hexdigest()[:8]
            alts[f"{name}-{mode}"] = alt_text(txt)
        for i, (num, title, tag) in enumerate([
            ("01", "THE PREMISE", "WHY RARE SIGNALS ARE WORTH HUNTING"),
            ("02", "THE FIELD KIT", "INSTRUMENTS I ACTUALLY USE"),
            ("03", "THE EXPEDITIONS", "THREE CHAPTERS · EVIDENCE AND LIMITS"),
            ("04", "THE ROAD AHEAD", "WHAT I AM SHARPENING NEXT"),
        ]):
            txt = section(num, title, tag, p, dark)
            (ASSETS / f"section-{i+1}-{mode}.svg").write_text(txt, encoding="utf-8")
            tags[f"section-{i+1}-{mode}"] = hashlib.sha1(txt.encode("utf-8")).hexdigest()[:8]
        for name, label, href, solid in CHIPS:
            txt, w = chip(label, name, p, dark, solid)
            (ASSETS / f"chip-{name}-{mode}.svg").write_text(txt, encoding="utf-8")
            tags[f"chip-{name}-{mode}"] = hashlib.sha1(txt.encode("utf-8")).hexdigest()[:8]
            widths[name] = w
        for kind in CHAPTERS:
            txt = chapter(kind, p, dark)
            (ASSETS / f"chapter-{kind}-{mode}.svg").write_text(txt, encoding="utf-8")
            tags[f"chapter-{kind}-{mode}"] = hashlib.sha1(txt.encode("utf-8")).hexdigest()[:8]
            alts[f"chapter-{kind}-{mode}"] = alt_text(txt)

    def pic(base, alt, extra=""):
        d, l = tags[f"{base}-dark"], tags[f"{base}-light"]
        return (f'<picture><source media="(prefers-color-scheme: dark)" '
                f'srcset="{RAW}/{base}-dark.svg?v={d}">'
                f'<img src="{RAW}/{base}-light.svg?v={l}" alt="{html.escape(alt, quote=True)}"{extra}></picture>')

    blocks = {}
    blocks["HERO"] = pic("hero", alts["hero-dark"], ' width="100%"')
    blocks["TICKER"] = pic("ticker", alts["ticker-dark"], ' width="100%"')

    chip_lines = []
    for name, label, href, solid in CHIPS:
        img = pic(f"chip-{name}", label, f' width="{widths[name]}" height="40"')
        chip_lines.append(f'<a href="{href}">{img}</a>')
    blocks["CHIPS"] = "\n".join(chip_lines)

    for i, alt in enumerate(SECTION_ALTS, 1):
        blocks[f"SEC{i}"] = pic(f"section-{i}", alt, ' width="100%"')
    blocks["KIT"] = pic("kit", alts["kit-dark"], ' width="100%"')
    for kind in CHAPTERS:
        inner = pic(f"chapter-{kind}", alts[f"chapter-{kind}-dark"], ' width="100%"')
        blocks[f"CHAPTER-{kind.upper()}"] = f'<a href="{CHAPTER_LINKS[kind]}">{inner}</a>'
    blocks["FOOTER"] = pic("footer", alts["footer-dark"], ' width="100%"')

    text = README.read_text(encoding="utf-8")
    for name, content in blocks.items():
        pat = re.compile(rf'(<!-- {re.escape(name)}:START -->).*?(<!-- {re.escape(name)}:END -->)', re.S)
        if not pat.search(text):
            raise SystemExit(f"README marker not found: {name}")
        text = pat.sub(lambda m: f"{m.group(1)}\n\n{content}\n\n{m.group(2)}", text, count=1)
    README.write_text(text, encoding="utf-8")
    print(f"wrote {len(tags)} assets and filled {len(blocks)} README blocks")


if __name__ == "__main__":
    build()
