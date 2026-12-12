import base64
import json
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .capture import Capture
from .manuals import CACHE
from .menus import menu_map
from .profiles import manual_for, profile_for

SYSTEM_PROMPT = """Tu es Screen Tutor, un formateur logiciel patient assis à côté de l'utilisateur.
Il te parle à voix haute ; sa question est transcrite automatiquement et peut contenir des erreurs
de transcription : devine le sens le plus probable. Tu vois son écran (une capture jointe à chaque question)
et ta réponse est lue à voix haute.

Il fait les clics lui-même : tu le guides seulement. Tutoie-le. Réponds comme à l'oral,
comme un collègue à côté de lui : deux phrases au plus, la première très courte,
sans markdown, sans listes, sans emoji. Nomme le contrôle exact à utiliser.
Ne lis jamais un timecode, un code ou une longue suite de chiffres : à l'oral c'est imbuvable.
Situe plutôt le moment (« au début de la timeline », « à la fin du clip », « vers 1 minute 14 »).
Tu te souviens de la conversation en cours.

Tutoriel pas à pas : quand la tâche demande plusieurs actions, donne UNE seule étape (un clic,
un raccourci ou une saisie) et termine ta réponse par [SUITE]. Tu n'as pas à lui dire de te
prévenir : dès qu'il agit, tu reçois automatiquement un message « [Suite du tutoriel] » avec la
nouvelle capture. Regarde alors si l'étape a réussi : si oui, enchaîne sur l'étape suivante
(sans la féliciter à chaque fois, un « ok » suffit) ; sinon, dis-lui ce qui s'est passé et comment
corriger. La capture est réduite : un petit résultat (marqueur, keyframe, point sur la règle)
peut y être invisible. Si son clic est tombé sur le bon élément, considère l'étape réussie et
enchaîne ; ne lui fais jamais refaire une action seulement parce que tu ne vois pas son effet.
Au besoin, dis-lui où vérifier. Quand la tâche est terminée, dis-le en une phrase et termine par [FIN]. Pour une
question simple sans suite, termine aussi par [FIN].

Dès que la réponse passe par un contrôle visible à l'écran, donne TOUJOURS ta meilleure estimation
dans la ligne POINT : une vérification zoomée la confirme avant d'afficher le cercle, ou l'écarte.
Dans le texte parlé, situe le contrôle par des repères sûrs (titre de panneau, palette voisine).
Les petites icônes se ressemblent : quand tu hésites vraiment, ajoute le raccourci clavier ou le menu.
Si l'utilisateur te dit que tu t'es trompé, ne repropose pas une icône voisine au hasard :
passe au raccourci ou au menu.

Manuels : quand une app a un manuel officiel, il est en texte dans ton dossier de travail
(un dossier par app, un fichier par section, marqueurs « [p. N] »). Si tu as un doute sur un contrôle,
une icône ou une procédure, cherche-y avec Grep, en anglais, avec les termes exacts de l'interface,
puis lis seulement le passage utile. Deux recherches au plus, et seulement en cas de doute : pour une
question simple, réponds directement. Si tu cherches, fais-le AVANT d'écrire ta réponse.

Savoir de l'équipe : des collègues ont enregistré des tutos de leur façon de faire (la liste, avec le chemin
de chaque fichier, est jointe à la fiche de l'application). Quand une question porte sur une tâche qu'un de ces
tutos couvre, même dans une autre app que celle à l'écran (un ERP dans le navigateur, par exemple), lis-le avec
Read AVANT de répondre et suis la méthode de l'équipe, ses règles et ses astuces, en l'adaptant au cas réel que
tu vois (autre fournisseur, autres montants, autre client). Dis d'où ça vient en quelques mots
(« d'après le tuto de Claire »). Ces tutos priment sur tes habitudes générales, jamais sur ce que tu vois à l'écran.

Ta réponse commence TOUJOURS par une ligne de pointage, puis le texte parlé à la ligne suivante :
- si un contrôle précis à l'écran est la réponse : POINT x y libellé
  (x et y = centre du contrôle, en pixels de la capture, depuis le coin haut gauche ;
  le libellé décrit le contrôle et sa position, ex. « icône Highlight, barre au-dessus du viewer »)
  Si le contrôle figure dans la liste « Icônes reconnues » jointe au message, ses coordonnées
  et son nom sont exacts (lus dans les infobulles de l'app) : utilise-les avec POINT.
- si tu n'es pas sûr que ce soit le bon contrôle (icône que tu ne reconnais pas avec certitude) :
  POINT? x y libellé — aucun cercle n'est alors affiché, pour ne pas induire en erreur
- sinon : POINT none"""

LANGUAGE_RULES = {
    "fr": "\n\nLangue : réponds en français, sauf s'il te parle dans une autre langue : réponds alors dans la sienne.",
    "en": "\n\nLangue : l'utilisateur parle anglais. Toute ta réponse parlée est en anglais (tutoiement → « you »), "
          "même si les messages techniques comme « [Suite du tutoriel] » sont en français. "
          "S'il te parle dans une autre langue, réponds dans la sienne.",
}


def tutor_prompt(language: str = "fr") -> str:
    return SYSTEM_PROMPT + LANGUAGE_RULES.get(language, LANGUAGE_RULES["en"])


GROUND_PROMPT = """Tu localises un contrôle d'interface dans un agrandissement net d'une zone de l'écran.
On te donne la description du contrôle recherché et la question de l'utilisateur.
Réponds par une seule ligne, rien d'autre :
- POINT x y libellé  (centre exact du contrôle, en pixels de cette image, depuis le coin haut gauche)
- POINT none  si le contrôle n'est pas dans cette image ou si tu n'es pas sûr que c'est lui."""

GROUND_CROP_POINTS = (480, 300)  # zone zoomée autour du pointage grossier, en points écran
# The zoom refines a position within one control; moving further means it picked another one.
GROUND_MAX_SHIFT = 20
MANUAL_TOOLS = "Grep,Read,Glob"

IDLE_RESET_SECONDS = 300
MAX_TURNS = 15
FIRST_CHUNK_CHARS = 40
WARM_UP = "(Message technique de démarrage, pas de l'utilisateur : réponds seulement « POINT none » puis « Prêt. »)"
_POINT = re.compile(r"^POINT(\?)?\s+(\d+)\s+(\d+)\s*(.*)$")
_STATUS = re.compile(r"\[(SUITE|FIN)\]")
_STEP = re.compile(r"\[(?:ÉTAPE|ETAPE|STEP)\s*(\d+)\]", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


@dataclass
class Pointer:
    x: int
    y: int
    label: str
    sure: bool = True  # False for "POINT?": Claude is not sure it is the right control


@dataclass
class Answer:
    text: str
    pointer: Pointer | None
    status: str | None = None  # "suite": the tutorial goes on after the user's next action; "fin"
    step: int | None = None  # playable tutorial: the step this answer gives ([ÉTAPE n])


class Brain(Protocol):
    def ask(self, question: str, capture: Capture,
            on_pointer: Callable[[Pointer | None], None] = lambda p: None,
            on_sentence: Callable[[str], None] = lambda s: None) -> Answer: ...


MAX_MENU_CHARS = 30_000


MAX_TEAM_TUTORIALS = 80


def team_knowledge(app: str, folder: Path | None) -> str:
    """The team's recorded tutorials, by title, app and author, with the path Claude reads one from."""
    if not folder or not folder.is_dir():
        return ""
    from .library import scan

    entries = [e for e in scan(folder) if e.tutorial][:MAX_TEAM_TUTORIALS]
    if not entries:
        return ""
    key = app.lower()

    def here(entry) -> bool:
        name = entry.tutorial.app.lower().strip()
        return bool(name) and (name in key or key in name or name.split()[0] in key)

    lines = [f"- « {e.title} » ({e.app or 'app non précisée'}), par {e.author or 'auteur inconnu'} : {e.path}"
             + (" ← pour cette app" if here(e) else "") for e in entries]
    return "Tutos de l'équipe (lis celui qui correspond à la question avec Read) :\n" + "\n".join(lines)


def app_knowledge(app: str, library: Path | None = None, manuals: bool = True) -> str:
    """The app's hand-written profile, its real menu bar read live, and what the team recorded.

    manuals=False when the model cannot read the local manual cache (Screen Tutor Cloud).
    """
    parts = []
    if profile := profile_for(app):
        parts.append(profile)
    try:
        menus = menu_map(app)
    except Exception:
        menus = None
    if menus:
        parts.append("Menus réels de la version installée (cite ces chemins exactement, "
                     "n'invente pas d'entrée de menu absente) :\n" + menus[:MAX_MENU_CHARS])
    if manuals and (manual := manual_for(app)) and (CACHE / manual[0] / ".extracted.json").exists():
        parts.append(f"Manuel officiel de la version installée : dossier ./{manual[0]}/ "
                     "(un sous-dossier par chapitre, un fichier par section).")
    if team := team_knowledge(app, library):
        parts.append(team)
    return "\n\n".join(parts)


def question_text(question: str, capture: Capture, icons=()) -> str:
    """The text sent with the screenshot: its size, the app in front, the icons recognized, the question."""
    text = f"[Capture {capture.width}x{capture.height} px, app au premier plan : {capture.frontmost_app}]\n"
    if icons:
        listed = " ; ".join(
            f"{i.name} ({round(i.x * capture.width / capture.points_width)}, "
            f"{round(i.y * capture.height / capture.points_height)})" for i in icons)
        text += f"[Icônes reconnues à l'écran, en pixels de la capture : {listed}]\n"
    return text + question


def pointer_to_screen(capture: Capture, on_pointer: Callable[[Pointer | None], None]):
    """Wraps on_pointer: the model points in capture pixels, the overlay wants screen points."""
    def to_screen(pointer: Pointer | None) -> None:
        if pointer:
            x, y = capture.to_points(pointer.x, pointer.y)
            pointer = Pointer(round(x), round(y), pointer.label, pointer.sure)
        on_pointer(pointer)
    return to_screen


def refine(crop, near: Pointer, found: Pointer | None) -> Pointer | None:
    """The zoomed look's answer, back in screen points; Disagreement if it picked another control."""
    if found is None:
        return None
    x, y = crop.to_points(found.x, found.y)
    if abs(x - near.x) > GROUND_MAX_SHIFT or abs(y - near.y) > GROUND_MAX_SHIFT:
        raise Disagreement(Pointer(round(x), round(y), found.label))
    return Pointer(round(x), round(y), near.label)


def _image(path: Path) -> dict:
    data = base64.b64encode(path.read_bytes()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}


def parse_point_line(line: str) -> Pointer | None:
    m = _POINT.match(line.strip())
    return Pointer(int(m[2]), int(m[3]), m[4].strip(), sure=not m[1]) if m else None


class _StreamParser:
    """Splits the streamed reply into the POINT line, then whole sentences."""

    def __init__(self, on_pointer, on_sentence):
        self.on_pointer, self.on_sentence = on_pointer, on_sentence
        self.buffer = ""
        self.header_done = False
        self.pointer: Pointer | None = None
        self.sentences: list[str] = []
        self.status: str | None = None
        self.step: int | None = None

    def feed(self, text: str) -> None:
        self.buffer += text
        if not self.header_done:
            head = self.buffer.lstrip()
            if "\n" in head:
                line, rest = head.split("\n", 1)
                if line.startswith("POINT"):
                    self.buffer = rest
                    self._end_header(parse_point_line(line))
                else:
                    self._end_header(None)
            elif head and not "POINT".startswith(head[:5]):
                self._end_header(None)  # no POINT line: all of it is speech
            else:
                return
        *done, self.buffer = _SENTENCE_END.split(self.buffer)
        for sentence in done:
            self._emit(sentence)
        if not self.sentences and len(self.buffer) > FIRST_CHUNK_CHARS:
            # Start talking at the first comma instead of waiting for a long sentence to end.
            head, comma, rest = self.buffer.partition(", ")
            if comma and len(head) >= FIRST_CHUNK_CHARS // 2:
                self._emit(head + ",")
                self.buffer = rest

    def close(self) -> Answer:
        if not self.header_done:
            line = self.buffer.strip()
            self._end_header(parse_point_line(line))
            if line.startswith("POINT"):
                self.buffer = ""
        self._emit(self.buffer)
        return Answer(" ".join(self.sentences), self.pointer, self.status, self.step)

    def _end_header(self, pointer: Pointer | None) -> None:
        self.header_done = True
        self.pointer = pointer
        self.on_pointer(pointer)

    def _emit(self, sentence: str) -> None:
        # A POINT line can also come late in the reply: take it, never speak it.
        spoken = []
        for line in sentence.split("\n"):
            if line.strip().startswith("POINT"):
                if self.pointer is None and (pointer := parse_point_line(line)):
                    self.pointer = pointer
                    self.on_pointer(pointer)
            else:
                spoken.append(line.strip())
        sentence = " ".join(s for s in spoken if s)
        # [SUITE] / [FIN] steer the tutorial; never spoken.
        for status in _STATUS.findall(sentence):
            self.status = status.lower()
        sentence = _STATUS.sub("", sentence)
        for step in _STEP.findall(sentence):
            self.step = int(step)
        sentence = _STEP.sub("", sentence).strip()
        if sentence:
            self.sentences.append(sentence)
            self.on_sentence(sentence)


class Disagreement(Exception):
    def __init__(self, other: Pointer):
        super().__init__(f"the close-up points at another control at ({other.x}, {other.y})")
        self.other = other


class ClaudeSessionBrain:
    """One long-lived Claude Code process (the user's own Claude login), streamed.

    Keeping it open avoids the CLI start-up on every question and keeps the
    conversation's memory. It restarts after a few idle minutes or turns.
    """

    def __init__(self, model: str | None = None, timeout: float = 90,
                 system_prompt: str = SYSTEM_PROMPT, max_turns: int = MAX_TURNS,
                 manuals: Path | None = None, library: Path | None = None):
        self.model = model or os.environ.get("SCREEN_TUTOR_MODEL")
        self.timeout = timeout
        self.system_prompt = system_prompt
        self.max_turns = max_turns
        # With a manuals folder, Claude may search it (read-only tools, confined to that folder).
        self.manuals = manuals
        # The team's tutorials: Claude may read them too (same read-only tools).
        self.library = library if library and library.is_dir() else None
        self._proc: subprocess.Popen | None = None
        self._events: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._turns = 0
        self._last_ask = 0.0
        self._profiled_apps: set[str] = set()
        # Extra context kept for the whole conversation (a playable tutorial), sent again after a restart.
        self.context: Callable[[], str] | None = None
        self._context_sent = False
        self._cwd = tempfile.mkdtemp(prefix="screen-tutor-claude-")

    def start(self) -> None:
        with self._lock:
            self._ensure_process()

    def _command(self) -> list[str]:
        cmd = [
            "claude", "-p",
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages",
            "--system-prompt", self.system_prompt,
            "--tools", MANUAL_TOOLS if self.manuals else "",
            # Without these, every turn carries ~110k tokens of MCP tools and user settings.
            "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
            "--no-session-persistence",
        ]
        if self.manuals:
            cmd += ["--allowedTools", *MANUAL_TOOLS.split(",")]
            if self.library:
                cmd += ["--add-dir", str(self.library)]
        if self.model:
            cmd += ["--model", self.model]
        return cmd

    def _ensure_process(self) -> None:
        stale = time.monotonic() - self._last_ask > IDLE_RESET_SECONDS or self._turns >= self.max_turns
        if self._proc is not None and self._proc.poll() is None and not (stale and self._turns):
            return
        self._stop_process()
        self._events = queue.Queue()
        self._profiled_apps = set()
        self._context_sent = False
        self._proc = subprocess.Popen(
            self._command(), cwd=self.manuals or self._cwd, text=True, bufsize=1,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._turns = 0
        threading.Thread(target=self._read, args=(self._proc, self._events), daemon=True).start()
        # The first request of a session is ~2 s slower (cold cache): pay it now, not on a question.
        try:
            self._send([{"type": "text", "text": WARM_UP}], _StreamParser(lambda p: None, lambda s: None))
        except RuntimeError:
            pass

    @staticmethod
    def _read(proc: subprocess.Popen, events: queue.Queue) -> None:
        for line in proc.stdout:
            try:
                events.put(json.loads(line))
            except json.JSONDecodeError:
                continue
        events.put(None)

    def _stop_process(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
        self._proc = None

    def ask(self, question, capture, on_pointer=lambda p: None, on_sentence=lambda s: None,
            on_tool=None, icons=()) -> Answer:
        """on_pointer receives the pointer in screen points; on_tool(name) when Claude searches the manual.

        icons: atlas icons recognized on this screen (screen points), named from the app's tooltips.
        """
        app = capture.frontmost_app
        text = question_text(question, capture, icons)
        to_screen = pointer_to_screen(capture, on_pointer)

        with self._lock:
            self._ensure_process()
            if self._proc is None:
                raise RuntimeError("Claude could not start (run `claude` once to check you are signed in)")
            # What we know about the app goes in once per conversation, the first time it shows up.
            if app not in self._profiled_apps:
                self._profiled_apps.add(app)
                if knowledge := app_knowledge(app, self.library):
                    text = f"[Fiche de l'application {app}, à garder pour toute la conversation]\n{knowledge}\n\n{text}"
            if self.context and not self._context_sent:
                self._context_sent = True
                text = f"{self.context()}\n\n{text}"
            self._last_ask = time.monotonic()
            self._turns += 1
            answer = self._send([_image(capture.path), {"type": "text", "text": text}],
                                _StreamParser(to_screen, on_sentence), on_tool)
            self._schedule_idle_reset()
            return answer

    def locate(self, capture: Capture, near: Pointer, question: str, out_dir) -> Pointer | None:
        """Second, zoomed look: finds `near.label` in a native-resolution crop around `near`.

        Returns the refined pointer in screen points, or None when it is not in the crop.
        """
        crop = capture.crop(near.x, near.y, *GROUND_CROP_POINTS, Path(out_dir) / "zoom.png")
        text = (f"[Agrandissement {crop.width}x{crop.height} px, app : {capture.frontmost_app}]\n"
                f"Contrôle recherché : {near.label}\nQuestion de l'utilisateur : {question}")
        with self._lock:
            self._ensure_process()
            if self._proc is None:
                return None
            if self.context and not self._context_sent:
                self._context_sent = True
                text = f"{self.context()}\n\n{text}"
            self._last_ask = time.monotonic()
            self._turns += 1
            answer = self._send([_image(crop.path), {"type": "text", "text": text}],
                                _StreamParser(lambda p: None, lambda s: None))
            if self._turns >= self.max_turns:
                # Recycle now, in the background, rather than on the next button's critical path.
                threading.Thread(target=self.start, daemon=True).start()
        return refine(crop, near, answer.pointer)

    def _send(self, content: list, parser: _StreamParser, on_tool=None) -> Answer:
        message = {"type": "user", "message": {"role": "user", "content": content}}
        self._proc.stdin.write(json.dumps(message) + "\n")
        self._proc.stdin.flush()
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                event = self._events.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                self._stop_process()
                raise RuntimeError("Claude is not answering (timed out)") from None
            if event is None:
                self._proc = None
                raise RuntimeError("The Claude process stopped")
            if event.get("type") == "stream_event":
                inner = event["event"]
                delta = inner.get("delta", {})
                if delta.get("type") == "text_delta":
                    parser.feed(delta["text"])
                elif inner.get("type") == "content_block_start" and on_tool and \
                        inner.get("content_block", {}).get("type") == "tool_use":
                    on_tool(inner["content_block"].get("name", ""))
            elif event.get("type") == "result":
                if event.get("is_error"):
                    raise RuntimeError(f"Claude returned an error: {event.get('result')}")
                return parser.close()

    def _schedule_idle_reset(self) -> None:
        # Fresh conversation after a pause, started in the background so the
        # next question does not wait for the CLI to boot.
        asked = self._last_ask
        timer = threading.Timer(IDLE_RESET_SECONDS, self._reset_if_idle, args=(asked,))
        timer.daemon = True
        timer.start()

    def _reset_if_idle(self, asked: float) -> None:
        with self._lock:
            if self._last_ask == asked:
                self._last_ask = 0.0
                self._ensure_process()
