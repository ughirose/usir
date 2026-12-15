"""v24 (U-007): a role / rank / kinship noun right before a katakana name counts as a person use (marks only removed)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402


def doubtful(text, name):
    # candidate detection is v22's; this tests only the mark for a katakana candidate
    return ann.doubtful_person(text, name, [], ["katakana"])


def test_role_before_name_removes_the_mark():
    for pre in ("夫人", "青年", "指揮官", "頭目", "妹", "皇后"):
        assert not doubtful(f"{pre}ポロニア、{pre}ポロニア、{pre}ポロニアが居た。", "ポロニア"), pre


def test_rank_after_name_removes_the_mark():
    assert not doubtful("ミルザ中佐は立った。ミルザ中佐が来た。ミルザ中佐。", "ミルザ")


def test_no_in_between_keeps_the_mark():
    # 娘のベッド is a bed of the daughter: に の between role and name does not count
    assert doubtful("娘のベッドは広い。娘のベッドを見た。娘のベッドへ行った。", "ベッド")


def test_things_stay_marked():
    assert doubtful("ベッドは広い。ベッドを見た。ベッドへ行った。", "ベッド")
