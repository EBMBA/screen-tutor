import subprocess
from dataclasses import dataclass
from pathlib import Path

# Claude shrinks larger images server-side; sending them at this size keeps the
# coordinates it answers in the frame we told it about.
MAX_MODEL_PIXELS = 1_150_000


@dataclass(frozen=True)
class Display:
    """One screen, in global points with a top-left origin (the space of CGEvent and screencapture -R)."""
    number: int  # screencapture -D number: 1 = main display
    left: float
    top: float
    width: float
    height: float
    name: str = ""

    def contains(self, x: float, y: float) -> bool:
        return self.left <= x < self.left + self.width and self.top <= y < self.top + self.height

    def cocoa_frame(self, main_height: float):
        """Its frame in AppKit coordinates (bottom-left origin of the main display), for windows."""
        from AppKit import NSMakeRect
        return NSMakeRect(self.left, main_height - self.top - self.height, self.width, self.height)


def displays() -> list[Display]:
    """Connected screens, main first; numbered as screencapture -D numbers them."""
    from AppKit import NSScreen
    from Quartz import CGGetActiveDisplayList

    _, ids, _ = CGGetActiveDisplayList(16, None, None)
    order = list(ids or [])
    screens = NSScreen.screens()
    main_height = screens[0].frame().size.height
    found = []
    for screen in screens:
        f = screen.frame()
        display_id = screen.deviceDescription()["NSScreenNumber"]
        number = order.index(display_id) + 1 if display_id in order else len(found) + 1
        found.append(Display(number, f.origin.x, main_height - f.origin.y - f.size.height,
                             f.size.width, f.size.height, str(screen.localizedName())))
    return found


def mouse_location() -> tuple[float, float]:
    """Mouse position in global top-left points."""
    from Quartz import CGEventCreate, CGEventGetLocation

    loc = CGEventGetLocation(CGEventCreate(None))
    return loc.x, loc.y


def display_at(x: float, y: float) -> Display:
    """The screen holding this global point (the main one if none does)."""
    screens = displays()
    return next((d for d in screens if d.contains(x, y)), screens[0])


def display_under_mouse() -> Display:
    return display_at(*mouse_location())


@dataclass
class Crop:
    path: Path
    width: int  # pixels
    height: int
    left: float  # screen points
    top: float
    pixels_per_point: float

    def to_points(self, x: float, y: float) -> tuple[float, float]:
        return self.left + x / self.pixels_per_point, self.top + y / self.pixels_per_point


@dataclass
class Capture:
    path: Path  # image sent to the model
    width: int
    height: int
    full_path: Path  # native (Retina) resolution, for zoomed crops
    full_width: int
    full_height: int
    points_width: float  # screen size in points; all coordinates are local to this screen
    points_height: float
    frontmost_app: str
    display: Display | None = None

    def to_points(self, x: float, y: float) -> tuple[float, float]:
        """Model-image pixels to screen points."""
        return x * self.points_width / self.width, y * self.points_height / self.height

    def crop(self, x: float, y: float, w: float, h: float, dest: Path) -> Crop:
        """Native-resolution crop of the w×h points around (x, y), clamped to the screen."""
        ppp = self.full_width / self.points_width
        w, h = min(w, self.points_width), min(h, self.points_height)
        left = min(max(x - w / 2, 0), self.points_width - w)
        top = min(max(y - h / 2, 0), self.points_height - h)
        px_w, px_h = int(w * ppp), int(h * ppp)
        subprocess.run(
            ["sips", "--cropToHeightWidth", str(px_h), str(px_w),
             "--cropOffset", str(int(top * ppp)), str(int(left * ppp)),
             str(self.full_path), "--out", str(dest)],
            capture_output=True, check=True)
        return Crop(dest, px_w, px_h, left, top, ppp)


def frontmost_app() -> str:
    out = subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to get name of first process whose frontmost is true'],
        capture_output=True, text=True,
    )
    return out.stdout.strip() or "unknown"


def _image_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    values = {k.strip(): int(v) for k, v in
              (line.split(":") for line in out.splitlines()[1:] if ":" in line)}
    return values["pixelWidth"], values["pixelHeight"]


def capture_screen(dest: Path, display: Display | None = None) -> Capture:
    """Capture one screen (by default the one under the mouse): a native copy for zooming, a smaller one for Claude."""
    display = display or display_under_mouse()
    app = frontmost_app()
    full = dest.with_name(dest.stem + "-full.png")
    # -x: no shutter sound, -D: that display only
    subprocess.run(["screencapture", "-x", "-D", str(display.number), str(full)], check=True)
    if not full.exists() or full.stat().st_size == 0:
        raise RuntimeError(
            "Capture vide : autorise l'enregistrement d'écran pour ton terminal "
            "(Réglages Système > Confidentialité et sécurité > Enregistrement de l'écran)."
        )
    full_w, full_h = _image_size(full)
    scale = min(1.0, (MAX_MODEL_PIXELS / (full_w * full_h)) ** 0.5)
    subprocess.run(["sips", "--resampleWidth", str(int(full_w * scale)), str(full), "--out", str(dest)],
                   capture_output=True, check=True)
    width, height = _image_size(dest)
    return Capture(dest, width, height, full, full_w, full_h, display.width, display.height, app, display)
