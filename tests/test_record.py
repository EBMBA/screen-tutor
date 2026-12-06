"""Record mode: how actions are noted, and how Claude's reply is turned into a file."""

from pathlib import Path

from screen_tutor.capture import Display
from screen_tutor.record import Recording, clean_reply, key_label, slug

CMD, OPT, SHIFT = 1 << 20, 1 << 19, 1 << 17


def test_shortcuts_named_keys_and_typing():
    assert key_label("s", 1, OPT) == ("keys", "Option+S")
    assert key_label("d", 2, CMD) == ("keys", "Cmd+D")
    assert key_label("", 36, 0) == ("keys", "Return")
    assert key_label("", 53, 0) == ("keys", "Escape")
    assert key_label("", 51, 0) == ("delete", "")
    assert key_label("g", 5, 0) == ("text", "g")
    assert key_label("G", 5, SHIFT) == ("text", "G")  # Shift alone is typing


def test_typing_is_grouped_and_corrected(tmp_path: Path):
    rec = Recording(tmp_path, Display(1, 0, 0, 1512, 982), "Resolve")
    for c in "Glox":
        rec.type(c)
    rec.backspace()
    rec.type("w")
    rec.click(100, 200)
    rec.backspace()  # nothing typed since: a real Delete key press
    rec.note("Search is faster than browsing")
    rec.save()
    kinds = [(a.kind, a.label) for a in rec.actions]
    assert kinds == [("text", "Glow"), ("click", ""), ("keys", "Delete"), ("note", "Search is faster than browsing")]
    assert (tmp_path / "recording.json").exists()


def test_reply_cleaning():
    reply = "Here it is:\n```markdown\n---\ntitle: X\n---\n## 1. A\nDo: a\n```"
    assert clean_reply(reply) == "---\ntitle: X\n---\n## 1. A\nDo: a\n"
    assert clean_reply("---\ntitle: Y\n---\n").endswith("\n")
    assert slug("Soft glow on highlights!") == "soft-glow-on-highlights"
    assert slug("???") == "tutorial"
