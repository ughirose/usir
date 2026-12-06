"""D2: display-side demotion of multi-paragraph quotation chains (scripts/viewer/build_viewer.py). No diagnose logic involved."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import build_viewer as bv  # noqa: E402


def _opens(t):
    return [i for i, c in enumerate(t) if c == "「"]


def test_three_paragraph_chain_no_blank_lines_is_demoted():
    t = "「一\n「二\n「三。」\n"
    o = _opens(t)
    assert bv.find_multipara_quote_positions(t) == {o[0], o[1]}


def test_chain_with_plain_paragraphs_and_chapter_headings_is_demoted():
    t = "「一\n続き\n\n二\n\n「二段目\n続き\n\n三\n\n「三段目。」\n"
    o = _opens(t)
    assert bv.find_multipara_quote_positions(t) == {o[0], o[1]}


def test_unclosed_at_eof_form_chain_is_demoted():
    t = "地の文\n「一\n「二\n「三"  # last paragraph never closes (document-style quotation)
    o = _opens(t)
    assert bv.find_multipara_quote_positions(t) == {o[0], o[1]}


def test_two_paragraphs_are_kept():
    assert bv.find_multipara_quote_positions("「一\n「二。」\n") == set()


def test_missing_closer_before_next_dialogue_line_is_kept():
    t = "「はい\n「いいえ」\n地の文\n"
    assert bv.find_multipara_quote_positions(t) == set()


def test_mid_line_unclosed_is_kept():
    t = "彼は「はい\n「二\n「三。」\n"
    o = _opens(t)
    assert o[0] not in bv.find_multipara_quote_positions(t)


def test_extra_opener_inside_closed_line_is_kept():
    t = "「一\n「二。」\n「三「四。」\n"
    assert bv.find_multipara_quote_positions(t) == set()


def test_mixed_bracket_typo_breaks_chain():
    t = "「一）\n「二\n「三。」\n"
    o = _opens(t)
    assert o[0] not in bv.find_multipara_quote_positions(t)


def test_stray_closer_is_not_a_chain_member():
    t = "地の文」\n「一\n「二。」\n"
    assert bv.find_multipara_quote_positions(t) == set()


def test_closed_line_between_paragraphs_splits_chain():
    t = "「一\n「二\n「閉じた」\n「三\n「四。」\n"
    o = _opens(t)
    assert bv.find_multipara_quote_positions(t) == {o[0], o[1]}
