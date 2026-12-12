"""The Mac window's library: files, import, the engine command and the status shown to non-technical users."""

import sys
from pathlib import Path

import pytest

from screen_tutor import library
from screen_tutor.i18n import LANGUAGES, MESSAGES, set_language, t

TUTORIAL = "---\ntitle: Post a supplier invoice\nauthor: Claire\napp: SAP S/4HANA\n---\nIntro.\n\n## 1. Open MIRO\nDo: Open MIRO.\n"


@pytest.fixture(autouse=True)
def english():
    set_language("en")
    yield
    set_language("fr")


def test_new_library_gets_the_examples(tmp_path):
    folder = library.ensure_library(tmp_path / "Tutorials")
    assert any(p.name.endswith(".tutor.md") for p in folder.iterdir())
    library.ensure_library(folder)  # a second time copies nothing again
    assert len(list(folder.glob("*.tutor.md"))) == len(list(library.EXAMPLES.glob("*.tutor.md")))


def test_scan_lists_broken_files_instead_of_hiding_them(tmp_path):
    (tmp_path / "good.tutor.md").write_text(TUTORIAL)
    (tmp_path / "bad.tutor.md").write_text("no steps here")
    entries = {e.path.name: e for e in library.scan(tmp_path)}
    assert entries["good.tutor.md"].title == "Post a supplier invoice"
    assert entries["good.tutor.md"].app == "SAP S/4HANA" and entries["good.tutor.md"].steps == 1
    assert entries["bad.tutor.md"].tutorial is None and entries["bad.tutor.md"].error


def test_import_never_overwrites_and_refuses_non_tutorials(tmp_path):
    source = tmp_path / "invoice.tutor.md"
    source.write_text(TUTORIAL)
    lib = tmp_path / "lib"
    lib.mkdir()
    first = library.import_tutorial(str(source), lib)
    second = library.import_tutorial(str(source), lib)
    assert first.name == "invoice.tutor.md" and second.name == "invoice-2.tutor.md"
    other = tmp_path / "notes.md"
    other.write_text(TUTORIAL)
    assert library.import_tutorial(str(other), lib).name == "post-a-supplier-invoice.tutor.md"
    junk = tmp_path / "junk.md"
    junk.write_text("# Just notes\nnothing to follow")
    with pytest.raises(ValueError):
        library.import_tutorial(str(junk), lib)


def test_engine_commands():
    play = library.engine_command("play", tutorial=Path("x.tutor.md"), language="en", mute=True)
    assert play[:4] == [sys.executable, "-u", "-m", "screen_tutor"]
    assert play[play.index("--tutorial") + 1] == "x.tutor.md" and "--mute" in play
    record = library.engine_command("record", author="Claire Martin")
    assert record[record.index("--record") + 1] == str(library.TUTORIALS)
    assert record[record.index("--skills") + 1] == str(library.SKILLS)
    assert "--tutorial" not in library.engine_command("help")
    assert "--model" not in library.engine_command("help")  # Claude Code's own default
    helped = library.engine_command("help", model="fable")
    assert helped[helped.index("--model") + 1] == "fable"
    assert [m for m, _ in library.MODELS][0] is None
    with pytest.raises(ValueError):
        library.engine_command("click-for-me")


def test_engine_log_in_plain_words():
    say = lambda line, mode="help": library.status_for(line, mode, t)  # noqa: E731
    assert say("Screen Tutor ready: hold right_option (parakeet). Ctrl+C to quit.").tone == "live"
    assert "Right Option" in say("Screen Tutor ready: hold right_option (parakeet).", "play").text
    assert say("Switch to the app to record; starting in 3 s…", "record").text.endswith("3")
    assert say("[record] comment: check the VAT code", "record").text == "Comment noted: “check the VAT code”"
    wrote = say("[record] wrote the tutorial /x/Post an invoice.tutor.md (9 steps)", "record")
    assert wrote.tone == "done" and wrote.path == Path("/x/Post an invoice.tutor.md") and "9" in wrote.text
    assert say("[tutorial] step 3/9", "play").text == "Tutorial: step 3 of 9."
    assert say("Traceback (most recent call last):") is None
    assert say("TypeError: something broke").tone == "error"
    assert say("[capture] 1512x982, frontmost app: SAP") is None  # technical noise stays out


def test_every_message_formats_in_both_languages():
    # tutorial_ready once took a {key} placeholder, which clashed with t()'s own argument
    values = dict(title="T", app="A", hotkey="Right Option", n=1, total=2, text="x", steps=3, error="e",
                  mic="m", key="k")
    for language in LANGUAGES:
        set_language(language)
        for name, text in MESSAGES[language].items():
            if isinstance(text, str):
                t(name, **{k: v for k, v in values.items() if "{" + k + "}" in text})


def test_claude_is_told_about_the_team_tutorials(tmp_path):
    from screen_tutor.brain import ClaudeSessionBrain, team_knowledge

    (tmp_path / "invoice.tutor.md").write_text(TUTORIAL)
    text = team_knowledge("SAP S/4HANA", tmp_path)
    assert "« Post a supplier invoice » (SAP S/4HANA), par Claire" in text
    assert str(tmp_path / "invoice.tutor.md") in text and "pour cette app" in text
    assert "pour cette app" not in team_knowledge("Safari", tmp_path)  # listed anyway: the ERP may run in a browser
    assert team_knowledge("Safari", tmp_path / "missing") == ""
    brain = ClaudeSessionBrain(manuals=tmp_path, library=tmp_path)
    cmd = brain._command()
    assert cmd[cmd.index("--add-dir") + 1] == str(tmp_path)


def test_settings_reach_the_engine():
    cmd = library.engine_command("help", tts="say", voice="Thomas", stt="voxtral", mic="MacBook Pro Microphone")
    for flag, value in (("--tts", "say"), ("--voice", "Thomas"), ("--stt", "voxtral"), ("--mic", "MacBook Pro Microphone")):
        assert cmd[cmd.index(flag) + 1] == value
    assert "--tts" not in library.engine_command("help")  # defaults stay the engine's own
    listing = ("Albert              en_US    # Hello! My name is Albert.\n"
               "Thomas (Enhanced)   fr_FR    # Bonjour, je m’appelle Thomas.\n"
               "Amélie              fr_CA    # Bonjour! Je m’appelle Amélie.\n"
               "Thomas (Français (France)) fr_FR    # Bonjour, je m’appelle Thomas.\n")
    assert library.say_voices("fr", listing) == ["Thomas (Enhanced)", "Amélie", "Thomas (Français (France))"]
    assert library.say_voices("en", listing) == ["Albert"]
    assert library.installed(None) and library.installed("json") and not library.installed("no_such_module_xyz")


def test_settings_move_to_the_apps_own_domain_once():
    import uuid

    from Foundation import NSUserDefaults

    from screen_tutor.app import app_defaults

    std = NSUserDefaults.standardUserDefaults()
    new, empty, old = (f"io.github.ebmba.screen-tutor.test-{uuid.uuid4().hex}-{n}" for n in ("new", "empty", "old"))
    std.setPersistentDomain_forName_({"language": "en", "tts": "say", "NSWindow Frame X": "1 2 3 4"}, old)
    std.setPersistentDomain_forName_({"tts": "qwen"}, empty)
    try:
        d = app_defaults(new, (empty, old))
        # each key from the first old domain that has it
        assert d.stringForKey_("language") == "en" and d.stringForKey_("tts") == "qwen"
        assert d.objectForKey_("NSWindow Frame X") is None  # only Screen Tutor's own keys
        d.setObject_forKey_("fr", "language")
        assert app_defaults(new, (empty, old)).stringForKey_("language") == "fr"  # not copied again
    finally:
        for name in (new, empty, old):
            std.removePersistentDomainForName_(name)
