"""The team's tutorial library behind the Mac window: the files, the engine process and its status line.

Nothing here touches AppKit, so it can be tested on its own. The window (app.py) shows the library
and runs the engine (`python -m screen_tutor …`) as a child process, one at a time.
"""

import os
import re
import signal
import subprocess
import sys
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .tutorial import MAX_BYTES, Tutorial, parse

HOME = Path(os.environ.get("SCREEN_TUTOR_HOME", Path.home() / "Documents" / "Screen Tutor"))
TUTORIALS = HOME / "Tutorials"
SKILLS = HOME / "Skills"
TEAM = HOME / "Team"  # Screen Tutor Cloud: this Mac's copy of the team library (kept in sync, do not edit)
# installed: inside the package; from a checkout: the repository's tutorials folder
EXAMPLES = next((p for p in (Path(__file__).parent / "examples", Path(__file__).parent.parent / "tutorials") if p.is_dir()),
                Path(__file__).parent / "examples")


@dataclass
class Entry:
    path: Path
    tutorial: Tutorial | None
    error: str = ""
    team: bool = False  # from the Screen Tutor Cloud library

    @property
    def cloud_name(self) -> str:
        return self.path.name

    @property
    def title(self) -> str:
        return self.tutorial.title if self.tutorial else self.path.name.removesuffix(".tutor.md")

    @property
    def app(self) -> str:
        if not self.tutorial:
            return ""
        return " ".join(v for v in (self.tutorial.app, self.tutorial.meta.get("version", "")) if v)

    @property
    def steps(self) -> int:
        return len(self.tutorial.steps) if self.tutorial else 0

    @property
    def author(self) -> str:
        return self.tutorial.author if self.tutorial else ""


def ensure_library(folder: Path = TUTORIALS) -> Path:
    """Creates the folder; the first time, it gets the example tutorials so it is never empty."""
    first = not folder.exists()
    folder.mkdir(parents=True, exist_ok=True)
    if first and EXAMPLES.is_dir():
        for example in EXAMPLES.glob("*.tutor.md"):
            (folder / example.name).write_bytes(example.read_bytes())
    return folder


def scan_one(path: Path) -> Entry:
    try:
        return Entry(path, parse(path.read_text(encoding="utf-8")))
    except (ValueError, UnicodeDecodeError, OSError) as exc:
        return Entry(path, None, str(exc))


def scan(folder: Path = TUTORIALS) -> list[Entry]:
    """The library, newest first; a broken file is listed with its error rather than hidden."""
    paths = sorted(folder.glob("*.tutor.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [scan_one(path) for path in paths]


def scan_team(folder: Path = TEAM) -> list[Entry]:
    """The team tutorials synced from the cloud. Only playable ones are listed: the other documents
    (guides, notes) still help the cloud answer questions."""
    if not folder.is_dir():
        return []
    paths = sorted(folder.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    entries = [scan_one(path) for path in paths if not path.name.startswith(".")]
    for e in entries:
        e.team = True
    return [e for e in entries if e.tutorial]


def free_path(folder: Path, name: str) -> Path:
    """folder/name, or name-2, name-3… when a tutorial of that name is already there."""
    stem = name.removesuffix(".tutor.md")
    path, n = folder / f"{stem}.tutor.md", 2
    while path.exists():
        path, n = folder / f"{stem}-{n}.tutor.md", n + 1
    return path


def import_tutorial(source: str, folder: Path = TUTORIALS) -> Path:
    """Copies a tutorial (a file or an http(s) link) into the library; refuses anything that is not one."""
    source = source.strip()
    if re.match(r"^https?://", source):
        request = urllib.request.Request(source, headers={"User-Agent": "screen-tutor"})
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read(MAX_BYTES + 1)
        name = Path(urllib.request.url2pathname(source.split("?")[0])).name
    else:
        path = Path(source).expanduser()
        data, name = path.read_bytes(), path.name
    if len(data) > MAX_BYTES:
        raise ValueError(f"not a tutorial: over {MAX_BYTES // 1000} kB")
    text = data.decode("utf-8")
    tut = parse(text)  # raises ValueError when it is not a tutorial
    if not name.endswith(".tutor.md"):
        from .record import slug
        name = f"{slug(tut.title)}.tutor.md"
    out = free_path(folder, name)
    out.write_text(text, encoding="utf-8")
    return out


# ---- settings: what the Settings window offers, and how it reaches the engine ----

# (value, name, module needed, API key needed); the first is the default
TTS_OPTIONS = [("qwen", "Qwen3-TTS", "mlx_audio", None), ("say", "macOS", None, None),
               ("elevenlabs", "ElevenLabs", "httpx", "ELEVENLABS_API_KEY")]
STT_OPTIONS = [("parakeet", "Parakeet", "parakeet_mlx", None), ("whisper", "Whisper", "mlx_whisper", None),
               ("voxtral", "Voxtral (Mistral)", "httpx", "MISTRAL_API_KEY"), ("none", "", None, None)]
QWEN_VOICES = ["serena", "vivian", "ryan", "aiden", "eric", "dylan", "uncle_fu", "ono_anna", "sohee"]
API_KEYS = ("ELEVENLABS_API_KEY", "MISTRAL_API_KEY", "SCREEN_TUTOR_CLOUD_TOKEN")
KEYCHAIN_SERVICE = "screen-tutor"


def installed(module: str | None) -> bool:
    if not module:
        return True
    import importlib.util
    return importlib.util.find_spec(module) is not None


_SAY_VOICE = re.compile(r"^(.+?)\s+([a-z]{2}_[A-Z0-9]+)\s+#")


def say_voices(language: str, listing: str | None = None) -> list[str]:
    """The macOS voices for a language (fr or en), from `say -v ?`."""
    if listing is None:
        listing = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
    voices = []
    for line in listing.splitlines():
        m = _SAY_VOICE.match(line)
        if m and m.group(2).startswith(f"{language}_") and m.group(1).strip() not in voices:
            voices.append(m.group(1).strip())
    return voices


def microphones() -> list[str]:
    try:
        import sounddevice as sd
        return [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0]
    except Exception:
        return []


def get_key(name: str) -> str:
    """An API key from the macOS Keychain ("" when there is none)."""
    proc = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name, "-w"],
                          capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def set_key(name: str, value: str) -> None:
    """Stores the key in the Keychain (an empty value removes it)."""
    subprocess.run(["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name], capture_output=True)
    if value:
        subprocess.run(["security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", name, "-w", value],
                       capture_output=True, check=True)


def engine_env() -> dict[str, str]:
    """The API keys saved in the Keychain, for the engine's environment (keys already set win)."""
    env = {}
    for name in API_KEYS:
        if not os.environ.get(name) and (value := get_key(name)):
            env[name] = value
    return env


# Claude models offered in the window: (alias given to `claude --model`, name shown); None keeps Claude Code's default
MODELS = [(None, ""), ("fable", "Fable"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku")]


def engine_command(mode: str, *, tutorial: Path | None = None, language: str = "fr", author: str = "",
                   mute: bool = False, model: str | None = None, tts: str | None = None, voice: str | None = None,
                   stt: str | None = None, mic: str | None = None, brain: str | None = None,
                   extra: list[str] | None = None) -> list[str]:
    """The child process for a mode: help (free questions), play (a tutorial) or record."""
    cmd = [sys.executable, "-u", "-m", "screen_tutor", "--language", language]
    if mode == "play":
        cmd += ["--tutorial", str(tutorial)]
    elif mode == "record":
        cmd += ["--record", str(TUTORIALS), "--skills", str(SKILLS)]
        if brain == "cloud":  # written by the service, published to the team library
            cmd += ["--team", str(TEAM)]
        if author:
            cmd += ["--author", author]
    elif mode != "help":
        raise ValueError(f"unknown mode {mode}")
    if mute:
        cmd.append("--mute")
    if brain == "cloud":
        cmd += ["--brain", "cloud"]
    for flag, value in (("--model", model), ("--tts", tts), ("--voice", voice), ("--stt", stt), ("--mic", mic)):
        if value:
            cmd += [flag, value]
    return cmd + (extra or [])


class Engine:
    """One Screen Tutor process at a time; its output lines and its end come back through callbacks."""

    def __init__(self, on_line: Callable[[str], None], on_exit: Callable[[int], None]):
        self.on_line, self.on_exit = on_line, on_exit
        self.proc: subprocess.Popen | None = None
        self.mode = ""

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, mode: str, cmd: list[str], env: dict[str, str] | None = None) -> None:
        if self.running:
            raise RuntimeError("Screen Tutor is already running")
        self.mode = mode
        env = dict(os.environ, PYTHONUNBUFFERED="1", **(env or {}))
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     text=True, bufsize=1, env=env)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self.on_line(line.rstrip("\n"))
        self.on_exit(proc.wait())

    def stop(self) -> None:
        """Like Ctrl+C: the tutor quits, a recording is finished and written."""
        if self.running:
            self.proc.send_signal(signal.SIGINT)

    def kill(self) -> None:
        if self.running:
            self.proc.kill()


_COUNTDOWN = re.compile(r"starting in (\d+) s")
_CRASH = re.compile(r"^[A-Za-z_.]*(Error|Exception|Interrupt): ")
_WROTE = re.compile(r"\[record\] wrote the tutorial (.+?) \((\d+) steps\)")


@dataclass
class Status:
    text: str
    tone: str = "info"  # info, live (something is running), done, warning, error
    path: Path | None = None  # a tutorial that was just written


def status_for(line: str, mode: str, t: Callable[..., str]) -> Status | None:
    """A line of the engine's log, in words for someone who never opened a terminal (None: not worth showing)."""
    line = line.strip()
    if not line:
        return None
    if "Accessibility permission" in line:
        return Status(t("ui_need_accessibility"), "warning")
    if line.startswith("Screen Tutor ready"):
        return Status(t("ui_live_tutorial") if mode == "play" else t("ui_live_help"), "live")
    m = _COUNTDOWN.search(line)
    if m:
        return Status(t("ui_countdown", n=m.group(1)), "live")
    if line.startswith("[record] recording "):
        return Status(t("ui_recording"), "live")
    if line.startswith(("[record] click", "[record] shortcut")):
        return Status(t("ui_recording_action"), "live")
    if line.startswith("[record] comment:"):
        return Status(t("ui_recording_comment", text=line.split(":", 1)[1].strip()), "live")
    if line.startswith("[record] finishing"):
        return Status(t("ui_writing"), "live")
    if line.startswith("[record] tutorial written"):
        return Status(t("ui_writing_skill"), "live")
    if line.startswith("[record] nothing was recorded"):
        return Status(t("ui_nothing_recorded"), "warning")
    m = _WROTE.search(line)
    if m:
        return Status(t("ui_written", steps=m.group(2)), "done", Path(m.group(1)))
    if line.startswith("[question] "):
        return Status(t("ui_question", text=line[len("[question] "):]), "live")
    if line.startswith("[tutorial] step "):
        m = re.match(r"\[tutorial\] step (\d+)/(\d+)", line)
        if m:
            return Status(t("ui_step", n=m.group(1), total=m.group(2)), "live")
    if re.match(r"\[tutorial\] .+ finished", line):
        return Status(t("ui_tutorial_done"), "done")
    if line.startswith("[error] tutorial"):
        return Status(t("ui_bad_tutorial"), "error")
    if line.startswith("[error]") or line.startswith("[record] error"):
        return Status(line.split("]", 1)[-1].strip() or line, "error")
    if _CRASH.match(line):  # the last line of a traceback says what went wrong
        return Status(line, "error")
    return None
