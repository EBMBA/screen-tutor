"""Playable tutorials: a creator's step-by-step tutorial that Screen Tutor guides you through.

A tutorial is a Markdown file (`*.tutor.md`): a small header, an introduction, then one
`## ` section per step with `Do:`, `Target:`, `Check:` and `Tip:` lines. It is only text:
it tells Screen Tutor what to show, it can never click or run anything.

    ---
    title: Soft glow on highlights
    author: Jane Doe
    app: DaVinci Resolve
    version: 21.1
    ---
    A short introduction.

    ## 1. Open the Color page
    Do: Switch to the Color page.
    Target: Color, in the page bar at the bottom (Shift+6)
    Check: The Node Editor shows at the top right.
    Tip: Every grade lives here.
"""

import re
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

MAX_BYTES = 256_000  # a tutorial is a few kilobytes; refuse anything that is clearly not one
FIELDS = {"do": "do", "target": "target", "check": "check", "tip": "tip"}
_STEP_HEADING = re.compile(r"^##\s+(?:(?:step\s*)?\d+\s*[.):-]?\s*)?(.+?)\s*$", re.IGNORECASE)
_FIELD = re.compile(r"^\s*[-*]?\s*\**(do|target|check|tip)\**\s*:\s*(.*)$", re.IGNORECASE)


@dataclass
class Step:
    number: int
    title: str
    do: str = ""
    target: str = ""
    check: str = ""
    tip: str = ""
    notes: str = ""


@dataclass
class Tutorial:
    title: str
    meta: dict[str, str]
    intro: str
    steps: list[Step] = field(default_factory=list)

    @property
    def author(self) -> str:
        return self.meta.get("author", "")

    @property
    def app(self) -> str:
        return self.meta.get("app", "")


def parse(text: str) -> Tutorial:
    """Reads a *.tutor.md document; raises ValueError when it has no step."""
    meta: dict[str, str] = {}
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[0].strip() == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if end is None:
            raise ValueError("the header opened with --- is never closed")
        for line in lines[1:end]:
            if ":" in line and not line.lstrip().startswith("#"):
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip().strip("\"'")
        lines = lines[end + 1:]

    intro: list[str] = []
    steps: list[Step] = []
    notes: list[str] = []
    current: Step | None = None
    last_field: str | None = None
    title = meta.get("title", "")

    def close() -> None:
        if current is not None:
            current.notes = "\n".join(notes).strip()
            steps.append(current)

    for line in lines:
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            continue
        if line.startswith("# "):
            continue
        heading = _STEP_HEADING.match(line)
        if heading and line.startswith("## "):
            close()
            current, notes, last_field = Step(len(steps) + 1, heading.group(1)), [], None
            continue
        if current is None:
            intro.append(line)
            continue
        m = _FIELD.match(line)
        if m:
            last_field = FIELDS[m.group(1).lower()]
            setattr(current, last_field, m.group(2).strip())
        elif line.strip() and last_field and line.startswith((" ", "\t")):
            setattr(current, last_field, f"{getattr(current, last_field)} {line.strip()}")
        else:
            last_field = None if not line.strip() else last_field
            notes.append(line)
    close()

    if not steps:
        raise ValueError("no step found: each step starts with a '## ' heading")
    for step in steps:
        if not step.do:
            step.do = step.title
    return Tutorial(title or "Untitled tutorial", meta, "\n".join(intro).strip(), steps)


def load(source: str) -> Tutorial:
    """A tutorial from a file path or an http(s) URL (a raw GitHub link, for instance)."""
    if re.match(r"^https?://", source):
        request = urllib.request.Request(source, headers={"User-Agent": "screen-tutor"})
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read(MAX_BYTES + 1)
    else:
        data = Path(source).expanduser().read_bytes()
    if len(data) > MAX_BYTES:
        raise ValueError(f"tutorial too large (over {MAX_BYTES // 1000} kB)")
    return parse(data.decode("utf-8"))


START = "[Début du tutoriel] Présente le tutoriel en une phrase (son titre et son auteur), puis donne l'étape 1."


def context(tutorial: Tutorial, current: int) -> str:
    """What Claude keeps in mind for the whole tutorial (sent again if its session restarts)."""
    by = f" par {tutorial.author}" if tutorial.author else ""
    app = " ".join(v for v in (tutorial.app, tutorial.meta.get("version", "")) if v)
    lines = [f"[Tutoriel du créateur à suivre : « {tutorial.title} »{by}" + (f", pour {app}" if app else "") + "]"]
    if tutorial.intro:
        lines.append(f"Présentation : {tutorial.intro}")
    lines.append("Étapes :")
    for s in tutorial.steps:
        parts = [f"{s.number}. {s.title} — Action : {s.do}"]
        if s.target:
            parts.append(f"Contrôle : {s.target}")
        if s.check:
            parts.append(f"Vérification : {s.check}")
        if s.tip:
            parts.append(f"Astuce du créateur : {s.tip}")
        if s.notes:
            parts.append(f"Notes : {s.notes}")
        lines.append(" | ".join(parts))
    lines.append(
        "Règles du tutoriel : guide-le dans CET ordre, une étape à la fois, en reprenant les mots du créateur "
        "et ses astuces quand elles aident ; adapte-toi à ce que tu vois vraiment sur son écran (autre disposition, "
        "erreur à corriger). Avant de passer à l'étape suivante, vérifie le résultat attendu (« Vérification »). "
        "Commence chaque réponse du tutoriel par [ÉTAPE n], n étant le numéro de l'étape que tu donnes, et termine-la "
        "par [SUITE] ; après la dernière étape vérifiée, félicite-le en une phrase et termine par [FIN]. "
        "S'il te pose une question, réponds-y, puis reprends l'étape en cours.")
    lines.append(f"Étape en cours : {current or 1} sur {len(tutorial.steps)}.")
    return "\n".join(lines)
