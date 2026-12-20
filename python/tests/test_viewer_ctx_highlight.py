"""Regression tests for diagnostic context highlighting in scripts/viewer/build_viewer.py."""
from html.parser import HTMLParser
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import build_viewer as bv  # noqa: E402

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img",
    "input", "link", "meta", "param", "source", "track", "wbr",
}


class _StrictSectionParser(HTMLParser):
    """Verify strict tag nesting inside an HTML fragment and extract per-quote (p_text, [marks])."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.quotes: list[list[tuple[str, list[str]]]] = []
        self._in_quote_depth = 0
        self._cur_quote: list[tuple[str, list[str]]] | None = None
        self._cur_p_text: list[str] | None = None
        self._cur_p_marks: list[str] | None = None
        self._cur_mark_buf: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        attr_map = dict(attrs)
        if tag == "mark":
            if "mark" in self.stack:
                self.errors.append("nested <mark>")
            if "p" not in self.stack:
                self.errors.append("<mark> outside <p>")
            self._cur_mark_buf = []
        if tag == "div" and attr_map.get("class") == "quote":
            self._in_quote_depth = len(self.stack) + 1
            self._cur_quote = []
        if tag == "p" and self._cur_quote is not None:
            self._cur_p_text = []
            self._cur_p_marks = []
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"mismatched </{tag}>; stack={self.stack!r}")
            return
        self.stack.pop()
        if tag == "mark" and self._cur_mark_buf is not None:
            if self._cur_p_marks is not None:
                self._cur_p_marks.append("".join(self._cur_mark_buf))
            self._cur_mark_buf = None
        if tag == "p" and self._cur_quote is not None and self._cur_p_text is not None:
            self._cur_quote.append(("".join(self._cur_p_text), list(self._cur_p_marks or [])))
            self._cur_p_text = None
            self._cur_p_marks = None
        if tag == "div" and self._cur_quote is not None and len(self.stack) + 1 == self._in_quote_depth:
            self.quotes.append(self._cur_quote)
            self._cur_quote = None
            self._in_quote_depth = 0

    def handle_data(self, data):
        if self._cur_p_text is not None:
            self._cur_p_text.append(data)
        if self._cur_mark_buf is not None:
            self._cur_mark_buf.append(data)

    def check(self, html_fragment: str) -> list[list[tuple[str, list[str]]]]:
        self.feed(html_fragment)
        self.close()
        if self.stack:
            self.errors.append(f"unclosed tags: {self.stack!r}")
        assert not self.errors, f"HTML nesting errors: {self.errors}"
        return self.quotes


def _extract_s3(html_out: str) -> str:
    m = re.search(r'<section id="s3">.*?</section>', html_out, re.DOTALL)
    assert m is not None
    return m.group(0)


def _extract_card(s3_html: str, refs: str) -> str:
    pat = rf'<article class="flag" data-refs="{re.escape(refs)}">.*?</article>'
    m = re.search(pat, s3_html, re.DOTALL)
    assert m is not None, f"card not found for refs={refs!r}"
    return m.group(0)


def _write_work(tmp_path: Path, work: str, scene_texts: list[str], make_lenses, sep: str = "\n\n"):
    wd = tmp_path / work
    wd.mkdir(parents=True, exist_ok=True)
    scenes = []
    parts = []
    pos = 0
    for i, st in enumerate(scene_texts):
        if i > 0:
            parts.append(sep)
            pos += len(sep)
        start = pos
        parts.append(st)
        pos += len(st)
        scenes.append({"index": i, "span": {"start": start, "end": pos}})
    full_text = "".join(parts)
    (wd / "text.txt").write_bytes(full_text.encode("utf-8"))
    diag = {
        "schema": "nishiki.diagnose/3",
        "scenes": scenes,
        "lenses": make_lenses(full_text, scenes),
        "span_candidates": [],
    }
    (wd / "diagnose.json").write_text(json.dumps(diag, ensure_ascii=False), encoding="utf-8")
    ann = [{"scene_meta": {"present_character_ids": ["c1"]}, "fact_updates": []} for _ in scenes]
    (wd / "annotations.json").write_text(json.dumps(ann, ensure_ascii=False), encoding="utf-8")
    chars = [
        {"id": "c1", "aliases": ["c1", "太郎"]},
        {"id": "c2", "aliases": ["c2", "花子"]},
    ]
    (wd / "characters.json").write_text(json.dumps(chars, ensure_ascii=False), encoding="utf-8")
    return full_text, scenes


def test_non_marked_rules_preserve_sumitsuki_brackets_and_unclosed_bracket(tmp_path):
    # Scene 0: trunc_tail(..., 800) cuts right after an opening 【, leaving an orphan 】 plus 【見出し0】 and unclosed 【.
    tail_s0 = "前切れの閉じ】と【見出し0】\n未閉鎖の【が末尾にある。"
    s0 = "あ" * 50 + "【" + "い" * (800 - len(tail_s0)) + tail_s0
    # Scene 1: trunc_head(..., 1600) cuts right after 【 at index 1599.
    head_s1 = "【見出し1】宿に着いた。\n未閉鎖の【もある。\n"
    s1 = head_s1 + "う" * (1599 - len(head_s1)) + "【" + "ここで切れる】"
    # Scene 2: paired and unclosed 【 in place_conflict and awase_detachment.
    s2 = "【場所衝突】庭に立っている。\nここにも未閉鎖の【がある。"
    # Scene 3: trunc_head(..., 1800) cuts right after 【 at index 1799 for awase_irony.
    head_s3 = "【語りの温度差】笑っていた。\n"
    s3 = head_s3 + "え" * (1799 - len(head_s3)) + "【" + "閉じは略される】"

    def make_lenses(_text, scenes):
        return [
            {
                "id": "sasae",
                "spans": [
                    {
                        "start": scenes[1]["span"]["start"],
                        "end": scenes[1]["span"]["end"],
                        "scene": 1,
                        "score": 1.0,
                        "rule": "move_destination_mismatch",
                        "basis": {
                            "character": "c1",
                            "known_scene": "0",
                            "known_location": "温泉",
                            "location": "宿",
                        },
                    },
                    {
                        "start": scenes[2]["span"]["start"],
                        "end": scenes[2]["span"]["end"],
                        "scene": 2,
                        "score": 0.5,
                        "rule": "place_conflict",
                        "basis": {
                            "character": "c1",
                            "previous_scene": "1",
                            "previous_location": "宿",
                            "location": "庭",
                        },
                    },
                ],
            },
            {
                "id": "awase",
                "spans": [
                    {
                        "start": scenes[2]["span"]["start"],
                        "end": scenes[2]["span"]["end"],
                        "scene": 2,
                        "score": 0.75,
                        "rule": "awase_detachment",
                        "basis": {
                            "f_event_valence": -2,
                            "f_event_arousal": 2,
                            "f_style_valence": 0,
                            "f_style_arousal": -2,
                        },
                    },
                    {
                        "start": scenes[3]["span"]["start"],
                        "end": scenes[3]["span"]["end"],
                        "scene": 3,
                        "score": 0.75,
                        "rule": "awase_irony",
                        "basis": {
                            "f_event_valence": -2,
                            "f_event_arousal": 1,
                            "f_style_valence": 2,
                            "f_style_arousal": 1,
                        },
                    },
                ],
            },
        ]

    _write_work(tmp_path, "w_non_marked", [s0, s1, s2, s3], make_lenses)
    html_out = bv.build("w_non_marked", data_root=tmp_path)
    s3_html = _extract_s3(html_out)

    assert "<mark>" not in s3_html
    assert "</mark>" not in s3_html
    quotes = _StrictSectionParser().check(s3_html)
    assert len(quotes) == 6
    assert all(marks == [] for q in quotes for _p, marks in q)

    move_quotes = _StrictSectionParser().check(_extract_card(s3_html, "sasae#0"))
    assert len(move_quotes) == 2
    assert any("前切れの閉じ】と【見出し0】" in p for p, _ in move_quotes[0])
    assert any("未閉鎖の【が末尾にある。" in p for p, _ in move_quotes[0])
    assert any("【見出し1】宿に着いた。" in p for p, _ in move_quotes[1])
    assert any("未閉鎖の【もある。" in p for p, _ in move_quotes[1])
    assert move_quotes[1][-1][0].endswith("【…（以下略）")

    place_quotes = _StrictSectionParser().check(_extract_card(s3_html, "sasae#1"))
    assert len(place_quotes) == 2
    assert place_quotes[0][-1][0].endswith("【ここで切れる】")
    assert any("【場所衝突】庭に立っている。" in p for p, _ in place_quotes[1])
    assert any("ここにも未閉鎖の【がある。" in p for p, _ in place_quotes[1])

    det_quotes = _StrictSectionParser().check(_extract_card(s3_html, "awase#0"))
    assert len(det_quotes) == 1
    assert any("【場所衝突】庭に立っている。" in p for p, _ in det_quotes[0])
    assert any("ここにも未閉鎖の【がある。" in p for p, _ in det_quotes[0])

    irony_quotes = _StrictSectionParser().check(_extract_card(s3_html, "awase#1"))
    assert len(irony_quotes) == 1
    assert any("【語りの温度差】笑っていた。" in p for p, _ in irony_quotes[0])
    assert irony_quotes[0][-1][0].endswith("【…（以下略）")


def test_marked_rules_ignore_surrounding_brackets_and_highlight_only_span(tmp_path):
    off_target = "「【注】ここが話者指摘の台詞だ」"
    pre0 = f"【前注】未閉鎖の【と偽の【{off_target}】がある。\n地の文。"
    s0 = pre0 + off_target + "と言った。\n【後注】と末尾の【"

    pov_target = "花子は【内面注】密かに怒っていた。"
    pre1 = f"【視点前注】未閉鎖の【と【{pov_target}】の記述。\n"
    s1 = pre1 + pov_target + "\n【視点後注】と末尾の【"

    # Ordered stray_closer -> mismatched_closer -> unclosed_at_eof so none accidentally pair across scenes.
    pre2 = "【余剰前注】偽の【」】と未閉鎖の【がある。\n台詞の終わり"
    s2 = pre2 + "」" + "のあと【余剰後注】。"

    pre3 = "【不一致前注】偽の【』】と未閉鎖の【がある。\n別の行"
    s3 = pre3 + "』" + "のあと【不一致後注】。"

    pre4 = "【未閉前注】偽の【「】と未閉鎖の【がある。\n"
    s4 = pre4 + "「" + "閉じ忘れた台詞【未閉後注】と末尾の【"

    def make_lenses(_text, scenes):
        off_s = scenes[0]["span"]["start"] + len(pre0)
        pov_s = scenes[1]["span"]["start"] + len(pre1)
        sc_s = scenes[2]["span"]["start"] + len(pre2)
        mc_s = scenes[3]["span"]["start"] + len(pre3)
        ue_s = scenes[4]["span"]["start"] + len(pre4)
        return [
            {
                "id": "sasae",
                "spans": [
                    {
                        "start": off_s,
                        "end": off_s + len(off_target),
                        "scene": 0,
                        "score": 1.0,
                        "rule": "off_stage_speaker",
                        "basis": {"speaker": "c2", "utterance_index": "0"},
                    },
                    {
                        "start": pov_s,
                        "end": pov_s + len(pov_target),
                        "scene": 1,
                        "score": 1.0,
                        "rule": "pov_contamination",
                        "basis": {"pov": "c1", "attributed_to": "c2"},
                    },
                    {
                        "start": sc_s,
                        "end": sc_s + 1,
                        "scene": 2,
                        "score": 1.0,
                        "rule": "quote_bracket",
                        "basis": {"kind": "stray_closer"},
                    },
                    {
                        "start": mc_s,
                        "end": mc_s + 1,
                        "scene": 3,
                        "score": 1.0,
                        "rule": "quote_bracket",
                        "basis": {"kind": "mismatched_closer"},
                    },
                    {
                        "start": ue_s,
                        "end": ue_s + 1,
                        "scene": 4,
                        "score": 1.0,
                        "rule": "quote_bracket",
                        "basis": {"kind": "unclosed_at_eof"},
                    },
                ],
            }
        ]

    _write_work(tmp_path, "w_marked", [s0, s1, s2, s3, s4], make_lenses)
    html_out = bv.build("w_marked", data_root=tmp_path, show_pov_candidates=True)
    s3_html = _extract_s3(html_out)
    _StrictSectionParser().check(s3_html)

    cases = [
        ("sasae#0", off_target, f"【前注】未閉鎖の【と偽の【{off_target}】がある。", "【後注】と末尾の【"),
        ("sasae#1", pov_target, f"【視点前注】未閉鎖の【と【{pov_target}】の記述。", "【視点後注】と末尾の【"),
        ("sasae#2", "」", "【余剰前注】偽の【」】と未閉鎖の【がある。", "のあと【余剰後注】。"),
        ("sasae#3", "』", "【不一致前注】偽の【』】と未閉鎖の【がある。", "のあと【不一致後注】。"),
        ("sasae#4", "「", "【未閉前注】偽の【「】と未閉鎖の【がある。", "閉じ忘れた台詞【未閉後注】と末尾の【"),
    ]
    for ref, expected_mark, surrounding_before, surrounding_after in cases:
        quotes = _StrictSectionParser().check(_extract_card(s3_html, ref))
        assert len(quotes) == 1
        paras = quotes[0]
        all_marks = [m for _p, ms in paras for m in ms]
        assert all_marks == [expected_mark], f"{ref}: got marks {all_marks!r}"
        assert any(p == surrounding_before and ms == [] for p, ms in paras)
        assert any(surrounding_after in p for p, _ms in paras)


def test_multiline_marked_span_closes_mark_within_each_paragraph_lf(tmp_path):
    pre0 = "【導入】前の文。"
    mid0 = "「一行目の台詞\n二行目の台詞\n\n三行目の台詞」"
    post0 = "と語った。\n結びの段落【未閉鎖"
    s0 = pre0 + mid0 + post0

    pre1 = "【視点】太郎は見ていた。\n"
    mid1 = "花子は胸の奥で叫んだ。\n誰も知らない秘密だった。"
    post1 = "\n【結び】"
    s1 = pre1 + mid1 + post1

    def make_lenses(_text, scenes):
        s0_start = scenes[0]["span"]["start"] + len(pre0)
        s1_start = scenes[1]["span"]["start"] + len(pre1)
        return [
            {
                "id": "sasae",
                "spans": [
                    {
                        "start": s0_start,
                        "end": s0_start + len(mid0),
                        "scene": 0,
                        "score": 1.0,
                        "rule": "off_stage_speaker",
                        "basis": {"speaker": "c2", "utterance_index": "0"},
                    },
                    {
                        "start": s1_start,
                        "end": s1_start + len(mid1),
                        "scene": 1,
                        "score": 1.0,
                        "rule": "pov_contamination",
                        "basis": {"pov": "c1", "attributed_to": "c2"},
                    },
                ],
            }
        ]

    _write_work(tmp_path, "w_multiline_lf", [s0, s1], make_lenses)
    html_out = bv.build("w_multiline_lf", data_root=tmp_path, show_pov_candidates=True)
    s3_html = _extract_s3(html_out)
    _StrictSectionParser().check(s3_html)

    off_card = _extract_card(s3_html, "sasae#0")
    off_quotes = _StrictSectionParser().check(off_card)
    assert len(off_quotes) == 1
    assert off_quotes[0][:4] == [
        ("【導入】前の文。「一行目の台詞", ["「一行目の台詞"]),
        ("二行目の台詞", ["二行目の台詞"]),
        ("三行目の台詞」と語った。", ["三行目の台詞」"]),
        ("結びの段落【未閉鎖", []),
    ]
    assert all(ms == [] for _p, ms in off_quotes[0][4:])
    assert (
        "<p>【導入】前の文。<mark>「一行目の台詞</mark></p>"
        "<p><mark>二行目の台詞</mark></p>"
        "<p><mark>三行目の台詞」</mark>と語った。</p>"
        "<p>結びの段落【未閉鎖</p>"
    ) in off_card

    pov_card = _extract_card(s3_html, "sasae#1")
    pov_quotes = _StrictSectionParser().check(pov_card)
    assert len(pov_quotes) == 1
    assert all(ms == [] for _p, ms in pov_quotes[0][:-4])
    assert pov_quotes[0][-4:] == [
        ("【視点】太郎は見ていた。", []),
        ("花子は胸の奥で叫んだ。", ["花子は胸の奥で叫んだ。"]),
        ("誰も知らない秘密だった。", ["誰も知らない秘密だった。"]),
        ("【結び】", []),
    ]


def test_multiline_bundled_spans_crlf_and_arb_html(tmp_path):
    pre = "【視点開始】太郎は黙っていた。\r\n"
    mid_a = "花子は胸の内で怒り、\r\n拳を握りしめた。"
    mid_b = "さらに彼女は\r\n顔を背けた。"
    post = "\r\n【視点終了】"
    s0 = pre + mid_a + mid_b + post

    def make_lenses(_text, scenes):
        a_start = scenes[0]["span"]["start"] + len(pre)
        a_end = a_start + len(mid_a)
        b_end = a_end + len(mid_b)
        return [
            {
                "id": "sasae",
                "spans": [
                    {
                        "start": a_start,
                        "end": a_end,
                        "scene": 0,
                        "score": 1.0,
                        "rule": "pov_contamination",
                        "basis": {"pov": "c1", "attributed_to": "c2"},
                    },
                    {
                        "start": a_end,
                        "end": b_end,
                        "scene": 0,
                        "score": 1.0,
                        "rule": "pov_contamination",
                        "basis": {"pov": "c1", "attributed_to": "c2"},
                    },
                ],
            }
        ]

    _write_work(tmp_path, "w_multiline_crlf", [s0], make_lenses, sep="\r\n\r\n")
    html_out = bv.build("w_multiline_crlf", data_root=tmp_path, show_pov_candidates=True)
    s3_html = _extract_s3(html_out)
    _StrictSectionParser().check(s3_html)

    card_html = _extract_card(s3_html, "sasae#0 sasae#1")
    quotes = _StrictSectionParser().check(card_html)
    # First quote is inside <details class="members"> for sasae#1 (arb_html); second is the card body for sasae#0.
    assert len(quotes) == 2
    assert quotes[0] == [
        ("【視点開始】太郎は黙っていた。", []),
        ("花子は胸の内で怒り、", []),
        ("拳を握りしめた。さらに彼女は", ["さらに彼女は"]),
        ("顔を背けた。", ["顔を背けた。"]),
        ("【視点終了】", []),
    ]
    assert quotes[1] == [
        ("【視点開始】太郎は黙っていた。", []),
        ("花子は胸の内で怒り、", ["花子は胸の内で怒り、"]),
        ("拳を握りしめた。さらに彼女は", ["拳を握りしめた。"]),
        ("顔を背けた。", []),
        ("【視点終了】", []),
    ]


def test_para_marked_unit_edge_cases():
    assert bv.para_marked("【前】あ\nい", "", "う【後") == "<p>【前】あ</p><p>いう【後</p>"
    assert bv.para_marked("あ", "い\n", "う") == "<p>あ<mark>い</mark></p><p>う</p>"
    assert bv.para_marked("あ", "\nい", "う") == "<p>あ</p><p><mark>い</mark>う</p>"
    assert bv.para_marked("行1\r", "\n行2", "後") == "<p>行1</p><p><mark>行2</mark>後</p>"
    assert (
        bv.para_marked("<a>【前】", "b&c\n【中】<d>", "【後")
        == "<p>&lt;a&gt;【前】<mark>b&amp;c</mark></p><p><mark>【中】&lt;d&gt;</mark>【後</p>"
    )
