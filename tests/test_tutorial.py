"""Playable tutorials: the *.tutor.md format and the step marker in answers."""

from pathlib import Path

import pytest

from screen_tutor.brain import _StreamParser
from screen_tutor.tutorial import START, context, load, parse

EXAMPLE = Path(__file__).parent.parent / "tutorials" / "resolve-soft-glow.tutor.md"


def test_example_tutorial_parses():
    tut = load(str(EXAMPLE))
    assert tut.title == "Soft glow on highlights"
    assert tut.app == "DaVinci Resolve" and tut.meta["version"] == "21.1"
    assert len(tut.steps) == 10
    assert [s.number for s in tut.steps] == list(range(1, 11))
    first = tut.steps[0]
    assert first.title == "Open the Color page"
    assert "Shift+6" in first.target and first.check
    assert tut.steps[2].tip.startswith("Keep each effect")
    assert "least one clip" in tut.intro


def test_minimal_tutorial_without_header():
    tut = parse("# Quick one\n\n## Save\nTarget: Cmd+S\n\n## Step 2: Quit\nDo: Quit the app.\n")
    assert tut.title == "Quick one"
    assert [s.title for s in tut.steps] == ["Save", "Quit"]
    assert tut.steps[0].do == "Save"  # Do defaults to the title
    assert tut.steps[1].do == "Quit the app."


def test_continuation_lines_and_notes():
    tut = parse("## One\nDo: Click the button\n  at the top.\n\nSome free text.\n")
    step = tut.steps[0]
    assert step.do == "Click the button at the top."
    assert step.notes == "Some free text."


def test_tutorial_without_steps_is_refused():
    with pytest.raises(ValueError):
        parse("---\ntitle: Empty\n---\nJust an intro.\n")
    with pytest.raises(ValueError):
        parse("---\ntitle: Broken header\nNo closing line\n")


def test_context_carries_steps_rules_and_progress():
    tut = load(str(EXAMPLE))
    text = context(tut, 3)
    assert "Soft glow on highlights" in text and "Screen Tutor" in text
    assert "7. Choose what glows" in text and "Shine Threshold" in text
    assert "[ÉTAPE n]" in text
    assert text.endswith("Étape en cours : 3 sur 10.")
    assert "étape 1" in START


def test_step_marker_is_read_and_never_spoken():
    sentences = []
    parser = _StreamParser(lambda p: None, sentences.append)
    parser.feed("POINT none\n[ÉTAPE 4] Open the Effects panel, top right. [SUITE]")
    answer = parser.close()
    assert answer.step == 4 and answer.status == "suite"
    assert answer.text == "Open the Effects panel, top right."
    assert all("ÉTAPE" not in s for s in sentences)
