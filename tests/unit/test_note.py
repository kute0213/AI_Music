"""音名与频率。"""

import pytest

from backend.audio.note import (
    NoteError,
    fold_into_range,
    midi_to_note,
    note_to_freq,
    note_to_midi,
    normalize_key,
)


def test_c4_midi():
    assert note_to_midi("C4") == 60


def test_midi_to_note():
    assert midi_to_note(69) == "A4"


def test_frequency_a4():
    assert abs(note_to_freq("A4") - 440.0) < 0.01


def test_frequency_c4():
    assert abs(note_to_freq("C4") - 261.63) < 0.05


@pytest.mark.parametrize("value", ["H2", "C#", "", "C99"])
def test_invalid_note(value):
    with pytest.raises(NoteError):
        note_to_midi(value)


def test_flat_normalized():
    assert midi_to_note(note_to_midi("Db4")) == "C#4"


def test_normalize_key():
    assert normalize_key("Db") == "C#"
    assert normalize_key("c") == "C"


def test_fold_into_range():
    assert fold_into_range(20, 48, 84) in {44, 56, 68, 80}
    assert 48 <= fold_into_range(20, 48, 84) <= 84
