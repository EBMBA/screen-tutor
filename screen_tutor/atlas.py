"""Icon atlas: the names of an app's toolbar icons, learned once from their tooltips.

Learning hovers the mouse over each icon (never clicks), reads the tooltip with the
macOS Vision OCR, and stores the icon's pixels with its name. At question time the
stored pixels are matched against the screen, so Claude gets "Highlight is here".
"""

import json
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import Vision
from Foundation import NSURL
from Quartz import (
    CGDataProviderCopyData,
    CGEventCreateMouseEvent,
    CGEventGetLocation,
    CGEventCreate,
    CGEventPost,
    CGImageGetBytesPerRow,
    CGImageGetDataProvider,
    CGImageGetHeight,
    CGImageGetWidth,
    CGImageSourceCreateImageAtIndex,
    CGImageSourceCreateWithURL,
    kCGEventMouseMoved,
    kCGHIDEventTap,
)

ATLAS_DIR = Path.home() / "Library" / "Application Support" / "screen-tutor" / "atlas"
ICON_POINTS = 24  # stored square around an icon's center, in points
TOOLTIP_DELAY = 1.1  # seconds the app takes to show its tooltip
MATCH_SHIFT = 3  # pixels of tolerance when matching an icon against the screen
MATCH_THRESHOLD = 14.0  # mean absolute difference (0-255) under which an icon is recognized
MATCH_CONTRAST = 0.5  # ...and under this share of the icon's own contrast: flat dark icons match anything dark
MATCH_FLOOR = 1.0  # always accepted under this difference

LIST_PROMPT = """Tu repères les icônes cliquables dans un agrandissement net d'une zone d'interface.
Liste chaque petit bouton graphique (icône sans libellé texte écrit dessus) : une ligne par icône,
au format « x y », centre exact en pixels de cette image. Rien d'autre. Si aucune icône : « aucune »."""


@dataclass
class Icon:
    name: str
    x: float  # center, screen points
    y: float


# ---- images -------------------------------------------------------------------

def load_rgb(path: Path) -> np.ndarray:
    """PNG to an H×W×3 uint8 array (native pixels)."""
    source = CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(str(path)), None)
    image = CGImageSourceCreateImageAtIndex(source, 0, None)
    w, h, row = CGImageGetWidth(image), CGImageGetHeight(image), CGImageGetBytesPerRow(image)
    data = CGDataProviderCopyData(CGImageGetDataProvider(image))
    pixels = np.frombuffer(bytes(data), np.uint8).reshape(h, row)[:, : w * 4].reshape(h, w, 4)
    return pixels[:, :, :3].copy()


def _square(img: np.ndarray, x: float, y: float, ppp: float, points: float = ICON_POINTS) -> np.ndarray | None:
    half = int(points * ppp / 2)
    cx, cy = int(x * ppp), int(y * ppp)
    if cy - half < 0 or cx - half < 0 or cy + half > img.shape[0] or cx + half > img.shape[1]:
        return None
    return img[cy - half: cy + half, cx - half: cx + half]


def _screenshot(path: Path, rect: tuple[float, float, float, float] | None = None, display=None) -> Path:
    """The whole display (rect None), or rect given in that display's own points."""
    if rect is None:
        cmd = ["screencapture", "-x", "-D", str(display.number if display else 1)]
    else:
        x, y = (display.left, display.top) if display else (0, 0)
        cmd = ["screencapture", "-x", "-R", ",".join(str(int(v)) for v in (rect[0] + x, rect[1] + y, *rect[2:]))]
    subprocess.run(cmd + [str(path)], check=True)
    return path


def ocr(path: Path) -> list[str]:
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(path)), None)
    handler.performRequests_error_([request], None)
    return [obs.topCandidates_(1)[0].string().strip() for obs in request.results() or []]


# ---- mouse --------------------------------------------------------------------

def mouse_position() -> tuple[float, float]:
    loc = CGEventGetLocation(CGEventCreate(None))
    return loc.x, loc.y


def move_mouse(x: float, y: float) -> None:
    # A real "moved" event (not a warp): apps only show tooltips on hover events.
    CGEventPost(kCGHIDEventTap, CGEventCreateMouseEvent(None, kCGEventMouseMoved, (x, y), 0))


# ---- storage ------------------------------------------------------------------

def _app_dir(app: str) -> Path:
    return ATLAS_DIR / re.sub(r"[^\w\-]+", "_", app)


def load_atlas(app: str) -> list[dict]:
    index = _app_dir(app) / "atlas.json"
    return json.loads(index.read_text()) if index.exists() else []


def _save(app: str, entries: list[dict]) -> None:
    folder = _app_dir(app)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "atlas.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1))


# ---- recognition at question time ---------------------------------------------

def _match(screen: np.ndarray, ref: np.ndarray, x: float, y: float, ppp: float) -> tuple[float, int, int] | None:
    """Best (score, dx, dy) of ref around (x, y) on screen, both int16 arrays."""
    size = ref.shape[0]
    cx, cy = int(x * ppp), int(y * ppp)
    best = None
    for dy in range(-MATCH_SHIFT, MATCH_SHIFT + 1):
        for dx in range(-MATCH_SHIFT, MATCH_SHIFT + 1):
            top, left = cy - size // 2 + dy, cx - size // 2 + dx
            if top < 0 or left < 0 or top + size > screen.shape[0] or left + size > screen.shape[1]:
                continue
            score = float(np.abs(screen[top: top + size, left: left + size] - ref).mean())
            if best is None or score < best[0]:
                best = (score, dx, dy)
    return best


def _recognized(ref: np.ndarray, score: float) -> bool:
    """A match counts if it is close in absolute terms and small next to what makes the icon distinct.

    With several Resolve pages in the atlas, a dark low-contrast icon of one page would
    otherwise "match" a plain dark area of another.
    """
    contrast = float(np.abs(ref - np.median(ref.reshape(-1, 3), axis=0)).mean())
    return score < MATCH_THRESHOLD and score < max(MATCH_FLOOR, MATCH_CONTRAST * contrast)


def visible_icons(app: str, full_png: Path, points_width: float) -> list[Icon]:
    """Atlas icons whose pixels match the screen where they were learned (± a few pixels)."""
    entries = load_atlas(app)
    if not entries:
        return []
    folder = _app_dir(app)
    screen = load_rgb(full_png).astype(np.int16)
    ppp = screen.shape[1] / points_width
    scored: list[tuple[float, Icon]] = []
    for e in entries:
        ref = np.load(folder / e["pixels"]).astype(np.int16)
        best = _match(screen, ref, e["x"], e["y"], ppp)
        if best is not None and _recognized(ref, best[0]):
            scored.append((best[0], Icon(e["name"], e["x"] + best[1] / ppp, e["y"] + best[2] / ppp)))
    found: list[Icon] = []
    for _, icon in sorted(scored, key=lambda s: s[0]):  # one icon per spot: the closest match
        if all(abs(icon.x - f.x) > 6 or abs(icon.y - f.y) > 6 for f in found):
            found.append(icon)
    return found


# ---- learning -----------------------------------------------------------------

def _candidates(lister, full: Path, full_img: np.ndarray, points: tuple[float, float], tmp: Path,
                region=None, tile=(480, 300)) -> list[tuple[float, float]]:
    """Asks Claude for the icons in each tile of the screen (or region); returns centers in points."""
    from .brain import _StreamParser, _image  # local: brain imports this module

    pw, ph = points
    ppp = full_img.shape[1] / pw
    rx, ry, rw, rh = region or (0, 0, pw, ph)
    found: list[tuple[float, float]] = []
    tiles = [(left, top) for top in range(int(ry), int(ry + rh), tile[1])
             for left in range(int(rx), int(rx + rw), tile[0])]
    for n, (left, top) in enumerate(tiles, 1):
        w, h = min(tile[0], rx + rw - left), min(tile[1], ry + rh - top)
        crop = tmp / f"tile{n}.png"
        subprocess.run(["sips", "--cropToHeightWidth", str(int(h * ppp)), str(int(w * ppp)),
                        "--cropOffset", str(int(top * ppp)), str(int(left * ppp)),
                        str(full), "--out", str(crop)], capture_output=True, check=True)
        with lister._lock:
            lister._ensure_process()
            reply = lister._send([_image(crop), {"type": "text", "text": "Liste les icônes."}],
                                 _StreamParser(lambda p: None, lambda s: None))
        for x, y in re.findall(r"(\d+)\s+(\d+)", reply.text):
            px, py = left + int(x) / ppp, top + int(y) / ppp
            if not (left <= px < left + w and top <= py < top + h):
                continue  # outside the tile it was asked about
            if all(abs(px - fx) > 8 or abs(py - fy) > 8 for fx, fy in found):
                found.append((px, py))
        print(f"[atlas] zone {n}/{len(tiles)} : {len(found)} icônes repérées", flush=True)
    return found


def _tooltip(x: float, y: float, pw: float, ph: float, tmp: Path, n: int, display) -> str | None:
    """Text of the tooltip that appears near (x, y) while the mouse hovers there.

    The tooltip box is found as what changed between a shot before and one during the
    hover, leaving out the icon's own row (its hover highlight); only that box is read.
    """
    left, top = max(0.0, x - 380), max(0.0, y - 70)
    rect = (left, top, min(700, pw - left), min(220, ph - top))
    before_png = _screenshot(tmp / f"b{n}.png", rect, display)
    move_mouse(display.left + x, display.top + y)
    time.sleep(TOOLTIP_DELAY)
    after_png = _screenshot(tmp / f"a{n}.png", rect, display)
    before, after = load_rgb(before_png).astype(np.int16), load_rgb(after_png).astype(np.int16)
    if before.shape != after.shape:
        return None
    ppp = after.shape[1] / rect[2]
    changed = np.abs(after - before).sum(axis=2) > 60
    row = int((y - top) * ppp)
    band = int(ICON_POINTS / 2 * ppp) + 2
    changed[max(0, row - band): row + band] = False  # the hovered icon itself
    if changed.sum() < 200:
        return None
    rows, cols = np.where(changed)
    y0, y1 = max(0, rows.min() - 4), min(after.shape[0], rows.max() + 5)
    x0, x1 = max(0, cols.min() - 4), min(after.shape[1], cols.max() + 5)
    box = tmp / f"t{n}.png"
    subprocess.run(["sips", "--cropToHeightWidth", str(y1 - y0), str(x1 - x0),
                    "--cropOffset", str(y0), str(x0), str(after_png), "--out", str(box)],
                   capture_output=True, check=True)
    texts = [clean_name(t) for t in ocr(box)]
    texts = [t for t in texts if sum(c.isalpha() for c in t) >= 3]
    return max(texts, key=len) if texts else None


def clean_name(text: str) -> str:
    """Drops what the OCR reads from the icon drawn inside the tooltip ("4Tracker", "O. oKey", "BlurD")."""
    words = text.strip(" |·•-–—:").split()
    while len(words) > 1 and len(words[0].strip(".")) <= 2:
        words.pop(0)
    while len(words) > 1 and len(words[-1]) <= 1:
        words.pop()
    name = " ".join(words)
    name = re.sub(r"^[a-zA-Z0-9]\.\s*", "", name)  # o.HDR Grade
    name = re.sub(r"^\d+(?=[A-Z])", "", name)  # 4Tracker
    name = re.sub(r"^[a-z](?=[A-Z])", "", name)  # oKey
    name = re.sub(r"(?<=[a-z])[A-Z]$", "", name)  # BlurD
    return name.strip(" .|")


def learn(app: str, lister, display, region=None) -> int:
    """Hovers every icon Claude spots on that screen (or in region, in its points) and records the ones with a tooltip.

    Positions are stored in the screen's own points, as captures give them at question time.

    Each Resolve page has its own icons, sometimes at the same spot as another page's:
    a spot counts as already learned only if the stored pixels are what is on screen now.
    """
    pw, ph = points = (display.width, display.height)
    entries = load_atlas(app)
    folder = _app_dir(app)
    folder.mkdir(parents=True, exist_ok=True)
    empty_file = folder / "no_tooltip.json"
    empty = json.loads(empty_file.read_text()) if empty_file.exists() else []
    empty = [e for e in empty if isinstance(e, dict)]  # older position-only entries are dropped

    with tempfile.TemporaryDirectory(prefix="screen-tutor-atlas-") as t:
        tmp = Path(t)
        park = (display.left + pw - 2, display.top + ph - 2)  # bottom-right corner: no tooltip there
        move_mouse(*park)
        time.sleep(0.5)
        full = _screenshot(tmp / "full.png", display=display)
        img = load_rgb(full)
        screen = img.astype(np.int16)
        ppp = img.shape[1] / pw

        def on_screen(e: dict) -> bool:
            ref = np.load(folder / e["pixels"]).astype(np.int16)
            best = _match(screen, ref, e["x"], e["y"], ppp)
            return best is not None and _recognized(ref, best[0])

        here = [e for e in [*entries, *empty] if on_screen(e)]  # learned spots visible on this page

        def known(x: float, y: float) -> bool:
            return any(abs(e["x"] - x) <= 6 and abs(e["y"] - y) <= 6 for e in here)

        def file_for(prefix: str, x: float, y: float) -> str:
            n, key = 0, f"{prefix}_{round(x)}_{round(y)}.npy"
            while (folder / key).exists():
                n += 1
                key = f"{prefix}_{round(x)}_{round(y)}_{n}.npy"
            return key

        found = _candidates(lister, full, img, points, tmp, region)
        spots = [(x, y) for x, y in found if not known(x, y)]
        print(f"[atlas] {len(spots)} icônes à survoler ({len(found) - len(spots)} déjà connues)", flush=True)
        learned = 0
        for n, (x, y) in enumerate(spots, 1):
            if not _user_idle(park):
                print("[atlas] la souris bouge : apprentissage interrompu ; relance-le, il reprendra là où il s'est arrêté")
                break
            name = _tooltip(x, y, pw, ph, tmp, n, display)
            move_mouse(*park)
            time.sleep(0.35)  # let the tooltip disappear before the next "before" shot
            pixels = _square(img, x, y, ppp)
            if pixels is None:
                continue
            if not name:
                key = file_for("none", x, y)
                np.save(folder / key, pixels)
                spot = {"x": round(x, 1), "y": round(y, 1), "pixels": key}
                empty.append(spot)
                here.append(spot)
                empty_file.write_text(json.dumps(empty))
                continue
            if any(e.get("name") == name and abs(e["x"] - x) < 35 and abs(e["y"] - y) < 8 for e in here):
                name += " (flèche du menu)"  # a dropdown arrow repeats its button's tooltip
            key = file_for("icon", x, y)
            np.save(folder / key, pixels)
            entry = {"name": name, "x": round(x, 1), "y": round(y, 1), "pixels": key}
            entries.append(entry)
            here.append(entry)
            learned += 1
            _save(app, entries)  # saved as we go: an interruption keeps the work done
            print(f"[atlas] {n}/{len(spots)} ({round(x)}, {round(y)}) : {name}", flush=True)
        _save(app, entries)
    return learned


def _user_idle(park: tuple[float, float]) -> bool:
    """True if the mouse is still where we parked it, or was nudged once and then left alone."""
    x, y = mouse_position()
    if abs(x - park[0]) <= 3 and abs(y - park[1]) <= 3:
        return True
    time.sleep(2)
    if mouse_position() != (x, y):
        return False  # still moving: someone is using the mouse
    move_mouse(*park)
    time.sleep(0.4)
    return True
