"""Boundary tests for scripts/viewer/text_align.py."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import text_align  # noqa: E402


def _scenes(*ends: int) -> list[dict[str, dict[str, int]]]:
    return [{"span": {"start": 0, "end": end}} for end in ends]


def test_empty_scenes_returns_raw_text_unchanged():
    raw_lf = "あ\nい\n"
    raw_crlf = "あ\r\nい\r\n"
    assert text_align.align_text_to_scene_spans(raw_lf, []) == raw_lf
    assert text_align.align_text_to_scene_spans(raw_crlf, []) == raw_crlf
    assert text_align.align_text_to_scene_spans("", []) == ""


def test_non_positive_span_ends_returns_raw_text_unchanged():
    raw_lf = "あ\nい\n"
    raw_crlf = "あ\r\nい\r\n"
    for scenes in (_scenes(0), _scenes(-3, -1), _scenes(-2, 0)):
        assert text_align.align_text_to_scene_spans(raw_lf, scenes) == raw_lf
        assert text_align.align_text_to_scene_spans(raw_crlf, scenes) == raw_crlf


def test_max_end_exceeding_both_lf_and_crlf_lengths_returns_raw_text():
    raw_lf = "あ\nい\n"  # len=4, CRLF len=6
    raw_crlf = "あ\r\nい\r\n"  # len=6, LF len=4
    raw_mixed = "あ\r\nい\n"  # len=5, CRLF len=6
    scenes = _scenes(2, 7)
    assert text_align.align_text_to_scene_spans(raw_lf, scenes) == raw_lf
    assert text_align.align_text_to_scene_spans(raw_crlf, scenes) == raw_crlf
    assert text_align.align_text_to_scene_spans(raw_mixed, scenes) == raw_mixed


def test_matching_line_endings_preserve_raw_text_for_lf_and_crlf():
    raw_lf_no_nl = "あ\nい"  # len=3
    raw_lf_nl = "あ\nい\n"  # len=4, rstrip=3
    raw_crlf_no_nl = "あ\r\nい"  # len=4
    raw_crlf_nl = "あ\r\nい\r\n"  # len=6, rstrip=4

    assert text_align.align_text_to_scene_spans(raw_lf_no_nl, _scenes(1, 3)) == raw_lf_no_nl
    assert text_align.align_text_to_scene_spans(raw_lf_nl, _scenes(1, 4)) == raw_lf_nl
    assert text_align.align_text_to_scene_spans(raw_lf_nl, _scenes(1, 3)) == raw_lf_nl
    assert text_align.align_text_to_scene_spans(raw_crlf_no_nl, _scenes(1, 4)) == raw_crlf_no_nl
    assert text_align.align_text_to_scene_spans(raw_crlf_nl, _scenes(1, 6)) == raw_crlf_nl
    assert text_align.align_text_to_scene_spans(raw_crlf_nl, _scenes(1, 4)) == raw_crlf_nl


def test_rstrip_length_match_converts_crlf_to_lf():
    # Without trailing newline: CRLF len=4, LF len=3
    assert text_align.align_text_to_scene_spans("あ\r\nい", _scenes(3)) == "あ\nい"

    # Single trailing newline: CRLF len=9 (rstrip=7), LF len=6 (rstrip=5)
    raw_crlf = "あ\r\nい\r\nう\r\n"
    expected_lf = "あ\nい\nう\n"
    assert text_align.align_text_to_scene_spans(raw_crlf, _scenes(5)) == expected_lf
    assert text_align.align_text_to_scene_spans(raw_crlf, _scenes(6)) == expected_lf

    # Multiple trailing newlines: CRLF len=8 (rstrip=4), LF len=5 (rstrip=3)
    raw_crlf_multi = "あ\r\nい\r\n\r\n"
    expected_lf_multi = "あ\nい\n\n"
    assert text_align.align_text_to_scene_spans(raw_crlf_multi, _scenes(3)) == expected_lf_multi
    assert text_align.align_text_to_scene_spans(raw_crlf_multi, _scenes(5)) == expected_lf_multi


def test_rstrip_length_match_converts_lf_to_crlf():
    # Without trailing newline: LF len=3, CRLF len=4
    assert text_align.align_text_to_scene_spans("あ\nい", _scenes(4)) == "あ\r\nい"

    # Single trailing newline where CRLF rstrip > len(raw): LF len=6 (rstrip=5), CRLF len=9 (rstrip=7)
    raw_lf = "あ\nい\nう\n"
    expected_crlf = "あ\r\nい\r\nう\r\n"
    assert text_align.align_text_to_scene_spans(raw_lf, _scenes(7)) == expected_crlf
    assert text_align.align_text_to_scene_spans(raw_lf, _scenes(9)) == expected_crlf

    # Multiple trailing newlines where raw_rstrip < crlf_rstrip < len(raw): LF len=5 (rstrip=3), CRLF len=8 (rstrip=4)
    raw_lf_multi = "あ\nい\n\n"
    expected_crlf_multi = "あ\r\nい\r\n\r\n"
    assert text_align.align_text_to_scene_spans(raw_lf_multi, _scenes(4)) == expected_crlf_multi

    # Multiple trailing newlines where raw_rstrip < max_end < len(raw) does not equal crlf_rstrip
    raw_lf_three = "あ\nい\n\n\n"  # len=6, rstrip=3; CRLF rstrip=4
    expected_crlf_three = "あ\r\nい\r\n\r\n\r\n"
    assert text_align.align_text_to_scene_spans(raw_lf_three, _scenes(4)) == expected_crlf_three
    assert text_align.align_text_to_scene_spans(raw_lf_three, _scenes(5)) == raw_lf_three


def test_rstrip_tie_between_raw_and_converted_preserves_raw_text():
    # CRLF len=6, raw_rstrip=4 == len(lf_text)=4 -> keep CRLF
    raw_crlf = "あ\r\nい\r\n"
    assert text_align.align_text_to_scene_spans(raw_crlf, _scenes(4)) == raw_crlf

    # Trailing-only CRLF: raw_rstrip=2 == lf_rstrip=2 -> keep CRLF; len(lf_text)=3 -> convert to LF
    raw_trailing_only = "あい\r\n"
    assert text_align.align_text_to_scene_spans(raw_trailing_only, _scenes(2)) == raw_trailing_only
    assert text_align.align_text_to_scene_spans(raw_trailing_only, _scenes(3)) == "あい\n"

    # LF len=4 == crlf_rstrip=4 -> keep LF
    raw_lf = "あ\nい\n"
    assert text_align.align_text_to_scene_spans(raw_lf, _scenes(4)) == raw_lf
