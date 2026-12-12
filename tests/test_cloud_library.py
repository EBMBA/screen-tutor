"""The team library over Screen Tutor Cloud: sync to the Mac, publish a recording, the cloud writer."""

import hashlib
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from screen_tutor import cloud, record
from screen_tutor.cloud import CloudClient, CloudError, local_name, sync_library
from screen_tutor.library import scan_team

TUTO = """---
title: Saisir une facture
app: Sage
---

# Saisir une facture

## 1. Ouvrir la saisie
Do: ouvrir la saisie
Target: menu Saisie
"""


class Library(BaseHTTPRequestHandler):
    files: dict = {}  # name → text
    hidden: set = set()  # someone else's restricted tutorials: not listed, PUT refused
    log: list = []

    def log_message(self, *args):
        pass

    def _send(self, status, body=b"", kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _name(self):
        return urllib.parse.unquote(self.path.removeprefix("/v1/library/"))

    def do_GET(self):
        Library.log.append(("GET", self.path))
        if self.path == "/v1/library":
            listing = [{"name": n, "title": n, "etag": hashlib.md5(t.encode()).hexdigest()}
                       for n, t in Library.files.items()]
            return self._send(200, json.dumps(listing).encode())
        name = self._name()
        if name not in Library.files:
            return self._send(404, b'{"detail": "not_found"}')
        self._send(200, Library.files[name].encode(), "text/plain")

    def do_PUT(self):
        name = self._name()
        data = self.rfile.read(int(self.headers["Content-Length"]))
        Library.log.append(("PUT", name, self.headers["Content-Type"]))
        if name in Library.hidden:
            return self._send(403, b'{"detail": "owner_or_admin_only"}')
        Library.files[name] = data.decode()
        self._send(204)

    def do_DELETE(self):
        Library.files.pop(self._name(), None)
        self._send(204)


@pytest.fixture
def client():
    Library.files, Library.hidden, Library.log = {}, set(), []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Library)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield CloudClient(f"http://127.0.0.1:{httpd.server_address[1]}", token="stdev_ok")
    httpd.shutdown()


def test_sync_downloads_changes_only_and_removes_what_left(client, tmp_path):
    team = tmp_path / "Team"
    Library.files = {"facture.tutor.md": TUTO, "Guide interne.md": "# Notes\nrien de jouable"}
    assert sync_library(client, team) == {"added": 2, "updated": 0, "removed": 0}
    assert (team / "facture.tutor.md").read_text() == TUTO

    Library.log.clear()
    assert sync_library(client, team) == {"added": 0, "updated": 0, "removed": 0}
    assert Library.log == [("GET", "/v1/library")]  # nothing downloaded again

    Library.files["facture.tutor.md"] = TUTO.replace("Sage", "Sage 100")
    del Library.files["Guide interne.md"]
    (team / "mine.md").write_text("not from the service")
    assert sync_library(client, team) == {"added": 0, "updated": 1, "removed": 1}
    assert "Sage 100" in (team / "facture.tutor.md").read_text()
    assert not (team / "Guide interne.md").exists()
    assert (team / "mine.md").exists()  # never synced: left alone

    # only playable tutorials are listed, marked as the team's
    entries = scan_team(team)
    assert [(e.path.name, e.team) for e in entries] == [("facture.tutor.md", True)]


def test_names_that_could_leave_the_folder_are_skipped(client, tmp_path):
    assert local_name("Factures fournisseur.md") == "Factures fournisseur.md"
    for bad in ("../x.md", "a/b.md", ".hidden.md", "x.txt", "a..b.md"):
        assert local_name(bad) is None
    Library.files = {"../evil.md": "x", "ok.md": "# ok"}
    sync_library(client, tmp_path / "Team")
    assert sorted(p.name for p in (tmp_path / "Team").iterdir()) == [".sync.json", "ok.md"]
    assert not (tmp_path / "evil.md").exists()


def test_publish_takes_a_free_name(client):
    Library.files = {"facture.tutor.md": TUTO}
    Library.hidden = {"facture-2.tutor.md"}  # a colleague's restricted one, invisible to us
    assert client.publish(TUTO, "facture") == "facture-3.tutor.md"
    assert Library.files["facture-3.tutor.md"] == TUTO
    assert ("PUT", "facture-3.tutor.md", "text/markdown; charset=utf-8") in Library.log


def test_publish_reports_other_refusals(client):
    def refuse(name, text):
        raise CloudError("org_suspended", 403)
    client.put_tutorial = refuse
    with pytest.raises(CloudError) as exc:
        client.publish(TUTO, "facture")
    assert exc.value.code == "org_suspended"


class FakeWriter:
    def __init__(self, reply):
        self.reply, self.messages = reply, None

    def ask(self, messages, model=None, purpose="question"):
        self.messages, self.purpose = messages, purpose
        yield from (self.reply[:20], self.reply[20:])


def test_cloud_writer_asks_once_and_splits_the_two_files(monkeypatch):
    content = [{"type": "text", "text": "[Enregistrement] …"},
               {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}},
               {"type": "text", "text": "Écris maintenant le fichier .tutor.md."}]
    monkeypatch.setattr(record, "build_message", lambda rec, author, language: list(content))
    skill = "---\nname: Saisir Facture\ndescription: d\n---\n\n# Saisir"
    writer = FakeWriter(f"{TUTO}\n{record.SKILL_MARK}\n{skill}")
    tutorial, skill_text = record.write_documents_cloud(None, writer, "sonnet", "fr", "Claire")
    assert tutorial.startswith("---\ntitle: Saisir une facture") and record.SKILL_MARK not in tutorial
    assert "name: saisir-facture" in skill_text
    assert writer.purpose == "write"
    system, user = writer.messages
    assert system["role"] == "system" and "tutoriel jouable" in system["content"]
    assert user["content"][1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    assert record.SKILL_MARK in user["content"][-1]["text"] and "SKILL.md" in user["content"][-1]["text"]

    writer = FakeWriter(TUTO)
    tutorial, skill_text = record.write_documents_cloud(None, writer, None, "fr", "Claire", skill=False)
    assert skill_text is None and writer.messages[1]["content"][-1]["text"].startswith("Écris maintenant")


def test_signed_in_client_reads_the_token(monkeypatch):
    monkeypatch.setenv(cloud.TOKEN_KEY, "stdev_env")
    assert cloud.signed_in_client("en", timeout=600).token == "stdev_env"


class Sharing(BaseHTTPRequestHandler):
    access = {"owner_id": "user_2", "visibility": "org", "grants": []}
    puts: list = []

    def log_message(self, *args):
        pass

    def _send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/v1/directory":
            return self._send(200, {"me": "user_2", "groups": [{"id": "g1", "name": "Compta"}],
                                    "members": [{"user_id": "user_2", "name": "Claire"}]})
        if self.path == "/v1/library/Secret%20paie.tutor.md/access":
            return self._send(403, {"detail": "owner_or_admin_only"})
        self._send(200, Sharing.access)

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Sharing.puts.append((self.path, body))
        if any(g["id"] == "gone" for g in body["grants"]):
            return self._send(400, {"detail": "unknown_group"})
        self.send_response(204)
        self.end_headers()


@pytest.fixture
def sharing():
    Sharing.puts = []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Sharing)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield CloudClient(f"http://127.0.0.1:{httpd.server_address[1]}", "stdev_ok")
    httpd.shutdown()


def test_the_mac_reads_and_changes_who_sees_a_tutorial(sharing):
    assert sharing.directory()["groups"] == [{"id": "g1", "name": "Compta"}]
    assert sharing.access("Factures.tutor.md")["visibility"] == "org"
    sharing.set_access("Factures.tutor.md", "restricted", cloud.grants_from(["group:g1", "user:user_3", "group:g1", "x"]))
    path, body = Sharing.puts[-1]
    assert path == "/v1/library/Factures.tutor.md/access"
    assert body == {"visibility": "restricted", "grants": [{"type": "group", "id": "g1"}, {"type": "user", "id": "user_3"}]}
    sharing.set_access("Factures.tutor.md", "org", [{"type": "group", "id": "g1"}])
    assert Sharing.puts[-1][1] == {"visibility": "org", "grants": []}  # the whole team: no list kept


def test_sharing_refusals_are_explained(sharing):
    with pytest.raises(CloudError) as exc:
        sharing.access("Secret paie.tutor.md")
    assert exc.value.code == "owner_or_admin_only" and "partager" in str(exc.value)
    with pytest.raises(CloudError) as exc:
        sharing.set_access("Factures.tutor.md", "restricted", [{"type": "group", "id": "gone"}])
    assert exc.value.code == "unknown_group"
