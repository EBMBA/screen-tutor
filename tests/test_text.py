"""Pure text handling: no screen, microphone or Claude needed."""

import pytest

from screen_tutor.atlas import clean_name
from screen_tutor.brain import Pointer, _StreamParser, parse_point_line
from screen_tutor.hotkey import parse_hotkey
from screen_tutor.speech import spoken


def run(chunks: list[str]):
    pointers, sentences = [], []
    parser = _StreamParser(pointers.append, sentences.append)
    for chunk in chunks:
        parser.feed(chunk)
    return parser.close(), pointers, sentences


def test_point_line():
    assert parse_point_line("POINT 120 48 icône Curves") == Pointer(120, 48, "icône Curves")
    assert parse_point_line("POINT? 10 20 peut-être").sure is False
    assert parse_point_line("POINT none") is None


def test_stream_header_then_sentences():
    answer, pointers, sentences = run(["POI", "NT 5 6 bouton\nClique ici. ", "Puis valide.\n[SUITE]"])
    assert pointers == [Pointer(5, 6, "bouton")]
    assert sentences == ["Clique ici.", "Puis valide."]
    assert answer.status == "suite"


def test_stream_without_point_line_is_all_speech():
    answer, pointers, _ = run(["Appuie sur Shift+6. [FIN]"])
    assert pointers == [None]
    assert answer.text == "Appuie sur Shift+6."
    assert answer.status == "fin"


def test_late_point_line_is_never_spoken():
    answer, pointers, _ = run(["POINT none\nC'est là.\nPOINT 1 2 menu\n"])
    assert answer.text == "C'est là."
    assert pointers[-1] == Pointer(1, 2, "menu")


def test_timecodes_are_spoken_naturally():
    assert spoken("à 01:01:14:24.") == "à 1 heure 1 minute 14 secondes."
    assert spoken("au début, 00:00:05:12") == "au début, 5 secondes"
    assert spoken("version 21.1") == "version 21.1"


def test_tooltip_ocr_noise_is_cleaned():
    assert clean_name("4Tracker") == "Tracker"
    assert clean_name("O. oKey") == "Key"
    assert clean_name("o.HDR Grade") == "HDR Grade"


def test_hotkey_combinations():
    mods, key = parse_hotkey("ctrl+alt+t")
    assert mods and key == "t"
    with pytest.raises(ValueError):
        parse_hotkey("t")  # a lone letter would fire while typing


def test_english_ui_and_timecodes():
    from screen_tutor.brain import tutor_prompt
    from screen_tutor.i18n import set_language, t

    set_language("en")
    try:
        assert spoken("at 01:01:14:24") == "at 1 hour 1 minute 14 seconds"
        assert t("listening") == "Listening…"
        assert "anglais" in tutor_prompt("en")
    finally:
        set_language("fr")
