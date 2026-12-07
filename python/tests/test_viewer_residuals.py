"""Display wording: Japanese ledger notes, no raw character ids / diagnostic codes. Synthetic ledger and public text only."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import build_viewer as bv  # noqa: E402
import dryrun_impact as di  # noqa: E402


def test_excluded_dependency_note_is_japanese_with_names(tmp_path):
    p = tmp_path / "l.yaml"
    p.write_text(
        "characters:\n- {id: c1, name: 甲, status: confirmed, dependsOn: [{targetId: c2}, {targetId: gone}]}\n"
        "- {id: c2, name: 乙, status: candidate}\n",
        encoding="utf-8",
    )
    assert di.load_dryrun_ledger(p)["warnings"] == [
        "「甲」（c1）: dependsOn の参照先「乙」（c2）が未確定か台帳に無いため除外しました",
        "「甲」（c1）: dependsOn の参照先（gone）が未確定か台帳に無いため除外しました",
    ]


def test_unnamed_character_id_is_auxiliary_only():
    page = bv.build("000148_000751")
    assert '<span title="id: tonari_b">名称未登録の人物</span>' in page
    visible = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style).*?</\1>", " ", page, flags=re.S))
    assert not re.search(r"tonari_b|keisan|sasae#", visible)


def test_quote_kind_codes_have_japanese_labels():
    assert set(bv.QUOTE_KIND_LABEL) == {"unclosed_recovered", "mismatched_closer"}
