"""Génère le générique animé du profil GitHub, une carte SVG par section.

GitHub retire le JavaScript et le CSS des README, mais il joue les
animations CSS contenues dans un SVG affiché avec <img>. Chaque carte
est donc un SVG autonome, en pleine largeur : les tableaux de GitHub,
eux, se limitent à la largeur de leur contenu.

Le texte est converti en tracés à partir de Funnel Display (police du
portfolio, licence OFL), parce que GitHub sert ces fichiers avec une
politique de sécurité qui bloque le chargement des polices.

Usage : python scripts/make_generique.py <FunnelDisplay-VariableFont_wght.ttf> [dossier]
"""
import math
import os
import sys
from xml.sax.saxutils import escape

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

W = 860
LEFT, RIGHT = 56, 804

# Palette du portfolio
BLACK = "#0d0d0d"
IVORY = "#f4f3f0"
GREY = "#8c8c8c"
ANTHRACITE = "#404040"
CARBON = "#262626"

# Couleur propre à chaque projet
ROUGE_BUNKER = "#c8102e"
ORANGE_TRAJET = "#ff7a3d"

BASE_CSS = """
  .rise { animation: rise .7s cubic-bezier(.2,.7,.2,1) both; }
  .draw-x { transform-box: fill-box; transform-origin: left center; animation: draw-x .8s cubic-bezier(.6,0,.2,1) both; }
  .draw-c { transform-box: fill-box; transform-origin: center; animation: draw-x .6s cubic-bezier(.6,0,.2,1) both; }
  .draw-y { transform-box: fill-box; transform-origin: center top; animation: draw-y .9s cubic-bezier(.6,0,.2,1) both; }
  @keyframes rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
  @keyframes draw-x { from { transform: scaleX(0); } to { transform: none; } }
  @keyframes draw-y { from { transform: scaleY(0); } to { transform: none; } }
  @media (prefers-reduced-motion: reduce) {
    .rise, .draw-x, .draw-c, .draw-y, .loop { animation: none !important; }
    .leader, .flash { display: none; }
    .iris { r: 600px !important; }
  }"""


class Face:
    """Une graisse de la police. Chaque glyphe utilisé est défini une seule fois par carte."""

    def __init__(self, path, weight, prefix):
        font = instancer.instantiateVariableFont(TTFont(path), {"wght": weight})
        self.glyphs = font.getGlyphSet()
        self.cmap = font.getBestCmap()
        self.hmtx = font["hmtx"]
        self.upm = font["head"].unitsPerEm
        self.prefix = prefix
        self.paths = {}
        self.used = set()

    def advance(self, ch):
        return self.hmtx[self.cmap[ord(ch)]][0]

    def path(self, ch):
        if ch not in self.paths:
            pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.0f}")
            self.glyphs[self.cmap[ord(ch)]].draw(pen)
            self.paths[ch] = pen.getCommands()
        return self.paths[ch]

    def bounds(self, ch):
        pen = BoundsPen(self.glyphs)
        self.glyphs[self.cmap[ord(ch)]].draw(pen)
        return pen.bounds

    def use(self, ch, x, y, size):
        if not self.path(ch):
            return ""
        self.used.add(ch)
        s = size / self.upm
        return f'<use href="#{self.prefix}{ord(ch):x}" transform="translate({x:.1f} {y:.1f}) scale({s:.4f} {-s:.4f})"/>'

    def measure(self, text, size, tracking=0.0):
        s = size / self.upm
        return sum(self.advance(ch) for ch in text) * s + tracking * size * (len(text) - 1)

    def flush_defs(self):
        defs = "".join(f'<path id="{self.prefix}{ord(ch):x}" d="{self.path(ch)}"/>' for ch in sorted(self.used))
        self.used = set()
        return defs


class Fonts:
    def __init__(self, path):
        self.light = Face(path, 300, "l")
        self.regular = Face(path, 400, "r")
        self.semibold = Face(path, 600, "s")

    def all(self):
        return (self.light, self.regular, self.semibold)


class Scene:
    """Accumule le contenu, le CSS et les définitions propres à une carte."""

    def __init__(self):
        self.body, self.css, self.defs = [], [], []

    def add(self, *parts):
        self.body.extend(parts)


def run(face, text, size, x, y, *, tracking=0.0, anchor="start", fill=IVORY, delay=None, stagger=None):
    """Place une ligne de texte en tracés. Avec stagger, chaque lettre entre à son tour."""
    s = size / face.upm
    width = face.measure(text, size, tracking)
    left = {"start": x, "middle": x - width / 2, "end": x - width}[anchor]
    glyphs, pen_x = [], 0.0
    for ch in text:
        glyph = face.use(ch, left + pen_x, y, size)
        if glyph:
            glyphs.append(glyph)
        pen_x += face.advance(ch) * s + tracking * size
    if stagger is not None:
        letters = "".join(
            f'<g class="rise" style="animation-delay:{delay + i * stagger:.2f}s">{g}</g>' for i, g in enumerate(glyphs)
        )
        return f'<g fill="{fill}">{letters}</g>'
    timing = f' class="rise" style="animation-delay:{delay:.2f}s"' if delay is not None else ""
    return f'<g fill="{fill}"{timing}>{"".join(glyphs)}</g>'


def fit(face, text, size, max_width, tracking=0.0):
    while face.measure(text, size, tracking) > max_width:
        size -= 0.5
    return size


def wrap(face, text, size, max_width):
    lines, current = [], ""
    for word in text.split(" "):
        trial = f"{current} {word}".strip()
        if current and face.measure(trial, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    lines.append(current)
    return lines


def corner_marks(h, inset=22, arm=18):
    marks = []
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        x = inset if sx > 0 else W - inset
        y = inset if sy > 0 else h - inset
        marks.append(f"M{x} {y + sy * arm}V{y}H{x + sx * arm}")
    return f'<path d="{"".join(marks)}" fill="none" stroke="{ANTHRACITE}" stroke-width="1.5"/>'


def card(fonts, title, h, scene):
    glyph_defs = "".join(face.flush_defs() for face in fonts.all())
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" aria-labelledby="t">
<title id="t">{escape(title)}</title>
<style>{BASE_CSS}
  {chr(10).join("  " + rule for rule in scene.css)}
</style>
<defs>
  {glyph_defs}
  <clipPath id="frame"><rect width="{W}" height="{h}" rx="12"/></clipPath>
  <radialGradient id="vignette" r="75%">
    <stop offset="55%" stop-color="#000" stop-opacity="0"/>
    <stop offset="100%" stop-color="#000" stop-opacity=".6"/>
  </radialGradient>
  <filter id="grain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch"/>
    <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  .06 0 0 0 0"/>
  </filter>
  {"".join(scene.defs)}
</defs>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{h}" fill="{BLACK}"/>
  {"".join(scene.body)}
  {corner_marks(h)}
  <rect width="{W}" height="{h}" fill="url(#vignette)"/>
  <rect width="{W}" height="{h}" filter="url(#grain)"/>
</g>
</svg>
"""


TC_STEP = 18


def timecode(scene, fonts, x_right, y, hour, running=True):
    """Timecode HH:MM:SS:FF à 24 images par seconde, qui défile comme dans un logiciel de montage.

    Chaque chiffre mobile est une bande verticale masquée qui avance par sauts (steps),
    à la période de sa position : images 1 s, secondes 10 s et 60 s, minutes 600 s.
    """
    face, size = fonts.regular, 12
    s = size / face.upm
    cell = max(face.advance(d) for d in "0123456789") * s + 0.5
    sep = face.advance(":") * s + 3
    x = x_right - (8 * cell + 3 * sep)
    scene.add(run(face, "TC", 10.5, x - 10, y, tracking=0.2, anchor="end", fill=GREY, delay=0.1))

    def digits(text, left, base):
        return "".join(
            face.use(ch, left + i * cell + (cell - face.advance(ch) * s) / 2, base, size) for i, ch in enumerate(text)
        )

    hh = f"{hour:02d}"
    slots = [
        hh[0], hh[1], ":", "0", ("0123456789", 600), ":",
        ("012345", 60), ("0123456789", 10), ":", ([f"{i:02d}" for i in range(24)], 1),
    ]
    pieces, cx = [], x
    for slot in slots:
        if slot == ":":
            pieces.append(face.use(":", cx + 1.5, y, size))
            cx += sep
        elif isinstance(slot, str):
            pieces.append(digits(slot, cx, y))
            cx += cell
        else:
            entries, period = list(slot[0]), slot[1]
            span = len(entries[0]) * cell
            if not running:
                pieces.append(digits(entries[0], cx, y))
            else:
                cid = f"tc{len(scene.defs)}"
                n = len(entries)
                scene.defs.append(
                    f'<clipPath id="{cid}"><rect x="{cx:.1f}" y="{y - size:.1f}" width="{span:.1f}" height="{size * 1.35:.1f}"/></clipPath>'
                )
                scene.css.append(
                    f".{cid} {{ animation: {cid} {period}s steps({n}) infinite; }} "
                    f"@keyframes {cid} {{ to {{ transform: translateY({-n * TC_STEP}px); }} }}"
                )
                strip = "".join(digits(e, cx, y + i * TC_STEP) for i, e in enumerate(entries))
                pieces.append(f'<g clip-path="url(#{cid})"><g class="loop {cid}">{strip}</g></g>')
            cx += span
    scene.add(f'<g fill="{GREY}" class="rise" style="animation-delay:.1s">{"".join(pieces)}</g>')


def top_band(scene, fonts, label, swatch, hour, running=True):
    scene.add(
        f'<g class="rise" style="animation-delay:.05s"><rect x="{LEFT}" y="32" width="8" height="8" fill="{swatch}"/></g>',
        run(fonts.regular, label, 11, LEFT + 18, 40.5, tracking=0.22, fill=GREY, delay=0.1),
        f'<g class="draw-x" style="animation-delay:.15s"><rect x="{LEFT}" y="58" width="{RIGHT - LEFT}" height="1" fill="{ANTHRACITE}"/></g>',
    )
    timecode(scene, fonts, RIGHT, 40.5, hour, running)


def timeline(scene, y, clips, period=14):
    """Piste de montage en bas de carte, parcourue en boucle par une tête de lecture."""
    span = RIGHT - LEFT
    parts = [f'<rect x="{LEFT}" y="{y}" width="{span}" height="1" fill="{ANTHRACITE}"/>']
    for i in range(25):
        tick = 5 if i % 6 == 0 else 3
        parts.append(f'<rect x="{LEFT + span * i / 24:.1f}" y="{y + 1}" width="1" height="{tick}" fill="{ANTHRACITE}"/>')
    for start, end, color in clips:
        parts.append(
            f'<rect x="{LEFT + span * start + 1:.1f}" y="{y - 11}" width="{span * (end - start) - 2:.1f}" height="7" rx="1.5" fill="{color}"/>'
        )
    scene.add(f'<g class="draw-x" style="animation-delay:.6s">{"".join(parts)}</g>')
    scene.css.append(
        f".playhead {{ animation: playhead {period}s linear infinite; }} "
        f"@keyframes playhead {{ to {{ transform: translateX({span}px); }} }}"
    )
    scene.add(
        f'<g class="rise" style="animation-delay:1s"><g class="loop playhead">'
        f'<rect x="{LEFT - 0.75}" y="{y - 18}" width="1.5" height="24" fill="{IVORY}"/>'
        f'<path d="M{LEFT - 4} {y - 22}h8l-4 5z" fill="{IVORY}"/></g></g>'
    )


def opening_card(fonts):
    h = 360
    cx, cy = W / 2, h / 2
    count_start, step = 0.35, 0.8
    cut = count_start + 3 * step
    sweep_r = 50
    sweep_len = 2 * math.pi * sweep_r
    sc = Scene()
    sc.css.append(
        f".digit {{ opacity: 0; animation: show {step}s step-end; }} "
        f".sweep {{ animation: sweep {step}s linear {count_start}s 3 both; }} "
        f".leader {{ animation: out .25s ease {cut:.2f}s forwards; }} "
        f".flash {{ opacity: 0; animation: flash .35s ease-out {cut:.2f}s; }} "
        f"@keyframes show {{ from, to {{ opacity: 1; }} }} "
        f"@keyframes sweep {{ from {{ stroke-dashoffset: {sweep_len:.2f}; }} to {{ stroke-dashoffset: 0; }} }} "
        f"@keyframes out {{ to {{ opacity: 0; visibility: hidden; }} }} "
        f"@keyframes flash {{ 0% {{ opacity: 0; }} 20% {{ opacity: .22; }} 100% {{ opacity: 0; }} }}"
    )

    face, size = fonts.semibold, 150
    s = size / face.upm
    digits = []
    for i, ch in enumerate("321"):
        x_min, y_min, x_max, y_max = face.bounds(ch)
        x = cx - (x_min + x_max) / 2 * s
        y = cy + (y_min + y_max) / 2 * s
        digits.append(
            f'<g class="digit" style="animation-delay:{count_start + i * step:.2f}s" fill="{IVORY}">{face.use(ch, x, y, size)}</g>'
        )
    sc.add(
        f'<g class="leader">'
        f'<path d="M0 {cy}H{W}M{cx} 0V{h}" stroke="{CARBON}" stroke-width="1.5"/>'
        f'<g transform="rotate(-90 {cx} {cy})"><circle class="sweep" cx="{cx}" cy="{cy}" r="{sweep_r}" '
        f'fill="none" stroke="{CARBON}" stroke-width="{2 * sweep_r}" '
        f'stroke-dasharray="{sweep_len:.2f}" stroke-dashoffset="{sweep_len:.2f}"/></g>'
        f'<circle cx="{cx}" cy="{cy}" r="100" fill="none" stroke="{ANTHRACITE}" stroke-width="1.5"/>'
        f'<circle cx="{cx}" cy="{cy}" r="118" fill="none" stroke="{ANTHRACITE}" stroke-width="2"/>'
        + "".join(digits)
        + "</g>"
    )
    sc.add(
        run(fonts.regular, "RÉALISÉ PAR  ·  DIRECTED BY", 12, cx, 118, tracking=0.28, anchor="middle", fill=GREY, delay=cut + 0.25),
        run(fonts.semibold, "PHILIPPE VERLAIN", 52, cx, 182, tracking=0.14, anchor="middle", delay=cut + 0.55, stagger=0.045),
        f'<g class="draw-c" style="animation-delay:{cut + 1.35:.2f}s"><rect x="{cx - 28}" y="204" width="56" height="1.5" fill="{GREY}"/></g>',
        run(fonts.regular, "Intégrateur web  ·  Monteur vidéo", 18, cx, 240, tracking=0.02, anchor="middle", delay=cut + 1.6),
        run(fonts.light, "Web developer  ·  Video editor", 13, cx, 266, tracking=0.06, anchor="middle", fill=GREY, delay=cut + 1.8),
        f'<rect class="flash" width="{W}" height="{h}" fill="{IVORY}"/>',
    )
    return card(fonts, "Réalisé par Philippe Verlain, intégrateur web et monteur vidéo", h, sc)


def project_card(fonts, p):
    h = 436
    divider = 430
    right_col = 468
    left_w = divider - LEFT - 30
    right_w = RIGHT - right_col
    sc = Scene()
    top_band(sc, fonts, f"BOBINE {p['reel']:02d}  ·  REEL {p['reel']:02d}", p["accent"], p["reel"])

    title_size = fit(fonts.semibold, p["title"], 52, left_w, 0.04)
    sc.add(
        run(fonts.semibold, p["title"], title_size, LEFT, 124, tracking=0.04, delay=0.3, stagger=0.04),
        f'<g class="draw-x" style="animation-delay:.8s"><rect x="{LEFT}" y="142" width="44" height="3" fill="{p["accent"]}"/></g>',
        run(fonts.regular, p["subtitle"], 19, LEFT, 182, delay=0.9),
    )
    y = 210
    for i, line in enumerate(wrap(fonts.regular, p["pitch_fr"], 15, left_w)):
        sc.add(run(fonts.regular, line, 15, LEFT, y, delay=1.0 + i * 0.06))
        y += 21
    y += 6
    for i, line in enumerate(wrap(fonts.regular, p["pitch_en"], 12.5, left_w)):
        sc.add(run(fonts.regular, line, 12.5, LEFT, y, fill=GREY, delay=1.1 + i * 0.06))
        y += 17
    assert y - 17 <= 304, f"{p['title']} : le texte de gauche déborde ({y - 17})"

    sc.add(
        run(fonts.regular, "TOURNÉ AVEC  ·  SHOT WITH", 10.5, LEFT, 326, tracking=0.2, fill=GREY, delay=1.2),
        run(fonts.regular, p["shot_with"], fit(fonts.regular, p["shot_with"], 14, left_w), LEFT, 348, delay=1.25),
        run(fonts.regular, p["context"], 11.5, LEFT, 368, fill=GREY, delay=1.3),
        f'<g class="draw-y" style="animation-delay:.5s"><rect x="{divider}" y="84" width="1" height="290" fill="{ANTHRACITE}"/></g>',
        run(fonts.regular, "AU GÉNÉRIQUE  ·  IN THE CREDITS", 10.5, right_col, 100, tracking=0.2, fill=GREY, delay=0.6),
    )
    credits = p["credits"]
    gap = min(72, 194 / (len(credits) - 1))
    for i, (role_fr, role_en, name) in enumerate(credits):
        y = 138 + i * gap
        d = 0.8 + i * 0.18
        sc.add(
            run(fonts.regular, role_fr, fit(fonts.regular, role_fr, 13, right_w), right_col, y, fill=GREY, delay=d),
            run(fonts.regular, role_en, fit(fonts.regular, role_en, 11, right_w), right_col, y + 15, fill=GREY, delay=d + 0.04),
            run(fonts.semibold, name, fit(fonts.semibold, name, 20, right_w), right_col, y + 40, delay=d + 0.08),
        )
    timeline(sc, 408, p["clips"])
    return card(fonts, f"Bobine {p['reel']} : {p['title']}", h, sc)


def tech_card(fonts):
    columns = [
        ("Image", "Front-end", ["HTML", "CSS", "JavaScript", "React", "Next.js", "Tailwind CSS", "Motion"]),
        ("Décors", "Design", ["Figma", "Illustrator", "Photoshop"]),
        ("Montage", "Editing", ["After Effects", "Remotion"]),
        ("Machinerie", "Tooling", ["Git", "Vite", "Vercel", "Firebase", "Turso", "WordPress"]),
        ("Assistance", "AI assistance", ["Claude", "Cursor"]),
    ]
    h = 352
    col_w = (RIGHT - LEFT) / len(columns)
    sc = Scene()
    top_band(sc, fonts, "FICHE TECHNIQUE  ·  TECH SPECS", IVORY, 3)
    for i, (fr, en, tools) in enumerate(columns):
        x = LEFT + i * col_w
        d = 0.3 + i * 0.12
        if i:
            sc.add(
                f'<g class="draw-y" style="animation-delay:{d:.2f}s"><rect x="{x - 16:.1f}" y="88" width="1" height="{h - 120}" fill="{CARBON}"/></g>'
            )
        sc.add(
            run(fonts.semibold, fr, 19, x, 106, delay=d),
            run(fonts.regular, en, 11.5, x, 125, fill=GREY, delay=d + 0.05),
            f'<g class="draw-x" style="animation-delay:{d + 0.1:.2f}s"><rect x="{x:.1f}" y="138" width="24" height="2" fill="{GREY}"/></g>',
        )
        for j, tool in enumerate(tools):
            sc.add(run(fonts.regular, tool, 15, x, 170 + j * 24, delay=d + 0.15 + j * 0.05))
    return card(fonts, "Fiche technique", h, sc)


def fin_card(fonts):
    h = 364
    cx = W / 2
    sc = Scene()
    # Fermeture à l'iris des vieux films, jouée à l'envers : le cercle s'ouvre sur la carte.
    sc.defs.append(
        f'<clipPath id="iris"><circle class="iris" cx="{cx}" cy="{h / 2}" r="0">'
        f'<animate attributeName="r" from="0" to="600" begin=".2s" dur="1.4s" fill="freeze" '
        f'calcMode="spline" keyTimes="0;1" keySplines=".6 0 .2 1"/></circle></clipPath>'
    )
    sc.css.append(".nudge { animation: nudge 1.8s ease-in-out infinite; } @keyframes nudge { 50% { transform: translateX(4px); } }")
    arrow_x = RIGHT - 16
    content = [
        run(fonts.semibold, "FIN", 112, cx, 168, tracking=0.06, anchor="middle", delay=0.5),
        run(fonts.regular, "THE END", 12, cx, 196, tracking=0.45, anchor="middle", fill=GREY, delay=0.8),
        f'<g class="draw-c" style="animation-delay:1s"><rect x="{cx - 20}" y="214" width="40" height="1.5" fill="{GREY}"/></g>',
        run(fonts.regular, "Chaque plan compte.", 21, cx, 252, anchor="middle", delay=1.1),
        run(fonts.regular, "Every shot counts.", 13, cx, 274, anchor="middle", fill=GREY, delay=1.2),
        f'<g class="draw-x" style="animation-delay:1.2s"><rect x="{LEFT}" y="296" width="{RIGHT - LEFT}" height="1" fill="{ANTHRACITE}"/></g>',
        run(fonts.regular, "PROCHAINE SÉANCE  ·  NEXT SCREENING", 10.5, LEFT, 320, tracking=0.2, fill=GREY, delay=1.3),
        run(fonts.regular, "Stage dès mars 2027  ·  Internship from March 2027", 14.5, LEFT, 342, delay=1.35),
        run(fonts.regular, "verlain-portfolio.web.app", 10.5, RIGHT, 320, tracking=0.04, anchor="end", fill=GREY, delay=1.3),
        run(fonts.semibold, "PORTFOLIO", 15, arrow_x - 10, 342, tracking=0.12, anchor="end", delay=1.35),
        f'<g class="rise" style="animation-delay:1.4s"><g class="loop nudge">'
        f'<path d="M{arrow_x} {337}h14m-5-5l5 5-5 5" fill="none" stroke="{IVORY}" stroke-width="1.6"/></g></g>',
    ]
    sc.add(f'<g clip-path="url(#iris)">{"".join(content)}</g>')
    return card(fonts, "Fin. Chaque plan compte.", h, sc)


PROJECTS = [
    {
        "file": "01-bunker-rouge.svg",
        "reel": 1,
        "accent": ROUGE_BUNKER,
        "title": "BUNKER ROUGE",
        "subtitle": "Une borne de cinéma.",
        "pitch_fr": "Elle gère les réservations, les billets QR, un assistant IA et un quiz de 998 questions.",
        "pitch_en": "A cinema kiosk with bookings, QR tickets, an AI assistant and a 998-question quiz.",
        "credits": [
            ("Borne, quiz, serveur, caisse et base de données", "Kiosk, quiz, server, checkout and database", "Philippe Verlain"),
            ("Design et intégration des écrans", "Screen design and integration", "Mathys"),
            ("Animation de l'écran de veille", "Screensaver animation", "Olivier"),
            ("Données des films", "Film data", "TMDB"),
        ],
        "shot_with": "JavaScript  ·  Vercel  ·  Turso  ·  API Claude  ·  API TMDB",
        "context": "Projet multimédia 4  ·  TIM  ·  2026",
        "clips": [(0, .2, ANTHRACITE), (.2, .32, ROUGE_BUNKER), (.32, .58, ANTHRACITE), (.58, .66, CARBON), (.66, .9, ANTHRACITE), (.9, 1, ROUGE_BUNKER)],
    },
    {
        "file": "02-pineapple.svg",
        "reel": 2,
        "accent": ORANGE_TRAJET,
        "title": "PINEAPPLE",
        "subtitle": "Le voyage d'un téléphone.",
        "pitch_fr": "Une boutique fictive vend un téléphone. Après l'achat, « Suivre ma commande » remonte son voyage jusqu'aux mines.",
        "pitch_en": "A fictional shop sells a phone. After checkout, “Track my order” rewinds its journey back to the mines.",
        "credits": [
            ("Code", "Code", "Philippe Verlain, Mouhamed"),
            ("Graphisme", "Graphic design", "Luego, Mathys"),
            ("Thème imposé", "Assigned theme", "« Fragile équilibre »"),
        ],
        "shot_with": "HTML  ·  CSS  ·  JavaScript  ·  D3  ·  i18next",
        "context": "Webjam  ·  Projet multimédia 4  ·  TIM  ·  2026",
        "clips": [(0, .14, ORANGE_TRAJET), (.14, .4, ANTHRACITE), (.4, .52, CARBON), (.52, .78, ANTHRACITE), (.78, .86, ORANGE_TRAJET), (.86, 1, ANTHRACITE)],
    },
]


def main():
    font_path = sys.argv[1]
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "generique"
    os.makedirs(out_dir, exist_ok=True)
    fonts = Fonts(font_path)
    cards = {"00-ouverture.svg": opening_card(fonts)}
    for p in PROJECTS:
        cards[p["file"]] = project_card(fonts, p)
    cards["03-fiche-technique.svg"] = tech_card(fonts)
    cards["04-fin.svg"] = fin_card(fonts)
    for name, svg in cards.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        print(f"{name}  {len(svg.encode('utf-8')) // 1024} Ko")


if __name__ == "__main__":
    main()
