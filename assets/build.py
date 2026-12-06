"""Generates Screen Tutor's artwork as SVG files (logo, hero animation, sharing visuals).

The story every piece tells: the tutor is a large, soft shape that always supports from
below; the learner is a small coral dot. The tutor never moves the dot: it draws a ring
where the next step is (Screen Tutor's on-screen circle), and the dot makes the jump.

    uv run python assets/build.py        # writes the SVGs next to this file
"""

from pathlib import Path

OUT = Path(__file__).parent

PAPER = "#EFE8DC"
INK = "#1E3557"  # deep navy
TEAL = "#3D7A80"
SAGE = "#86AE9F"
FOREST = "#3F6B4A"
CORAL = "#EC6447"
ORANGE = "#F29A3A"
MUSTARD = "#E2B046"
PINK = "#EE9C97"

FONT = "Futura, 'Avenir Next', 'Century Gothic', 'Trebuchet MS', sans-serif"


def grain(fid: str = "grain", opacity: float = 0.22) -> str:
    """Paper grain: fine noise multiplied over everything (defs + style)."""
    return f"""<filter id="{fid}" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="3" stitchTiles="stitch"/>
      <feColorMatrix values="0 0 0 0 0.12  0 0 0 0 0.10  0 0 0 0 0.08  0 0 0 {opacity} 0"/>
      <feComposite in2="SourceGraphic" operator="in"/>
    </filter>"""


def svg(w: int, h: int, body: str, defs: str = "", title: str = "Screen Tutor") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{title}">
  <title>{title}</title>
  <defs>
    {grain()}
    {defs}
  </defs>
  <style>.m{{mix-blend-mode:multiply}}</style>
{body}
  <rect width="{w}" height="{h}" fill="#fff" filter="url(#grain)" class="m" pointer-events="none"/>
</svg>
"""


# ---- logo ---------------------------------------------------------------------

def cradle(cx: float = 256, cy: float = 256, s: float = 1.0, blend: bool = True) -> str:
    """The tutor: a cupped hand, two nested arcs, in a 512 box centred on (cx, cy)."""
    def t(x, y):
        return f"{cx + (x - 256) * s:.1f} {cy + (y - 256) * s:.1f}"
    m = ' class="m"' if blend else ""
    return f"""
    <path{m} d="M {t(78, 236)} A {178 * s:.1f} {178 * s:.1f} 0 0 0 {t(434, 236)}" fill="none" stroke="{INK}" stroke-width="{64 * s:.1f}" stroke-linecap="round"/>
    <path{m} d="M {t(146, 262)} A {114 * s:.1f} {106 * s:.1f} 0 0 0 {t(374, 262)}" fill="none" stroke="{TEAL}" stroke-width="{42 * s:.1f}" stroke-linecap="round" opacity="0.9"/>"""


LEARNER = (240, 292)  # the learner's place in the 512 box: resting in the hand
NEXT = (356, 118)  # the ring: where the next step is, above and outside the hand


def mark(cx: float = 256, cy: float = 256, s: float = 1.0, halo: bool = False) -> str:
    """The mark in a 512 box: the hand, the learner resting in it, the ring showing the way."""
    lx, ly = cx + (LEARNER[0] - 256) * s, cy + (LEARNER[1] - 256) * s
    nx, ny = cx + (NEXT[0] - 256) * s, cy + (NEXT[1] - 256) * s
    glow = f'<circle class="m" cx="{nx:.1f}" cy="{ny:.1f}" r="{92 * s:.1f}" fill="{PINK}" opacity="0.45"/>' if halo else ""
    return f"""
  <g>{glow}{cradle(cx, cy, s)}
    <circle class="m" cx="{lx:.1f}" cy="{ly:.1f}" r="{40 * s:.1f}" fill="{CORAL}"/>
    <circle cx="{nx:.1f}" cy="{ny:.1f}" r="{46 * s:.1f}" fill="none" stroke="{ORANGE}" stroke-width="{12 * s:.1f}"/>
  </g>"""


def logo_mark() -> str:
    return svg(512, 512, mark(), title="Screen Tutor logo")


def app_icon() -> str:
    """macOS-style rounded square."""
    clip = '<clipPath id="squircle"><rect x="40" y="40" width="432" height="432" rx="100"/></clipPath>'
    body = f"""
  <g clip-path="url(#squircle)">
    <rect x="40" y="40" width="432" height="432" fill="{PAPER}"/>
    {mark(256, 276, 0.78, halo=True)}
  </g>"""
    return svg(512, 512, body, defs=clip, title="Screen Tutor app icon")


def wordmark(x: float, y: float, size: float, color: str = INK) -> str:
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="500" '
            f'letter-spacing="{size * 0.02:.1f}" fill="{color}">Screen Tutor</text>')


def logo_horizontal() -> str:
    body = f"""
  <rect width="1200" height="360" fill="{PAPER}"/>
  {mark(190, 185, 0.62)}
  {wordmark(370, 215, 112)}
  <text x="374" y="270" font-family="{FONT}" font-size="34" fill="{TEAL}" letter-spacing="1">Shows you the way. You take the step.</text>"""
    return svg(1200, 360, body, title="Screen Tutor")


# ---- hero animation -------------------------------------------------------------

# Where the learner rests, step after step; the last place is where it becomes the sun.
PLACES = [(230, 410), (445, 335), (660, 262), (875, 190)]
SUN = (1062, 120)
BLOOMS = [TEAL, FOREST, MUSTARD, ORANGE]  # the skill left behind at each place
DOT_R, RING_R, BLOOM_R, HAND = 22, 36, 128, 0.55
LOOP = 12.0  # seconds
HOPS = [0.8, 3.3, 5.8, 8.3]  # the ring appears; the learner jumps 0.9 s later


def _kt(points: list[tuple[float, object]]) -> tuple[str, str]:
    """[(seconds, value)] to SMIL keyTimes/values over the whole loop."""
    pts = [(0.0, points[0][1]), *points, (LOOP, points[-1][1])]
    times = ";".join(f"{min(t, LOOP) / LOOP:.4f}" for t, _ in pts)
    values = ";".join(str(v) for _, v in pts)
    return times, values


def anim(attr: str, points: list[tuple[float, object]], spline: bool = False, tag: str = "animate") -> str:
    times, values = _kt(points)
    extra = ""
    if spline:
        n = len(times.split(";")) - 1
        extra = ' calcMode="spline" keySplines="' + ";".join(["0.45 0 0.35 1"] * n) + '"'
    kind = ' type="translate"' if tag == "animateTransform" else ""
    return (f'<{tag} attributeName="{attr}"{kind} dur="{LOOP}s" repeatCount="indefinite" '
            f'keyTimes="{times}" values="{values}"{extra}/>')


def _hand_at(x: float, y: float) -> tuple[float, float]:
    """Hand centre that puts the learner at (x, y) in its palm."""
    return x - (LEARNER[0] - 256) * HAND, y - (LEARNER[1] - 256) * HAND


def hero(animated: bool = True, w: int = 1200, h: int = 520, final_state: bool = False) -> str:
    places = PLACES + [SUN]
    parts = [f'<rect width="{w}" height="{h}" fill="{PAPER}"/>']

    # The glow where the learner is heading.
    parts.append(f'<circle class="m" cx="{SUN[0]}" cy="{SUN[1]}" r="80" fill="{PINK}" opacity="{0.6 if final_state else 0.2}">'
                 + (anim("opacity", [(9.8, 0.2), (10.4, 0.6), (11.4, 0.6), (11.9, 0.2)]) if animated else "")
                 + "</circle>")

    # Skills: each place blooms into colour once the learner has jumped from it.
    for k, color in enumerate(BLOOMS):
        x, y = places[k]
        landed = HOPS[k] + 1.5
        grown = [(landed - 0.2, 0), (landed + 0.7, 1), (11.4, 1), (11.9, 0)]
        rx, ry = BLOOM_R * 1.06, BLOOM_R * 0.9
        a = ""
        if animated:
            a = (anim("rx", [(t, round(v * rx, 1)) for t, v in grown], spline=True)
                 + anim("ry", [(t, round(v * ry, 1)) for t, v in grown], spline=True))
        size = (rx, ry) if final_state or not animated and final_state else (0, 0)
        parts.append(f'<ellipse class="m" cx="{x}" cy="{y + 44}" rx="{size[0]:.1f}" ry="{size[1]:.1f}" '
                     f'transform="rotate({-16 + 9 * k} {x} {y + 44})" fill="{color}" opacity="0.82">{a}</ellipse>')

    # The tutor's hand: always below the learner, following it after each jump.
    hx, hy = _hand_at(*(places[-2] if final_state else places[0]))
    move = ""
    if animated:
        pts = [(0.0, "0 0")]
        for k, t0 in enumerate(HOPS[:-1]):  # not the last jump: the learner goes on alone
            nx, ny = _hand_at(*places[k + 1])
            dx, dy = nx - hx, ny - hy
            prev = pts[-1][1]
            pts += [(t0 + 1.55, prev), (t0 + 2.1, f"{dx:.1f} {dy:.1f}")]
        pts += [(11.4, pts[-1][1]), (11.95, "0 0")]
        move = anim("transform", pts, tag="animateTransform")
    parts.append(f"<g>{move}{cradle(hx, hy, HAND, blend=False)}</g>")

    # The ring: the tutor shows where the next step is.
    if animated:
        ring_x, ring_y, ring_r, ring_op, halo_op = [], [], [], [], []
        for k, t0 in enumerate(HOPS):
            x, y = places[k + 1]
            ring_x += [(t0 - 0.01, x), (t0, x)]
            ring_y += [(t0 - 0.01, y), (t0, y)]
            ring_r += [(t0, 8), (t0 + 0.45, RING_R + 4), (t0 + 0.7, RING_R)]
            ring_op += [(t0, 0), (t0 + 0.3, 1), (t0 + 1.45, 1), (t0 + 1.8, 0)]
            halo_op += [(t0, 0), (t0 + 0.3, 0.14), (t0 + 1.45, 0.14), (t0 + 1.8, 0)]
        x1, y1 = places[1]
        parts.append(f'<circle class="m" cx="{x1}" cy="{y1}" r="{RING_R + 16}" fill="{CORAL}" opacity="0">'
                     + anim("cx", ring_x) + anim("cy", ring_y) + anim("opacity", halo_op) + "</circle>")
        parts.append(f'<circle cx="{x1}" cy="{y1}" r="{RING_R}" fill="none" stroke="{CORAL}" stroke-width="6" opacity="0">'
                     + anim("cx", ring_x) + anim("cy", ring_y) + anim("r", ring_r) + anim("opacity", ring_op) + "</circle>")

    # The learner: it makes every jump itself.
    if animated:
        xs, ys = [(0.3, places[0][0])], [(0.3, places[0][1])]
        for k, t0 in enumerate(HOPS):
            (x0, y0), (x1, y1) = places[k], places[k + 1]
            j0, j1 = t0 + 0.9, t0 + 1.5
            xs += [(j0, x0), (j1, x1)]
            ys += [(j0, y0), ((j0 + j1) / 2, min(y0, y1) - 70), (j1, y1)]
        dot = (f'<circle cx="{places[0][0]}" cy="{places[0][1]}" r="{DOT_R}" fill="{CORAL}">'
               + anim("cx", xs, spline=True) + anim("cy", ys, spline=True)
               + anim("r", [(9.8, DOT_R), (10.4, 48)], spline=True)
               + anim("fill", [(9.8, CORAL), (10.4, ORANGE)])
               + anim("opacity", [(0.0, 0), (0.3, 1), (11.4, 1), (11.9, 0)]) + "</circle>")
    else:
        x, y = SUN if final_state else places[0]
        dot = f'<circle cx="{x}" cy="{y}" r="{48 if final_state else DOT_R}" fill="{ORANGE if final_state else CORAL}"/>'
    parts.append(dot)
    return svg(w, h, "\n  ".join(parts), title="Screen Tutor shows the next step; the learner takes it")


def hero_with_text() -> str:
    """README hero: the animation and the promise."""
    body = hero().split("<defs>", 1)
    inner = body[1].split("</style>", 1)[1].rsplit('<rect width="1200" height="520" fill="#fff"', 1)[0]
    text = f"""
  <text x="70" y="110" font-family="{FONT}" font-size="54" font-weight="500" fill="{INK}">Shows you the way.</text>
  <text x="70" y="176" font-family="{FONT}" font-size="54" font-weight="500" fill="{CORAL}">You take the step.</text>"""
    return svg(1200, 520, inner + text, title="Screen Tutor: shows you the way, you take the step")


# ---- sharing visuals ------------------------------------------------------------

def social_preview() -> str:
    """GitHub social preview, 1280×640: final scene, logo and promise."""
    scene = hero(animated=False, final_state=True)
    inner = scene.split("</style>", 1)[1].rsplit('<rect width="1200" height="520" fill="#fff"', 1)[0]
    body = f"""
  <rect width="1280" height="640" fill="{PAPER}"/>
  <g transform="translate(120 150)">{inner}</g>
  {mark(118, 104, 0.30)}
  {wordmark(190, 126, 60)}
  <text x="70" y="250" font-family="{FONT}" font-size="46" font-weight="500" fill="{INK}">Shows you the way.</text>
  <text x="70" y="306" font-family="{FONT}" font-size="46" font-weight="500" fill="{CORAL}">You take the step.</text>
  <text x="72" y="356" font-family="{FONT}" font-size="24" fill="{TEAL}">A voice tutor for macOS that points, never clicks for you.</text>"""
    return svg(1280, 640, body, title="Screen Tutor")


def poster() -> str:
    """Portrait poster, 1080×1350: the hand lifts the learner; the ring shows where to go."""
    hand_x, hand_y, k = 470, 1010, 1.25
    lx, ly = hand_x + (LEARNER[0] - 256) * k, hand_y + (LEARNER[1] - 256) * k
    rx, ry = 800, 600
    body = f"""
  <rect width="1080" height="1350" fill="{PAPER}"/>
  <circle class="m" cx="{rx}" cy="{ry}" r="170" fill="{PINK}" opacity="0.5"/>
  <ellipse class="m" cx="170" cy="1330" rx="300" ry="230" transform="rotate(-14 170 1330)" fill="{TEAL}" opacity="0.85"/>
  <ellipse class="m" cx="520" cy="1390" rx="320" ry="220" transform="rotate(-6 520 1390)" fill="{FOREST}" opacity="0.8"/>
  <ellipse class="m" cx="880" cy="1330" rx="290" ry="230" transform="rotate(10 880 1330)" fill="{MUSTARD}" opacity="0.85"/>
  <ellipse class="m" cx="1020" cy="1110" rx="190" ry="150" transform="rotate(18 1020 1110)" fill="{ORANGE}" opacity="0.8"/>
  {cradle(hand_x, hand_y, k, blend=False)}
  <circle cx="{lx:.1f}" cy="{ly:.1f}" r="{40 * k:.1f}" fill="{CORAL}"/>
  <path d="M {lx + 30:.1f} {ly - 62:.1f} Q {lx + 120:.1f} {ry - 40} {rx - 86} {ry + 40}" fill="none" stroke="{CORAL}" stroke-width="6" stroke-linecap="round" stroke-dasharray="1 18"/>
  <circle cx="{rx}" cy="{ry}" r="70" fill="none" stroke="{CORAL}" stroke-width="12"/>
  <text x="80" y="170" font-family="{FONT}" font-size="76" font-weight="500" fill="{INK}">Shows you</text>
  <text x="80" y="256" font-family="{FONT}" font-size="76" font-weight="500" fill="{INK}">the way.</text>
  <text x="80" y="360" font-family="{FONT}" font-size="76" font-weight="500" fill="{CORAL}">You take</text>
  <text x="80" y="446" font-family="{FONT}" font-size="76" font-weight="500" fill="{CORAL}">the step.</text>
  {wordmark(80, 1290, 40, PAPER)}"""
    return svg(1080, 1350, body, title="Screen Tutor poster")


def square() -> str:
    """Square post, 1080×1080: the mark large, the promise below."""
    body = f"""
  <rect width="1080" height="1080" fill="{PAPER}"/>
  {mark(540, 480, 1.25, halo=True)}
  <text x="540" y="860" text-anchor="middle" font-family="{FONT}" font-size="62" font-weight="500" fill="{INK}">Shows you the way.</text>
  <text x="540" y="940" text-anchor="middle" font-family="{FONT}" font-size="62" font-weight="500" fill="{CORAL}">You take the step.</text>"""
    return svg(1080, 1080, body, title="Screen Tutor")


def palette() -> str:
    """The palette as a strip of swatches, for BRAND.md."""
    colors = [("Paper", PAPER), ("Ink", INK), ("Teal", TEAL), ("Coral", CORAL), ("Orange", ORANGE),
              ("Pink", PINK), ("Forest", FOREST), ("Mustard", MUSTARD), ("Sage", SAGE)]
    cells = []
    for i, (name, hex_) in enumerate(colors):
        x = 20 + i * 110
        cells.append(f'<rect x="{x}" y="20" width="96" height="96" rx="20" fill="{hex_}" stroke="#00000014"/>'
                     f'<text x="{x + 48}" y="140" text-anchor="middle" font-family="{FONT}" font-size="15" fill="{INK}">{name}</text>'
                     f'<text x="{x + 48}" y="160" text-anchor="middle" font-family="{FONT}" font-size="13" fill="{TEAL}">{hex_}</text>')
    return svg(1010, 180, f'<rect width="1010" height="180" fill="#FBF8F3"/>' + "".join(cells), title="Screen Tutor palette")


FILES = {
    "palette.svg": palette,
    "logo.svg": logo_mark,
    "icon.svg": app_icon,
    "logo-horizontal.svg": logo_horizontal,
    "hero.svg": hero_with_text,
    "social-preview.svg": social_preview,
    "poster.svg": poster,
    "square.svg": square,
}

if __name__ == "__main__":
    for name, make in FILES.items():
        (OUT / name).write_text(make())
        print("wrote", OUT / name)
