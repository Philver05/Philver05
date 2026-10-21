"""Génère generique.svg, l'ouverture animée du profil GitHub.

GitHub retire le JavaScript des README, mais il joue les animations CSS
d'un SVG affiché avec <img>. Le texte est converti en tracés à partir de
Funnel Display (police du portfolio, licence OFL) : le SVG s'affiche
pareil chez tout le monde, sans charger de police.

Usage : python scripts/make_generique.py <FunnelDisplay-VariableFont_wght.ttf> [generique.svg]
"""
import math
import sys

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

W, H = 860, 360
CX, CY = W / 2, H / 2

# Palette du portfolio
BLACK = "#0d0d0d"
IVORY = "#f4f3f0"
GREY = "#8c8c8c"
ANTHRACITE = "#404040"
CARBON = "#262626"

# Calendrier de l'ouverture, en secondes
COUNT_START = 0.35
COUNT_STEP = 0.8
CUT = COUNT_START + 3 * COUNT_STEP


class Face:
    def __init__(self, path, weight):
        self.font = instancer.instantiateVariableFont(TTFont(path), {"wght": weight})
        self.glyphs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        self.hmtx = self.font["hmtx"]

    def path(self, ch):
        name = self.cmap[ord(ch)]
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.0f}")
        self.glyphs[name].draw(pen)
        return pen.getCommands(), self.hmtx[name][0]

    def bounds(self, ch):
        pen = BoundsPen(self.glyphs)
        self.glyphs[self.cmap[ord(ch)]].draw(pen)
        return pen.bounds


def text_line(face, text, size, tracking, baseline, fill, delay, stagger=None):
    """Centre une ligne de texte. Avec stagger, chaque lettre entre à son tour."""
    scale = size / face.upm
    placed, x = [], 0.0
    for ch in text:
        d, advance = face.path(ch)
        if d:
            placed.append((x, d))
        x += advance * scale + tracking * size
    left = CX - (x - tracking * size) / 2

    paths = []
    for i, (gx, d) in enumerate(placed):
        p = f'<path transform="translate({left + gx:.1f} {baseline}) scale({scale:.5f} {-scale:.5f})" d="{d}"/>'
        if stagger is not None:
            p = f'<g class="rise" style="animation-delay:{delay + i * stagger:.2f}s">{p}</g>'
        paths.append(p)
    body = "".join(paths)
    if stagger is None:
        return f'<g class="rise" style="animation-delay:{delay:.2f}s" fill="{fill}">{body}</g>'
    return f'<g fill="{fill}">{body}</g>'


def countdown_digit(face, ch, index):
    size = 150
    scale = size / face.upm
    d, _ = face.path(ch)
    x_min, y_min, x_max, y_max = face.bounds(ch)
    x = CX - (x_min + x_max) / 2 * scale
    y = CY + (y_min + y_max) / 2 * scale
    delay = COUNT_START + index * COUNT_STEP
    return (
        f'<path class="digit" style="animation-delay:{delay:.2f}s" fill="{IVORY}" '
        f'transform="translate({x:.1f} {y:.1f}) scale({scale:.5f} {-scale:.5f})" d="{d}"/>'
    )


def corner_marks(inset=22, arm=18):
    marks = []
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        x = inset if sx > 0 else W - inset
        y = inset if sy > 0 else H - inset
        marks.append(f"M{x} {y + sy * arm}V{y}H{x + sx * arm}")
    return f'<path d="{"".join(marks)}" fill="none" stroke="{ANTHRACITE}" stroke-width="1.5"/>'


def build(font_path):
    light = Face(font_path, 300)
    regular = Face(font_path, 400)
    semibold = Face(font_path, 600)

    sweep_r = 50
    sweep_len = 2 * math.pi * sweep_r

    style = f"""
  .rise {{ animation: rise .7s cubic-bezier(.2,.7,.2,1) both; }}
  .draw {{ transform-box: fill-box; transform-origin: center; animation: draw .6s cubic-bezier(.6,0,.2,1) both; }}
  .digit {{ opacity: 0; animation: show {COUNT_STEP}s step-end; }}
  .sweep {{ animation: sweep {COUNT_STEP}s linear {COUNT_START}s 3 both; }}
  .leader {{ animation: out .25s ease {CUT:.2f}s forwards; }}
  .flash {{ opacity: 0; animation: flash .35s ease-out {CUT:.2f}s; }}
  @keyframes rise {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes draw {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
  @keyframes show {{ from, to {{ opacity: 1; }} }}
  @keyframes sweep {{ from {{ stroke-dashoffset: {sweep_len:.2f}; }} to {{ stroke-dashoffset: 0; }} }}
  @keyframes out {{ to {{ opacity: 0; visibility: hidden; }} }}
  @keyframes flash {{ 0% {{ opacity: 0; }} 20% {{ opacity: .22; }} 100% {{ opacity: 0; }} }}
  @media (prefers-reduced-motion: reduce) {{
    .leader, .flash {{ display: none; }}
    .rise, .draw {{ animation: none; }}
  }}"""

    leader = (
        f'<g class="leader">'
        f'<path d="M0 {CY}H{W}M{CX} 0V{H}" stroke="{CARBON}" stroke-width="1.5"/>'
        f'<g transform="rotate(-90 {CX} {CY})"><circle class="sweep" cx="{CX}" cy="{CY}" r="{sweep_r}" '
        f'fill="none" stroke="{CARBON}" stroke-width="{2 * sweep_r}" '
        f'stroke-dasharray="{sweep_len:.2f}" stroke-dashoffset="{sweep_len:.2f}"/></g>'
        f'<circle cx="{CX}" cy="{CY}" r="100" fill="none" stroke="{ANTHRACITE}" stroke-width="1.5"/>'
        f'<circle cx="{CX}" cy="{CY}" r="118" fill="none" stroke="{ANTHRACITE}" stroke-width="2"/>'
        + "".join(countdown_digit(semibold, ch, i) for i, ch in enumerate("321"))
        + "</g>"
    )

    title = (
        text_line(regular, "RÉALISÉ PAR  ·  DIRECTED BY", 12, 0.28, 118, GREY, CUT + 0.25)
        + text_line(semibold, "PHILIPPE VERLAIN", 52, 0.14, 182, IVORY, CUT + 0.55, stagger=0.045)
        + f'<g class="draw" style="animation-delay:{CUT + 1.35:.2f}s">'
        f'<rect x="{CX - 28}" y="204" width="56" height="1.5" fill="{GREY}"/></g>'
        + text_line(regular, "Intégrateur web  ·  Monteur vidéo", 18, 0.02, 240, IVORY, CUT + 1.6)
        + text_line(light, "Web developer  ·  Video editor", 13, 0.06, 266, GREY, CUT + 1.8)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t">
<title id="t">Réalisé par Philippe Verlain, intégrateur web et monteur vidéo</title>
<style>{style}
</style>
<defs>
  <clipPath id="frame"><rect width="{W}" height="{H}" rx="12"/></clipPath>
  <radialGradient id="vignette" r="75%">
    <stop offset="55%" stop-color="#000" stop-opacity="0"/>
    <stop offset="100%" stop-color="#000" stop-opacity=".6"/>
  </radialGradient>
  <filter id="grain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch"/>
    <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  .06 0 0 0 0"/>
  </filter>
</defs>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{H}" fill="{BLACK}"/>
  {leader}
  {title}
  {corner_marks()}
  <rect class="flash" width="{W}" height="{H}" fill="{IVORY}"/>
  <rect width="{W}" height="{H}" fill="url(#vignette)"/>
  <rect width="{W}" height="{H}" filter="url(#grain)"/>
</g>
</svg>
"""


if __name__ == "__main__":
    out = sys.argv[2] if len(sys.argv) > 2 else "generique.svg"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(build(sys.argv[1]))
    print(out)
