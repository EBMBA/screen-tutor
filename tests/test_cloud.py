"""CloudBrain and its client against a fake Screen Tutor Cloud (a local HTTP server)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from screen_tutor import cloud
from screen_tutor.capture import Capture
from screen_tutor.cloud import CloudBrain, CloudClient, CloudError
from screen_tutor.library import engine_command


class Fake(BaseHTTPRequestHandler):
    replies: list = []  # what /v1/ask streams next, one list of SSE lines per question
    seen: list = []
    status = 200
    polls = 0

    def log_message(self, *args):
        pass

    def _json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer stdev_ok":
            return self._json(401, {"detail": "device_revoked"})
        self._json(200, {"org_id": "org_a", "org_name": "Acme", "plan": "trial"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.seen.append((self.path, body, self.headers.get("Authorization")))
        if self.path == "/v1/devices/start":
            return self._json(200, {"device_code": "dc", "user_code": "ABCD-EFGH", "interval": 0,
                                    "expires_in": 5, "verification_uri_complete": "http://x/connect?code=ABCD-EFGH"})
        if self.path == "/v1/devices/token":
            Fake.polls += 1
            if Fake.polls < 2:
                return self._json(428, {"detail": "authorization_pending"})
            return self._json(200, {"token": "stdev_ok", "org_id": "org_a", "org_name": "Acme"})
        if self.path == "/v1/activity":
            self.send_response(204)
            self.end_headers()
            return
        if Fake.status != 200:
            return self._json(Fake.status, {"detail": "user_quota_exceeded"})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for line in Fake.replies.pop(0):
            self.wfile.write(line.encode() + b"\n\n")
            self.wfile.flush()


@pytest.fixture
def server():
    Fake.replies, Fake.seen, Fake.status, Fake.polls = [], [], 200, 0
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def text(t):
    return "data: " + json.dumps({"type": "text", "text": t})


DONE = "data: " + json.dumps({"type": "done", "usage": {"prompt_tokens": 1}})


@pytest.fixture
def capture(tmp_path):
    png = tmp_path / "screen.png"
    png.write_bytes(b"\x89PNG fake")
    # a 1000x500 capture of a 2000x1000-point screen: the pointer doubles
    return Capture(png, 1000, 500, png, 2000, 1000, 2000.0, 1000.0, "UnknownApp")


def test_login_polls_until_approved(server):
    client = CloudClient(server)
    flow = client.start_login("Test Mac")
    got = client.wait_for_login(flow)
    assert got["token"] == "stdev_ok" and client.token == "stdev_ok" and Fake.polls == 2
    assert Fake.seen[0][1] == {"name": "Test Mac"} and Fake.seen[0][2] is None  # no token sent to start


def test_brain_streams_pointer_and_sentences_and_keeps_the_conversation(server, capture):
    Fake.replies = [
        [": ping", text("POINT 100 50 bouton Valider\n"), text("Clique sur Valider. "), text("[FIN]"), DONE],
        [text("POINT none\nC'est fait."), DONE],
    ]
    brain = CloudBrain(CloudClient(server, token="stdev_ok"), model="haiku")
    pointers, sentences = [], []
    answer = brain.ask("Où valider ?", capture, pointers.append, sentences.append)
    assert pointers[0].x == 200 and pointers[0].y == 100 and pointers[0].label == "bouton Valider"
    assert sentences == ["Clique sur Valider."] and answer.status == "fin"

    path, body, auth = Fake.seen[0]
    assert path == "/v1/ask" and auth == "Bearer stdev_ok" and body["model"] == "haiku"
    assert body["purpose"] == "question"
    assert body["messages"][0]["role"] == "system" and "dossier de travail" in body["messages"][0]["content"]
    image, question = body["messages"][1]["content"]
    assert image["image_url"]["url"].startswith("data:image/png;base64,")
    assert "[Capture 1000x500 px, app au premier plan : UnknownApp]" in question["text"]

    brain.ask("Et après ?", capture)
    messages = Fake.seen[1][1]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert isinstance(messages[1]["content"], str)  # earlier turns go back as text only
    assert messages[2]["content"].startswith("POINT 100 50")


def test_zoomed_look_and_tutorial_reports(server, capture, tmp_path):
    from screen_tutor.brain import _StreamParser
    Fake.replies = [[text("POINT 10 10 ok"), DONE]]
    grounder = CloudBrain(CloudClient(server, token="stdev_ok"), system_prompt="ground", remember=False)
    grounder._send("zoom", capture.path, _StreamParser(lambda p: None, lambda s: None))  # what locate() sends
    assert Fake.seen[0][1]["purpose"] == "locate"

    CloudClient(server, token="stdev_ok").report("tutorial_done", "Factures.md", 240)
    assert Fake.seen[1][:2] == ("/v1/activity", {"kind": "tutorial_done", "tutorial": "Factures.md", "seconds": 240})
    CloudClient("http://127.0.0.1:9", token="t").report("tutorial_start", "x.md")  # offline: silently skipped


def test_refusals_become_readable_errors(server, capture):
    Fake.status = 402
    brain = CloudBrain(CloudClient(server, token="stdev_ok"))
    with pytest.raises(CloudError) as exc:
        brain.ask("?", capture)
    assert exc.value.code == "user_quota_exceeded" and "quota" in str(exc.value)


def test_missing_token_and_network_errors():
    with pytest.raises(CloudError) as exc:
        CloudClient("http://127.0.0.1:9", token=None).me()
    assert exc.value.code == "missing_token"
    with pytest.raises(CloudError) as exc:
        CloudClient("http://127.0.0.1:9", token="t").me()
    assert exc.value.code == "network"


def test_engine_command_and_keychain_name():
    assert engine_command("help", brain="cloud")[-2:] == ["--brain", "cloud"]
    record = engine_command("record", brain="cloud")
    assert record[record.index("--brain") + 1] == "cloud" and "--team" in record
    assert "--team" not in engine_command("record")
    assert "--brain" not in engine_command("help")
    from screen_tutor.library import API_KEYS
    assert cloud.TOKEN_KEY in API_KEYS
