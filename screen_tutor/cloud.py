"""Screen Tutor Cloud: the same tutor, answered by a hosted service instead of the local `claude`.

For teams on a subscription: the person signs in once (device flow: the browser opens, they sign in
with their company account and approve this Mac), the app keeps a device token in the Keychain, and
every question goes to the service with the screenshot. The service reads the team's tutorials the
person has access to; quotas and models come from the organisation's plan.

Standard library only (urllib), so the app needs nothing more to talk to the cloud.
"""

import base64
import json
import os
import platform
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

from .brain import (
    GROUND_CROP_POINTS,
    IDLE_RESET_SECONDS,
    MAX_TURNS,
    Answer,
    Pointer,
    _StreamParser,
    app_knowledge,
    pointer_to_screen,
    question_text,
    refine,
    tutor_prompt,
)
from .capture import Capture

DEFAULT_URL = "https://screen-tutor-api.emetral.fr"
TOKEN_KEY = "SCREEN_TUTOR_CLOUD_TOKEN"  # Keychain account, and the engine's environment variable
URL_KEY = "SCREEN_TUTOR_CLOUD_URL"
USER_AGENT = "screen-tutor-mac"

CLOUD_NOTE = """

Mode en ligne : tu n'as pas les manuels officiels. Les tutos de l'équipe auxquels l'utilisateur a accès
sont les fichiers .md de ton dossier de travail : quand une question porte sur une tâche qu'ils
pourraient couvrir, cherche avec Glob ou Grep, puis lis le bon avec Read AVANT de répondre."""

# What the person sees when the service refuses (codes sent by the API).
MESSAGES = {
    "fr": {
        "device_revoked": "Cet appareil n'est plus connecté à Screen Tutor Cloud. Reconnectez-vous dans les Réglages.",
        "missing_token": "Connectez-vous à Screen Tutor Cloud dans les Réglages.",
        "org_suspended": "Le compte de votre organisation est suspendu. Contactez votre administrateur.",
        "budget_exceeded": "Le budget mensuel de votre organisation est atteint.",
        "user_quota_exceeded": "Vous avez atteint votre quota du mois. Votre administrateur peut l'augmenter.",
        "model_not_in_plan": "Ce modèle n'est pas inclus dans l'abonnement de votre organisation.",
        "one_question_at_a_time": "Une question est déjà en cours.",
        "too_many_questions": "Trop de questions d'affilée : réessayez dans une minute.",
        "busy": "Le service est très sollicité : réessayez dans un instant.",
        "network": "Screen Tutor Cloud ne répond pas. Vérifiez la connexion internet.",
        "owner_or_admin_only": "Seul l'auteur du tuto ou un administrateur peut le modifier, le partager ou le supprimer.",
        "unknown_group": "Ce groupe n'existe plus : rouvre le partage.",
        "unknown_user": "Cette personne ne fait plus partie de l'organisation : rouvre le partage.",
    },
    "en": {
        "device_revoked": "This Mac is no longer signed in to Screen Tutor Cloud. Sign in again in Settings.",
        "missing_token": "Sign in to Screen Tutor Cloud in Settings.",
        "org_suspended": "Your organisation's account is suspended. Contact your administrator.",
        "budget_exceeded": "Your organisation's monthly budget is used up.",
        "user_quota_exceeded": "You reached your monthly quota. Your administrator can raise it.",
        "model_not_in_plan": "This model is not included in your organisation's plan.",
        "one_question_at_a_time": "A question is already in progress.",
        "too_many_questions": "Too many questions in a row: try again in a minute.",
        "busy": "The service is busy: try again in a moment.",
        "network": "Screen Tutor Cloud is not answering. Check the internet connection.",
        "owner_or_admin_only": "Only the tutorial's author or an administrator can change, share or delete it.",
        "unknown_group": "This group no longer exists: open sharing again.",
        "unknown_user": "This person is no longer in the organisation: open sharing again.",
    },
}


class CloudError(RuntimeError):
    def __init__(self, code: str, status: int = 0, language: str = "fr"):
        self.code, self.status = code, status
        text = MESSAGES.get(language, MESSAGES["en"]).get(code)
        super().__init__(text or f"Screen Tutor Cloud: {code} ({status})")


def base_url() -> str:
    return (os.environ.get(URL_KEY) or DEFAULT_URL).rstrip("/")


def device_name() -> str:
    name = platform.node().removesuffix(".local") or "Mac"
    return f"Screen Tutor – {name}"[:80]


class CloudClient:
    def __init__(self, url: str | None = None, token: str | None = None, language: str = "fr", timeout: float = 180):
        self.url = (url or base_url()).rstrip("/")
        self.token = token
        self.language = language
        self.timeout = timeout

    def _open(self, method: str, path: str, body: dict | bytes | None = None, auth: bool = True, timeout: float = 15):
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/event-stream"}
        data = None
        if isinstance(body, bytes):
            data = body
            headers["Content-Type"] = "text/markdown; charset=utf-8"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if auth:
            if not self.token:
                raise CloudError("missing_token", 401, self.language)
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            try:
                code = json.loads(exc.read() or b"{}").get("detail") or "error"
            except (json.JSONDecodeError, AttributeError):
                code = "error"
            raise CloudError(str(code), exc.code, self.language) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise CloudError("network", 0, self.language) from None

    def _json(self, method: str, path: str, body: dict | None = None, auth: bool = True):
        with self._open(method, path, body, auth) as resp:
            return json.loads(resp.read() or b"null")

    # Sign-in (device flow) ----------------------------------------------------------------------

    def start_login(self, name: str | None = None) -> dict:
        return self._json("POST", "/v1/devices/start", {"name": name or device_name()}, auth=False)

    def poll_login(self, device_code: str) -> dict | None:
        """The token once the person approved in the browser; None while they have not yet."""
        try:
            return self._json("POST", "/v1/devices/token", {"device_code": device_code}, auth=False)
        except CloudError as exc:
            if exc.status == 428:
                return None
            raise

    def wait_for_login(self, flow: dict, on_wait: Callable[[], bool] = lambda: True) -> dict:
        """Polls until approved, expired, or on_wait() returns False (cancelled)."""
        deadline = time.monotonic() + flow.get("expires_in", 600)
        while time.monotonic() < deadline:
            if not on_wait():
                raise CloudError("cancelled", 0, self.language)
            if got := self.poll_login(flow["device_code"]):
                self.token = got["token"]
                return got
            time.sleep(flow.get("interval", 3))
        raise CloudError("expired_code", 410, self.language)

    # The service ----------------------------------------------------------------------------------

    def me(self) -> dict:
        return self._json("GET", "/v1/me")

    def sign_out(self) -> None:
        """Revokes this device on the service (best effort)."""
        try:
            for device in self._json("GET", "/v1/devices"):
                if device.get("name") == device_name():
                    self._json("DELETE", f"/v1/devices/{device['id']}")
        except CloudError:
            pass

    # The team library ------------------------------------------------------------------------------

    @staticmethod
    def _tutorial_path(name: str) -> str:
        return "/v1/library/" + urllib.parse.quote(name, safe="")

    def library(self) -> list[dict]:
        """The tutorials this person may read: name, title, etag, owner_id, visibility…"""
        return self._json("GET", "/v1/library")

    def read_tutorial(self, name: str) -> str:
        with self._open("GET", self._tutorial_path(name), timeout=30) as resp:
            return resp.read().decode("utf-8")

    def put_tutorial(self, name: str, text: str) -> None:
        with self._open("PUT", self._tutorial_path(name), text.encode("utf-8"), timeout=30):
            pass

    def delete_tutorial(self, name: str) -> None:
        with self._open("DELETE", self._tutorial_path(name)):
            pass

    def directory(self) -> dict:
        """Who a tutorial can be shared with: {"me", "groups": [{id, name}], "members": [{user_id, name}]}."""
        return self._json("GET", "/v1/directory")

    def access(self, name: str) -> dict:
        """A tutorial's sharing: {"owner_id", "visibility": "org"|"restricted", "grants": [{type, id}]}.
        Only its author or an admin may read it (CloudError owner_or_admin_only otherwise)."""
        return self._json("GET", self._tutorial_path(name) + "/access")

    def set_access(self, name: str, visibility: str, grants: list[dict]) -> None:
        body = {"visibility": visibility, "grants": grants if visibility == "restricted" else []}
        with self._open("PUT", self._tutorial_path(name) + "/access", body):
            pass

    def publish(self, text: str, stem: str, attempts: int = 20) -> str:
        """Adds a new tutorial to the team library under a free name (stem, stem-2…); returns the name."""
        taken = {t["name"] for t in self.library()}
        n = 1
        for _ in range(attempts):
            name = f"{stem}.tutor.md" if n == 1 else f"{stem}-{n}.tutor.md"
            n += 1
            if name in taken:
                continue
            try:
                self.put_tutorial(name, text)
                return name
            except CloudError as exc:
                if exc.code != "owner_or_admin_only":  # someone else's tutorial we cannot see
                    raise
        raise CloudError("no_free_name", 409, self.language)

    def report(self, kind: str, tutorial: str, seconds: int | None = None) -> None:
        """A team tutorial started or finished on this Mac (for the admins' insights); best effort."""
        body = {"kind": kind, "tutorial": tutorial, **({"seconds": seconds} if seconds is not None else {})}
        try:
            with self._open("POST", "/v1/activity", body):
                pass
        except CloudError:
            pass

    def ask(self, messages: list[dict], model: str | None = None, purpose: str = "question") -> Iterator[str]:
        """Streams the answer's text. Raises CloudError on a refusal or a broken stream.

        purpose: question (someone asks; counted in the insights), locate (the zoomed second look),
        write (a recording turned into a tutorial)."""
        body = {"messages": messages, "purpose": purpose, **({"model": model} if model else {})}
        with self._open("POST", "/v1/ask", body, timeout=self.timeout) as resp:
            for raw in resp:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if not line.startswith("data: "):
                    continue  # blank separators and ": ping" heartbeats
                event = json.loads(line[6:])
                if event.get("type") == "text":
                    yield event["text"]
                elif event.get("type") == "error":
                    raise CloudError(event.get("code") or "llm_error", 502, self.language)
                elif event.get("type") == "done":
                    return
        raise CloudError("network", 0, self.language)


def grants_from(checked: list[str]) -> list[dict]:
    """The sharing panel's ticked boxes ("group:<id>", "user:<id>") as API grants."""
    out = []
    for item in checked:
        kind, _, ident = item.partition(":")
        if kind in ("group", "user") and ident and {"type": kind, "id": ident} not in out:
            out.append({"type": kind, "id": ident})
    return out


def signed_in_client(language: str, timeout: float = 180) -> CloudClient:
    """The client with this Mac's device token (environment first, else the Keychain)."""
    from .library import get_key
    return CloudClient(token=os.environ.get(TOKEN_KEY) or get_key(TOKEN_KEY) or None, language=language,
                       timeout=timeout)


def openai_content(content: list) -> list:
    """Message parts as written for Claude (image blocks) → the OpenAI shape the service takes."""
    out = []
    for part in content:
        if part.get("type") == "image" and part.get("source", {}).get("type") == "base64":
            src = part["source"]
            out.append({"type": "image_url", "image_url": {"url": f"data:{src['media_type']};base64,{src['data']}"}})
        else:
            out.append(part)
    return out


# ---- the team library mirrored on this Mac ----

MANIFEST = ".sync.json"  # name → etag of what was downloaded, so only changes are fetched again
_SAFE_NAME = re.compile(r"[\w][\w .\-]{0,120}\.md")


def local_name(name: str) -> str | None:
    """The file name used on the Mac, or None for a name that could leave the folder."""
    if not _SAFE_NAME.fullmatch(name) or ".." in name or Path(name).name != name:
        return None
    return name


def sync_library(client: CloudClient, folder: Path) -> dict:
    """Mirrors the team tutorials this person may read into folder; returns counts.

    Downloads what is new or changed (by etag), removes what the service no longer lists. Files
    that are not in the manifest and not on the service are left alone.
    """
    folder.mkdir(parents=True, exist_ok=True)
    manifest_path = folder / MANIFEST
    try:
        known = json.loads(manifest_path.read_text())
    except (OSError, ValueError):
        known = {}
    remote = {}
    for t in client.library():
        if (name := local_name(t.get("name", ""))) is not None:
            remote[name] = t.get("etag") or ""
    counts = {"added": 0, "updated": 0, "removed": 0}
    manifest = {}
    for name, etag in remote.items():
        path = folder / name
        if path.exists() and known.get(name) == etag and etag:
            manifest[name] = etag
            continue
        text = client.read_tutorial(name)
        tmp = path.with_name(f".{name}.part")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
        counts["updated" if name in known else "added"] += 1
        manifest[name] = etag
    for name in known.keys() - remote.keys():
        if local_name(name) is not None:
            (folder / name).unlink(missing_ok=True)
            counts["removed"] += 1
    tmp = manifest_path.with_name(MANIFEST + ".part")
    tmp.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    tmp.replace(manifest_path)
    return counts


def _image_part(path) -> dict:
    data = base64.b64encode(path.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


class CloudBrain:
    """Drop-in for ClaudeSessionBrain (ask, locate, start, context), backed by Screen Tutor Cloud.

    The conversation is kept here: earlier turns go back as text, only the current screen as an image.
    """

    def __init__(self, client: CloudClient, model: str | None = None, system_prompt: str | None = None,
                 max_turns: int = MAX_TURNS, remember: bool = True):
        self.client = client
        self.model = model
        self.system_prompt = system_prompt if system_prompt is not None else tutor_prompt(client.language) + CLOUD_NOTE
        self.max_turns = max_turns
        self.remember = remember
        self.context: Callable[[], str] | None = None
        self.history: list[dict] = []
        self._profiled_apps: set[str] = set()
        self._context_sent = False
        self._last_ask = 0.0

    def start(self) -> None:
        """Checks the sign-in early, so a problem shows before the first question."""
        try:
            me = self.client.me()
            print(f"[cloud] {me.get('org_name') or me.get('org_id')}, plan {me.get('plan')}", flush=True)
        except CloudError as exc:
            print(f"[cloud] {exc}", flush=True)

    def _reset_if_stale(self) -> None:
        stale = time.monotonic() - self._last_ask > IDLE_RESET_SECONDS
        if stale or len(self.history) >= 2 * self.max_turns:
            self.history, self._profiled_apps, self._context_sent = [], set(), False

    def _send(self, text: str, image, parser: _StreamParser) -> tuple[Answer, str]:
        messages = [{"role": "system", "content": self.system_prompt}, *self.history,
                    {"role": "user", "content": [_image_part(image), {"type": "text", "text": text}]}]
        reply = []
        for chunk in self.client.ask(messages, self.model, "question" if self.remember else "locate"):
            reply.append(chunk)
            parser.feed(chunk)
        return parser.close(), "".join(reply)

    def ask(self, question: str, capture: Capture, on_pointer=lambda p: None, on_sentence=lambda s: None,
            on_tool=None, icons=()) -> Answer:
        self._reset_if_stale()
        app = capture.frontmost_app
        text = question_text(question, capture, icons)
        if app not in self._profiled_apps:
            self._profiled_apps.add(app)
            if knowledge := app_knowledge(app, None, manuals=False):
                text = f"[Fiche de l'application {app}, à garder pour toute la conversation]\n{knowledge}\n\n{text}"
        if self.context and not self._context_sent:
            self._context_sent = True
            text = f"{self.context()}\n\n{text}"
        self._last_ask = time.monotonic()
        answer, reply = self._send(text, capture.path, _StreamParser(pointer_to_screen(capture, on_pointer),
                                                                     on_sentence))
        if self.remember:
            self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        return answer

    def locate(self, capture: Capture, near: Pointer, question: str, out_dir) -> Pointer | None:
        """The zoomed second look (no conversation): see ClaudeSessionBrain.locate."""
        crop = capture.crop(near.x, near.y, *GROUND_CROP_POINTS, Path(out_dir) / "zoom.png")
        text = (f"[Agrandissement {crop.width}x{crop.height} px, app : {capture.frontmost_app}]\n"
                f"Contrôle recherché : {near.label}\nQuestion de l'utilisateur : {question}")
        try:
            answer, _ = self._send(text, crop.path, _StreamParser(lambda p: None, lambda s: None))
        except CloudError:
            return None
        return refine(crop, near, answer.pointer)
