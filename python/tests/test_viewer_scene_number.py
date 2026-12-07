"""指摘文と抜粋ラベルの場面番号が、画面の番号（1 始まり）と一致すること。"""
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402

CARD = re.compile(r'<article class="flag".*?</article>', re.DOTALL)
HEAD = re.compile(r'<span class="meta">場面(\d+)</span>')
CLAIM = re.compile(r'<p class="claim">(.*?)</p>', re.DOTALL)
CTX = re.compile(r'<div class="ctxl">(.*?)</div><div class="quote">(.*?)</div>', re.DOTALL)
SCENE = re.compile(r'<details class="scene" id="scene-(\d+)">(.*?)</details>', re.DOTALL)
NUM = re.compile(r"場面(\d+)")


def _plain(s):
    return re.sub(r"\s", "", html.unescape(re.sub(r"<[^>]+>", "", s)))


def test_card_scene_numbers_match_screen_numbering():
    claims = excerpts = 0
    bad = []
    for work in sorted(d.name for d in build_items.DATA.iterdir()):
        page = bv.build(work)
        scenes = {int(n): _plain(body) for n, body in SCENE.findall(page)}
        for card in CARD.findall(page):
            head = int(HEAD.search(card).group(1))
            labels = [(NUM.search(label), label, quote) for label, quote in CTX.findall(card)]
            prev = [int(m.group(1)) for m, label, _q in labels if m and "（直前）" in label]
            allowed = {head, *prev}
            for claim in CLAIM.findall(card):
                nums = {int(n) for n in NUM.findall(claim)}
                if nums:
                    claims += 1
                    if nums != allowed:
                        bad.append((work, head, "claim", sorted(nums), sorted(allowed)))
            for m, label, quote in labels:
                if not m:
                    continue
                n = int(m.group(1))
                if "（直前）" not in label and n != head:
                    bad.append((work, head, "label", n))
                # 抜粋の本文は、同じ番号の本文一覧の場面に含まれる
                paras = [_plain(p) for p in re.findall(r"<p>(.*?)</p>", quote, re.DOTALL)]
                paras = [p.replace("…（以下略）", "").replace("（前略）…", "") for p in paras]
                probe = max(paras, key=len, default="")
                if "該当箇所" not in label and probe:
                    excerpts += 1
                    if probe not in scenes.get(n, ""):
                        bad.append((work, head, "excerpt", n))
    assert claims and excerpts
    assert not bad, f"{len(bad)} mismatches: {bad[:8]}"


def test_default_item_texts_stay_zero_based():
    # items.json（計測用）の文面は変えない
    items = build_items.build()[0]
    labelled = [(it, NUM.search(it["context"][-1]["label"])) for it in items]
    labelled = [(it, m) for it, m in labelled if m]
    assert labelled
    assert all(int(m.group(1)) == it["scene"] for it, m in labelled)
