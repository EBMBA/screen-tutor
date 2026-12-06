"""LinkedIn carousel: 8 portrait slides (1080×1350) and the PDF LinkedIn takes as a document post.

    uv run python assets/carousel.py     # writes assets/carousel/*.svg and assets/share/linkedin-carousel.pdf
"""

import subprocess
from pathlib import Path

from build import (
    BLOOMS, CORAL, FONT, FOREST, INK, LEARNER, MUSTARD, ORANGE, PAPER, PINK, SAGE, TEAL,
    cradle, mark, svg,
)

OUT = Path(__file__).parent / "carousel"
PDF = Path(__file__).parent / "share" / "linkedin-carousel.pdf"
W, H = 1080, 1350
TOTAL = 8
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def text(x, y, s, size, color=INK, weight=500, anchor="start", spacing=0):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}" letter-spacing="{spacing}">{s}</text>')


def lines(x, y, items, size, color=INK, gap=1.25, weight=500):
    return "".join(text(x, y + i * size * gap, s, size, color, weight) for i, s in enumerate(items))


def frame(n: int, body: str, footer: str = TEAL) -> str:
    """Paper, the small mark and name at the top, the page number at the bottom."""
    chrome = f"""
  <rect width="{W}" height="{H}" fill="{PAPER}"/>
  {body}
  {mark(112, 104, 0.2)}
  {text(160, 118, "Screen Tutor", 30)}
  {text(W - 80, H - 70, f"{n} / {TOTAL}", 24, footer, 400, "end")}"""
    if n < TOTAL:
        chrome += text(80, H - 70, "Swipe →", 24, footer, 400)
    return svg(W, H, chrome, title=f"Screen Tutor, slide {n}")


def screen(x, y, w, h) -> str:
    """A simple app window: title bar dots and a toolbar of small icons."""
    icons = "".join(
        f'<rect x="{x + 40 + i * 72}" y="{y + 86}" width="44" height="44" rx="12" fill="{INK}" opacity="{0.16 + 0.07 * (i % 3)}"/>'
        for i in range(int((w - 60) / 72)))
    return f"""
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="34" fill="#FBF8F3" stroke="{INK}" stroke-opacity="0.18" stroke-width="3"/>
  <circle cx="{x + 40}" cy="{y + 38}" r="9" fill="{CORAL}" opacity="0.7"/>
  <circle cx="{x + 68}" cy="{y + 38}" r="9" fill="{MUSTARD}" opacity="0.7"/>
  <circle cx="{x + 96}" cy="{y + 38}" r="9" fill="{SAGE}" opacity="0.9"/>
  <line x1="{x}" y1="{y + 66}" x2="{x + w}" y2="{y + 66}" stroke="{INK}" stroke-opacity="0.1" stroke-width="2"/>
  {icons}
  <rect x="{x + 40}" y="{y + 170}" width="{w - 80}" height="{h - 210}" rx="22" fill="{INK}" opacity="0.06"/>"""


def slide1() -> str:
    body = f"""
  {mark(540, 560, 1.3, halo=True)}
  {text(540, 980, "Screen Tutor", 104, INK, 500, "middle")}
  {text(540, 1062, "The AI tutor that shows you the way,", 44, INK, 400, "middle")}
  {text(540, 1120, "and lets you take the step.", 44, CORAL, 500, "middle")}"""
    return frame(1, body)


def slide2() -> str:
    pains = [
        (TEAL, ["Tutorials go stale", "with every release."]),
        (MUSTARD, ["Manuals run to", "thousands of pages."]),
        (CORAL, ["AI assistants do the work", "for you, so you never learn it."]),
    ]
    rows = ""
    for i, (color, words) in enumerate(pains):
        y = 640 + i * 200
        rows += (f'<ellipse class="m" cx="150" cy="{y + 10}" rx="52" ry="44" transform="rotate({-12 + 12 * i} 150 {y + 10})" fill="{color}" opacity="0.9"/>'
                 + lines(240, y, words, 46))
    body = f"""
  {lines(80, 300, ["Learning software", "is still painful."], 92)}
  {text(80, 500, "And it is getting worse.", 40, TEAL, 400)}
  {rows}"""
    return frame(2, body)


def slide3() -> str:
    ix = 160 + 40 + 4 * 72 + 22  # the fifth toolbar icon
    iy = 520 + 86 + 22
    body = f"""
  {lines(80, 300, ["Guidance,", "not automation."], 92)}
  {screen(110, 520, 860, 420)}
  <circle class="m" cx="{ix}" cy="{iy}" r="64" fill="{CORAL}" opacity="0.14"/>
  <circle cx="{ix}" cy="{iy}" r="44" fill="none" stroke="{CORAL}" stroke-width="8"/>
  <rect x="{ix - 30}" y="{iy + 70}" width="230" height="56" rx="28" fill="{CORAL}"/>
  {text(ix + 85, iy + 108, "Click here", 28, PAPER, 500, "middle")}
  {lines(80, 1060, ["It circles the exact control on your screen.", "You make every click, so the skill stays with you."], 38, INK, 1.4, 400)}"""
    return frame(3, body)


def slide4() -> str:
    places = [(200, 980), (390, 880), (580, 780), (770, 680)]
    blooms = "".join(
        f'<ellipse class="m" cx="{x}" cy="{y + 50}" rx="125" ry="105" transform="rotate({-16 + 9 * k} {x} {y + 50})" fill="{c}" opacity="0.82"/>'
        for k, ((x, y), c) in enumerate(zip(places[:3], BLOOMS)))
    hx, hy = places[3]
    k = 0.55
    hand_x, hand_y = hx - (LEARNER[0] - 256) * k, hy - (LEARNER[1] - 256) * k
    body = f"""
  {lines(80, 300, ["Step-by-step", "coaching."], 92)}
  {lines(80, 540, ["It follows your progress, checks each step", "and adapts the next one, like a teacher", "looking over your shoulder."], 38, INK, 1.4, 400)}
  {blooms}
  <g>{cradle(hand_x, hand_y, k, blend=False)}</g>
  <circle cx="{hx}" cy="{hy}" r="22" fill="{CORAL}"/>
  <circle class="m" cx="930" cy="560" r="60" fill="{CORAL}" opacity="0.14"/>
  <circle cx="930" cy="560" r="38" fill="none" stroke="{CORAL}" stroke-width="7"/>"""
    return frame(4, body)


def slide5() -> str:
    cards = [
        (TEAL, "Real menus", ["Reads the app's own menu bar,", "so every path it gives is exact."]),
        (MUSTARD, "Official manual", ["Searches the vendor's manual", "whenever it is in doubt."]),
        (CORAL, "Learned icons", ["Learns unlabeled icons from their", "tooltips, then recognizes them."]),
    ]
    rows = ""
    for i, (color, title, words) in enumerate(cards):
        y = 560 + i * 230
        rows += (f'<rect x="80" y="{y - 70}" width="920" height="196" rx="40" fill="#FBF8F3"/>'
                 f'<circle class="m" cx="170" cy="{y + 28}" r="46" fill="{color}" opacity="0.9"/>'
                 + text(250, y + 6, title, 44)
                 + lines(250, y + 58, words, 30, TEAL, 1.35, 400))
    body = f"""
  {lines(80, 300, ["Grounded in", "the real app."], 92)}
  {rows}
  {text(80, 1215, "No guessing, no outdated screenshots.", 36, INK, 400)}"""
    return frame(5, body)


def slide6() -> str:
    body = f"""
  {lines(80, 300, ["Fast enough", "to feel like a chat."], 92)}
  <circle class="m" cx="250" cy="680" r="170" fill="{MUSTARD}" opacity="0.8"/>
  {text(250, 715, "~2 s", 110, INK, 500, "middle")}
  {lines(470, 650, ["to start answering,", "out loud and on screen"], 40, INK, 1.35, 400)}
  <circle class="m" cx="250" cy="1050" r="170" fill="{SAGE}" opacity="0.85"/>
  {text(250, 1082, "Local", 84, INK, 500, "middle")}
  {lines(470, 1000, ["speech recognition and voice", "on Apple Silicon: your voice", "never leaves your Mac"], 40, INK, 1.35, 400)}"""
    return frame(6, body)


def slide7() -> str:
    hand_x, hand_y, k = 540, 980, 1.05
    lx, ly = hand_x + (LEARNER[0] - 256) * k, hand_y + (LEARNER[1] - 256) * k
    body = f"""
  {lines(80, 300, ["Built for", "DaVinci Resolve."], 92)}
  {text(80, 520, "Works with any Mac app.", 52, CORAL)}
  {text(80, 592, "In English and French.", 40, TEAL, 400)}
  <ellipse class="m" cx="260" cy="1320" rx="320" ry="200" transform="rotate(-12 260 1320)" fill="{TEAL}" opacity="0.85"/>
  <ellipse class="m" cx="620" cy="1370" rx="330" ry="200" fill="{FOREST}" opacity="0.8"/>
  <ellipse class="m" cx="930" cy="1290" rx="260" ry="210" transform="rotate(12 930 1290)" fill="{MUSTARD}" opacity="0.85"/>
  <circle class="m" cx="830" cy="700" r="120" fill="{PINK}" opacity="0.5"/>
  {cradle(hand_x, hand_y, k, blend=False)}
  <circle cx="{lx:.1f}" cy="{ly:.1f}" r="{40 * k:.1f}" fill="{CORAL}"/>
  <path d="M {lx + 26:.1f} {ly - 52:.1f} Q {lx + 110:.1f} 720 772 735" fill="none" stroke="{CORAL}" stroke-width="5" stroke-linecap="round" stroke-dasharray="1 16"/>
  <circle cx="830" cy="700" r="56" fill="none" stroke="{CORAL}" stroke-width="10"/>"""
    return frame(7, body, footer=PAPER)


def slide8() -> str:
    places = [(170, 1130), (350, 1050), (530, 970), (710, 890)]
    blooms = "".join(
        f'<ellipse class="m" cx="{x}" cy="{y + 50}" rx="120" ry="100" transform="rotate({-16 + 9 * k} {x} {y + 50})" fill="{c}" opacity="0.82"/>'
        for k, ((x, y), c) in enumerate(zip(places, BLOOMS)))
    hx, hy = places[3]
    k = 0.5
    hand_x, hand_y = hx - (LEARNER[0] - 256) * k, hy - (LEARNER[1] - 256) * k
    body = f"""
  {lines(80, 300, ["Shows you the way."], 84)}
  {lines(80, 400, ["You take the step."], 84, CORAL)}
  {text(80, 520, "Open source · MIT license", 40, TEAL, 400)}
  <rect x="80" y="570" width="700" height="84" rx="42" fill="{INK}"/>
  {text(430, 625, "github.com/EBMBA/screen-tutor", 34, PAPER, 500, "middle")}
  <circle class="m" cx="900" cy="800" r="110" fill="{PINK}" opacity="0.6"/>
  <circle cx="900" cy="800" r="62" fill="{ORANGE}"/>
  {blooms}
  <g>{cradle(hand_x, hand_y, k, blend=False)}</g>"""
    return frame(8, body)


SLIDES = [slide1, slide2, slide3, slide4, slide5, slide6, slide7, slide8]


def render_jpeg(svg_path: Path) -> Path:
    """The slide as a JPEG at twice its size, rendered by Chrome (the grain stays crisp, the file small)."""
    png, jpg = svg_path.with_suffix(".png"), svg_path.with_suffix(".jpg")
    page = svg_path.with_suffix(".html")
    page.write_text(f'<html><body style="margin:0"><img src="{svg_path.name}" width="{W}" height="{H}"></body></html>')
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    "--allow-file-access-from-files", "--virtual-time-budget=1500", f"--window-size={W},{H}",
                    f"--screenshot={png}", page.as_uri()], check=True, capture_output=True)
    subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "72", str(png), "--out", str(jpg)],
                   check=True, capture_output=True)
    png.unlink()
    page.unlink()
    return jpg


def build_pdf(paths: list[Path]) -> None:
    jpgs = [render_jpeg(p) for p in paths]
    pages = "".join(f'<div class="p"><img src="{j.name}" width="{W}" height="{H}"></div>' for j in jpgs)
    html = OUT / "carousel.html"
    html.write_text(f"""<!doctype html><html><head><style>
@page {{ size: {W}px {H}px; margin: 0 }}
body {{ margin: 0 }} .p {{ width: {W}px; height: {H}px; page-break-after: always; overflow: hidden }}
img {{ display: block }}
</style></head><body>{pages}</body></html>""")
    PDF.parent.mkdir(exist_ok=True)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--allow-file-access-from-files", "--virtual-time-budget=3000",
                    f"--print-to-pdf={PDF}", html.as_uri()], check=True, capture_output=True)
    html.unlink()
    for j in jpgs:
        j.unlink()


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    paths = []
    for i, make in enumerate(SLIDES, 1):
        path = OUT / f"slide-{i}.svg"
        path.write_text(make())
        paths.append(path)
    build_pdf(paths)
    print("wrote", len(paths), "slides and", PDF)
