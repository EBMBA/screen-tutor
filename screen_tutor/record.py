"""Record mode: a creator does the task once, narrating; Screen Tutor writes the playable tutorial.

While recording, every click, shortcut and typed text in the target app is noted, with a
screenshot of the screen once it settles after each action. Holding the hotkey records a
spoken note (why this step, the trick, the trap), transcribed on the Mac. When the creator
presses Ctrl+C, Claude gets, for each action, a sharp close-up around the click before and
after, the icon's name when the atlas knows it, and the notes in order; it writes the
*.tutor.md file, merging small actions into real steps and keeping the creator's voice.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .atlas import ATLAS_DIR, visible_icons
from .brain import Answer
from .capture import Capture, Display, capture_screen, display_under_mouse, frontmost_app, mouse_location
from .tutorial import parse

RECORDINGS = ATLAS_DIR.parent / "recordings"
SETTLE_SECONDS = 1.0  # wait for the screen to update before the "after" screenshot
CLOSE_UP_POINTS = (480, 300)
IMAGE_MAX = 720  # pixels, longest side of each image sent to Claude
ICON_SNAP = 14  # points: a click this close to a recognized icon is on it
LANGUAGE_NAMES = {"fr": "français", "en": "anglais (English)"}

# Key codes that matter on their own (layout-independent).
_NAMED_KEYS = {
    36: "Return", 76: "Enter", 48: "Tab", 51: "Delete", 117: "Forward Delete", 53: "Escape",
    123: "Left", 124: "Right", 125: "Down", 126: "Up", 115: "Home", 119: "End",
    116: "Page Up", 121: "Page Down", 122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5",
    97: "F6", 98: "F7", 100: "F8", 101: "F9", 109: "F10", 103: "F11", 111: "F12",
}
# NSEvent modifier flags.
_CMD, _OPT, _CTRL, _SHIFT = 1 << 20, 1 << 19, 1 << 18, 1 << 17

WRITER_PROMPT = """Tu rédiges un tutoriel jouable pour Screen Tutor, à partir de l'enregistrement d'un créateur
qui a réalisé une tâche une fois dans une app en la commentant à voix haute.

On te donne, dans l'ordre, ses actions (clics, raccourcis, textes tapés) avec un agrandissement de l'écran
autour de chaque clic avant et après, la position du clic dans l'image, le nom exact de l'icône quand il est
connu (lu dans les infobulles de l'app), et ses commentaires vocaux transcrits (des erreurs de transcription
sont possibles).

Écris le fichier .tutor.md, exactement dans ce format :

---
title: <titre court>
author: <auteur donné>
app: <app>
version: <version donnée>
level: <beginner, intermediate ou advanced>
duration: <durée estimée, ex. 5 min>
language: <code de langue>
---

# <titre>

<une ou deux phrases : ce que l'apprenant va réaliser, et ce qu'il lui faut avant de commencer>

## 1. <titre de l'étape>
Do: <l'action, en quelques mots>
Target: <le contrôle, par son nom exact dans l'app (infobulle, libellé, chemin de menu) et son raccourci>
Check: <ce que l'écran montre une fois l'étape réussie>
Tip: <seulement si le créateur a dit quelque chose d'utile ici>

Règles :
- Regroupe les micro-actions en étapes qui ont un sens pour un apprenant : une action par étape. Ignore les
  clics de navigation sans effet, les essais ratés et les erreurs que le créateur a corrigées.
- Target : jamais de coordonnées. Le nom tel que l'app l'affiche, le menu, et le raccourci s'il l'a utilisé.
- Check : déduis-le de l'image « après ».
- Tip : reprends ses commentaires avec sa voix et ses mots, sans inventer de conseil qu'il n'a pas donné.
- Titre et introduction : d'après ses commentaires et le résultat obtenu.
- Si un nom de contrôle est incertain et qu'un manuel est dans ton dossier de travail, vérifie-le avec Grep
  avant d'écrire.
- Écris tout le tutoriel en {language}, en gardant les libellés de l'interface tels qu'ils apparaissent.
- Réponds uniquement par le contenu du fichier, sans bloc de code ni commentaire autour."""


@dataclass
class Action:
    kind: str  # click, keys, text or note
    t: float  # seconds since the start
    state: int  # screenshot taken before this action
    x: float = 0.0  # click, in the display's points
    y: float = 0.0
    label: str = ""  # shortcut, typed text or spoken note


@dataclass
class Recording:
    folder: Path
    display: Display
    app: str  # process name: the atlas is keyed by it
    version: str = ""
    title: str = ""  # the app's displayed name, for the tutorial ("DaVinci Resolve")
    started: float = field(default_factory=time.monotonic)
    actions: list[Action] = field(default_factory=list)
    states: list[Capture] = field(default_factory=list)
    _typed: str = ""
    _typed_at: float = 0.0

    def _now(self) -> float:
        return round(time.monotonic() - self.started, 2)

    def _state(self) -> int:
        return max(0, len(self.states) - 1)

    def flush_text(self) -> None:
        if self._typed:
            self.actions.append(Action("text", self._typed_at, self._state(), label=self._typed))
            self._typed = ""

    def click(self, x: float, y: float) -> None:
        self.flush_text()
        self.actions.append(Action("click", self._now(), self._state(), round(x, 1), round(y, 1)))

    def key(self, label: str) -> None:
        self.flush_text()
        self.actions.append(Action("keys", self._now(), self._state(), label=label))

    def type(self, chars: str) -> None:
        if not self._typed:
            self._typed_at = self._now()
        self._typed += chars

    def backspace(self) -> None:
        if self._typed:
            self._typed = self._typed[:-1]
        else:
            self.key("Delete")

    def note(self, text: str, at: float | None = None) -> None:
        self.actions.append(Action("note", self._now() if at is None else at, self._state(), label=text))

    def save(self) -> None:
        self.flush_text()
        data = {"app": self.app, "title": self.title, "version": self.version, "display": asdict(self.display),
                "states": [s.path.name for s in self.states], "actions": [asdict(a) for a in self.actions]}
        (self.folder / "recording.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))


def key_label(chars: str, key_code: int, flags: int) -> tuple[str, str]:
    """('keys', "Option+S") for a shortcut or a named key, ('text', "a") for plain typing."""
    mods = [name for bit, name in ((_CTRL, "Ctrl"), (_OPT, "Option"), (_SHIFT, "Shift"), (_CMD, "Cmd"))
            if flags & bit]
    named = _NAMED_KEYS.get(key_code)
    if named == "Delete" and not mods:
        return "delete", ""
    if named:
        return "keys", "+".join([*mods, named])
    base = (chars or "").upper() if len(chars or "") == 1 else (chars or "")
    if mods and mods != ["Shift"]:
        return "keys", "+".join([*mods, base or f"key {key_code}"])
    return "text", chars or ""


def app_version(running_app) -> str:
    """CFBundleShortVersionString of an NSRunningApplication ("21.1.0")."""
    try:
        from Foundation import NSBundle

        info = NSBundle.bundleWithURL_(running_app.bundleURL()).infoDictionary()
        return str(info.get("CFBundleShortVersionString") or "")
    except Exception:
        return ""


def _shrink(path: Path) -> tuple[Path, float]:
    """Resizes an image so its longest side is at most IMAGE_MAX; returns it and the scale applied."""
    from .capture import _image_size

    w, h = _image_size(path)
    scale = min(1.0, IMAGE_MAX / max(w, h))
    if scale < 1.0:
        subprocess.run(["sips", "-Z", str(IMAGE_MAX), str(path)], capture_output=True, check=True)
    return path, scale


class _Raw:
    """Collects Claude's reply as it is (the tutorial keeps its line breaks)."""

    def __init__(self):
        self.text = ""

    def feed(self, text: str) -> None:
        self.text += text

    def close(self) -> Answer:
        return Answer(self.text, None)


def _image(path: Path) -> dict:
    from .brain import _image as brain_image
    return brain_image(path)


def build_message(rec: Recording, author: str, language: str) -> list:
    """The recording as one message for the writer: text and close-ups, in order."""
    folder = rec.folder / "closeups"
    folder.mkdir(exist_ok=True)
    icons_by_state: dict[int, list] = {}

    def icons(i: int) -> list:
        if i not in icons_by_state:
            s = rec.states[i]
            try:
                icons_by_state[i] = visible_icons(rec.app, s.full_path, s.points_width)
            except Exception:
                icons_by_state[i] = []
        return icons_by_state[i]

    w, h = rec.display.width, rec.display.height
    content: list = [{"type": "text", "text": (
        f"[Enregistrement] App : {rec.title or rec.app}" + (f" {rec.version}" if rec.version else "")
        + f". Auteur : {author}. Langue du tutoriel : {language}. Écran de {w:.0f}x{h:.0f} points. "
        f"{sum(a.kind != 'note' for a in rec.actions)} actions, {sum(a.kind == 'note' for a in rec.actions)} commentaires.\n"
        "Écran au début :")}]
    if rec.states:
        content.append(_image(_shrink(Path(shutil.copy(rec.states[0].path, folder / "start.png")))[0]))

    n = 0
    for a in rec.actions:
        if a.kind == "note":
            content.append({"type": "text", "text": f"[{a.t:.0f} s] Commentaire du créateur : « {a.label} »"})
            continue
        n += 1
        if a.kind == "text":
            content.append({"type": "text", "text": f"[{a.t:.0f} s] Action {n} : il tape « {a.label} »"})
            continue
        if a.kind == "keys":
            content.append({"type": "text", "text": f"[{a.t:.0f} s] Action {n} : raccourci {a.label}. Écran après :"})
            if a.state + 1 < len(rec.states):
                after = Path(shutil.copy(rec.states[a.state + 1].path, folder / f"{n:02d}-after.png"))
                content.append(_image(_shrink(after)[0]))
            continue
        # A click: close-ups before and after, the click's place in the "before" one, the icon's name.
        before_state = rec.states[a.state]
        crop = before_state.crop(a.x, a.y, *CLOSE_UP_POINTS, folder / f"{n:02d}-before.png")
        path, scale = _shrink(crop.path)
        px = round((a.x - crop.left) * crop.pixels_per_point * scale)
        py = round((a.y - crop.top) * crop.pixels_per_point * scale)
        known = min(icons(a.state), default=None, key=lambda i: abs(i.x - a.x) + abs(i.y - a.y))
        name = ""
        if known and abs(known.x - a.x) <= ICON_SNAP and abs(known.y - a.y) <= ICON_SNAP:
            name = f" sur l'icône « {known.name} »"
        content.append({"type": "text", "text": (
            f"[{a.t:.0f} s] Action {n} : clic{name}, en ({px}, {py}) dans l'image avant "
            f"(position à l'écran : {a.x:.0f}, {a.y:.0f} points). Avant :")})
        content.append(_image(path))
        if a.state + 1 < len(rec.states):
            after = rec.states[a.state + 1].crop(a.x, a.y, *CLOSE_UP_POINTS, folder / f"{n:02d}-after.png")
            content.append({"type": "text", "text": "Après :"})
            content.append(_image(_shrink(after.path)[0]))
    if len(rec.states) > 1:
        content.append({"type": "text", "text": "Écran à la fin :"})
        content.append(_image(_shrink(Path(shutil.copy(rec.states[-1].path, folder / "end.png")))[0]))
    content.append({"type": "text", "text": "Écris maintenant le fichier .tutor.md."})
    return content


def clean_reply(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```[a-z]*\n(.*?)\n```", text, re.DOTALL)  # a code block, even after a sentence
    if fence:
        text = fence.group(1).strip()
    start = text.find("---")
    return (text[start:] if start > 0 else text).strip() + "\n"


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "tutorial"


SKILL_REQUEST = """Maintenant, à partir du même enregistrement, écris un skill Claude (un fichier SKILL.md) qui apprend
à un agent capable de piloter cette app (par exemple par l'usage de l'ordinateur) à réaliser lui-même cette tâche.
Format exact :

---
name: <identifiant en minuscules et tirets, 64 caractères au plus>
description: <ce que fait le skill et quand l'utiliser, en une ou deux phrases>
---

# <titre>

## When to use
<quand ce skill s'applique>

## Before you start
<prérequis et état de départ de l'app>

## Steps
1. <action> : <contrôle exact (nom affiché, chemin de menu, raccourci)>. {verify} <résultat attendu avant de continuer>.

## Pitfalls
<pièges, d'après les commentaires du créateur et les erreurs visibles dans l'enregistrement>

## Done when
<l'état final qui prouve que la tâche est réussie>

Règles : jamais de coordonnées d'écran ; préfère les raccourcis et les chemins de menu, plus robustes que les clics ;
précise la version de l'app ; écris en {language}, titres de section compris ; n'invente rien que l'enregistrement
ne montre pas. Réponds uniquement par le contenu du fichier, sans bloc de code ni commentaire autour."""


def write_documents(rec: Recording, model: str | None, language: str, author: str,
                    skill: bool = True) -> tuple[str, str | None]:
    """The playable tutorial, then (same session, images sent once) the Claude skill."""
    from .brain import ClaudeSessionBrain
    from .manuals import CACHE

    lang = LANGUAGE_NAMES.get(language, language)
    writer = ClaudeSessionBrain(model=model, timeout=600, max_turns=5, manuals=CACHE if CACHE.exists() else None,
                                system_prompt=WRITER_PROMPT.replace("{language}", lang))
    content = build_message(rec, author, language)
    on_tool = lambda name: print(f"[record] Claude checks the manual ({name})", flush=True)  # noqa: E731
    with writer._lock:
        writer._ensure_process()
        if writer._proc is None:
            raise RuntimeError("Claude could not start (run `claude` once to check you are signed in)")
        tutorial = clean_reply(writer._send(content, _Raw(), on_tool=on_tool).text)
        skill_text = None
        if skill:
            print("[record] tutorial written; Claude is writing the skill…", flush=True)
            verify = "Vérifie :" if language == "fr" else "Check:"
            request = [{"type": "text", "text": SKILL_REQUEST.replace("{language}", lang).replace("{verify}", verify)}]
            skill_text = normalize_skill(clean_reply(writer._send(request, _Raw(), on_tool=on_tool).text))
    writer._stop_process()
    return tutorial, skill_text


SKILL_MARK = "===SKILL==="


def write_documents_cloud(rec: Recording, client, model: str | None, language: str, author: str,
                          skill: bool = True) -> tuple[str, str | None]:
    """Same documents, written by Screen Tutor Cloud in a single request.

    The service starts a fresh Claude per request and keeps only the last message's images, so the
    tutorial and the skill are asked for together, separated by a marker line.
    """
    from .cloud import openai_content

    lang = LANGUAGE_NAMES.get(language, language)
    content = build_message(rec, author, language)
    if skill:
        verify = "Vérifie :" if language == "fr" else "Check:"
        content[-1] = {"type": "text", "text": (
            "Écris maintenant le fichier .tutor.md. Puis, sur une ligne seule, écris exactement "
            f"{SKILL_MARK} et, à la suite, le fichier SKILL.md décrit ci-dessous. Rien d'autre autour des deux "
            "fichiers.\n\n" + SKILL_REQUEST.replace("{language}", lang).replace("{verify}", verify))}
    messages = [{"role": "system", "content": WRITER_PROMPT.replace("{language}", lang)},
                {"role": "user", "content": openai_content(content)}]
    reply = "".join(client.ask(messages, model, "write"))
    tutorial_part, _, skill_part = reply.partition(SKILL_MARK)
    skill_text = normalize_skill(clean_reply(skill_part)) if skill and skill_part.strip() else None
    return clean_reply(tutorial_part), skill_text


def skill_name(text: str) -> str:
    m = re.search(r"^name:\s*(.+)$", text, re.MULTILINE)
    return slug(m.group(1).strip().strip("\"'")) if m else ""


def normalize_skill(text: str, fallback: str = "recorded-task") -> str:
    """Makes sure the skill has a header with a valid name (lowercase and hyphens, 64 characters at most)."""
    if not text.startswith("---"):
        text = f"---\nname: {fallback}\ndescription: {fallback.replace('-', ' ')}\n---\n\n{text}"
    name = skill_name(text) or fallback
    if re.search(r"^name:.*$", text, re.MULTILINE):
        text = re.sub(r"^name:.*$", f"name: {name}", text, count=1, flags=re.MULTILINE)
    else:
        text = text.replace("---\n", f"---\nname: {name}\n", 1)
    return text


def record_main(args) -> None:
    """--record: capture a demonstration, then write the tutorial."""
    from AppKit import (
        NSApplication,
        NSApplicationActivationPolicyAccessory,
        NSEvent,
        NSEventMaskKeyDown,
        NSEventMaskLeftMouseDown,
        NSEventTypeLeftMouseDown,
        NSWorkspace,
    )
    from PyObjCTools import AppHelper

    from .audio import Recorder, has_speech, write_wav
    from .hotkey import accessibility_trusted, register_hotkey
    from .stt import make_transcriber

    NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    transcriber = make_transcriber(args.stt, args.language) if args.stt != "none" else None
    stt_thread = ThreadPoolExecutor(max_workers=1)
    audio_thread = ThreadPoolExecutor(max_workers=1)
    shots = ThreadPoolExecutor(max_workers=1)
    mic = Recorder(args.mic)
    if transcriber:
        stt_thread.submit(transcriber.warm_up)
    if not accessibility_trusted():
        print("[warning] Recording needs the Accessibility permission for this terminal "
              "(System Settings > Privacy & Security > Accessibility).")

    for n in range(5, 0, -1):
        print(f"Switch to the app to record; starting in {n} s…", flush=True)
        time.sleep(1)
    target = NSWorkspace.sharedWorkspace().frontmostApplication()
    pid = target.processIdentifier()
    display = display_under_mouse()
    app = frontmost_app()
    folder = RECORDINGS / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    folder.mkdir(parents=True)
    rec = Recording(folder, display, app, app_version(target), str(target.localizedName() or app))
    lock = threading.Lock()
    pending = {"gen": 0}

    def shoot() -> None:
        cap = capture_screen(folder / f"state-{len(rec.states):03d}.png", display)
        with lock:
            rec.states.append(cap)

    shots.submit(shoot).result()
    key = args.hotkey.replace("_", " ").title()
    print(f"[record] recording {rec.title} {rec.version} on screen {display.name}. Do the task; hold {key} to "
          f"comment a step out loud. Press Ctrl+C here when you are done.", flush=True)

    def settle(gen: int) -> None:
        if gen == pending["gen"]:
            shots.submit(shoot)

    def schedule() -> None:
        pending["gen"] += 1
        AppHelper.callLater(SETTLE_SECONDS, settle, pending["gen"])

    def on_event(event) -> None:
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is None or front.processIdentifier() != pid:
            return  # only the app being recorded
        with lock:
            if event.type() == NSEventTypeLeftMouseDown:
                x, y = mouse_location()
                if not display.contains(x, y):
                    return
                rec.click(x - display.left, y - display.top)
                print(f"[record] click ({x - display.left:.0f}, {y - display.top:.0f})", flush=True)
            else:
                if event.isARepeat():
                    return
                kind, label = key_label(event.charactersIgnoringModifiers(), event.keyCode(),
                                        int(event.modifierFlags()))
                if kind == "delete":
                    rec.backspace()
                elif kind == "keys":
                    rec.key(label)
                    print(f"[record] shortcut {label}", flush=True)
                elif label:
                    rec.type(label)
        schedule()

    NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSEventMaskLeftMouseDown | NSEventMaskKeyDown, on_event)

    narration = {"on": False, "at": 0.0, "mic": None}

    def note_done(samples) -> None:
        if not transcriber or len(samples) < 0.4 * 16000 or not has_speech(samples):
            print("[record] (no comment heard)", flush=True)
            return
        wav = write_wav(samples, folder / f"note-{time.monotonic():.0f}.wav")
        text = stt_thread.submit(transcriber.transcribe, wav, app).result()
        if text:
            with lock:
                rec.note(text, narration["at"])
            print(f"[record] comment: {text}", flush=True)

    def on_press() -> None:
        if narration["on"] or not transcriber:
            return
        narration.update(on=True, at=round(time.monotonic() - rec.started, 2))
        narration["mic"] = audio_thread.submit(mic.start)
        subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"])

    def on_release() -> None:
        if not narration["on"]:
            return
        narration["on"] = False
        subprocess.Popen(["afplay", "/System/Library/Sounds/Pop.aiff"])

        def finish() -> None:
            try:
                narration["mic"].result()
            except Exception as exc:
                print(f"[record] microphone: {exc}")
                return
            samples = mic.stop()
            threading.Thread(target=note_done, args=(samples,), daemon=True).start()

        audio_thread.submit(finish)

    def on_cancel() -> None:
        if narration["on"]:
            narration["on"] = False
            audio_thread.submit(lambda: mic.stop())

    register_hotkey(args.hotkey, on_press, on_release, on_cancel)

    def finish() -> None:
        """After Ctrl+C: the tutorial is written while the AppKit loop keeps running, then the process ends."""
        try:
            print("\n[record] finishing…", flush=True)
            shots.shutdown(wait=True)
            stt_thread.shutdown(wait=True)
            with lock:
                rec.save()
            steps = sum(a.kind != "note" for a in rec.actions)
            if not steps:
                print("[record] nothing was recorded.")
                return
            author = args.author or "Your Name"
            print(f"[record] {steps} actions, {sum(a.kind == 'note' for a in rec.actions)} comments; "
                  f"Claude is writing the tutorial (about a minute)…", flush=True)
            client = None
            if getattr(args, "brain", "claude") == "cloud":
                from .cloud import signed_in_client
                client = signed_in_client(args.language, timeout=600)
                text, skill = write_documents_cloud(rec, client, args.model, args.language, author,
                                                    skill=not args.no_skill)
            else:
                text, skill = write_documents(rec, args.model, args.language, author, skill=not args.no_skill)
            try:
                tut = parse(text)
                title, count = tut.title, len(tut.steps)
            except ValueError as exc:
                print(f"[record] warning: the tutorial does not parse ({exc}); saved as is.")
                title, count = "tutorial", 0
            out = Path(args.record) if args.record else Path.cwd()
            published = None
            if client is not None:
                from .cloud import CloudError
                try:
                    published = client.publish(text, slug(title))
                    print(f"[record] published to the team library as {published}", flush=True)
                except CloudError as exc:
                    print(f"[record] warning: not published to the team library ({exc}); kept on this Mac.",
                          flush=True)
            if published and getattr(args, "team", None):
                Path(args.team).mkdir(parents=True, exist_ok=True)
                out = Path(args.team) / published
            elif out.is_dir():
                from .library import free_path
                out = free_path(out, slug(title))
            out.write_text(text)
            (folder / "tutorial.tutor.md").write_text(text)
            for state in rec.states:  # full-resolution screenshots are only needed for the close-ups
                state.full_path.unlink(missing_ok=True)
            print(f"[record] wrote the tutorial {out} ({count} steps)")
            if skill:
                name = skill_name(skill) or slug(title)
                skill_dir = (Path(args.skills) if getattr(args, "skills", None) else out.parent) / name
                skill_dir.mkdir(parents=True, exist_ok=True)
                (skill_dir / "SKILL.md").write_text(skill)
                (folder / "skill").mkdir(exist_ok=True)
                (folder / "skill" / "SKILL.md").write_text(skill)
                print(f"[record] wrote the skill {skill_dir / 'SKILL.md'} "
                      f"(to use it with Claude Code, copy the folder into ~/.claude/skills/)")
            print(f"[record] recording kept in {folder}")
            print(f"[record] play the tutorial: screen-tutor --tutorial \"{out}\"", flush=True)
        except Exception as exc:
            print(f"[record] error: {exc}", flush=True)
        finally:
            os._exit(0)  # MLX and the microphone process would otherwise hold the exit

    stop = {"asked": False}

    def on_sigint(*_) -> None:
        if stop["asked"]:
            os._exit(1)  # a second Ctrl+C gives up
        stop["asked"] = True
        threading.Thread(target=finish, daemon=True).start()

    signal.signal(signal.SIGINT, on_sigint)

    def heartbeat() -> None:
        # Python only runs signal handlers when it gets control back from the AppKit loop.
        AppHelper.callLater(0.5, heartbeat)

    heartbeat()
    AppHelper.runEventLoop()
