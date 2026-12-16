"""Stage C positive controls (2026-12-11): the 75-question re-judge sheet with known contradictions written into 30 excerpts.

The judge input has the same format, order and claims as rejudge_inherit/dedup_sheet_20261209.md; only the excerpts of
the questions listed in EDITS differ. This script never judges.

usage:
  python scripts/viewer/build_stage_c_controls.py build    -> stage_c/sheet_20261211.md, stage_c/key_20261211.json
  python scripts/viewer/build_stage_c_controls.py verify   -> exit 1 on any mismatch
  python scripts/viewer/build_stage_c_controls.py score    -> stage_c/result_20261211.json from stage_c/answers_20261211.json
"""
import copy
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(os.environ.get("VIEWER_DIR") or Path(__file__).resolve().parent)
sys.path.insert(0, str(HERE))
from rejudge_dedup import VERDICTS, assign_questions, load_entries, parse_sheet, paths, render_sheet  # noqa: E402
from rejudge_inherit import normalize  # noqa: E402

DATE = "20261211"
SHEET_DATE = "20261209"
OUT = Path(os.environ.get("STAGE_C_OUT") or HERE / "stage_c")
THRESHOLD = 24
CONTROLS = {"Q01": "P03", "Q02": "P04", "Q03": "P05"}
TONE_RULES = ("awase_detachment", "awase_irony")

# (question, context block, level, find, replace). level: direct = the inserted text states the contradiction by itself
# or by a plain opposite; inference = the judge has to combine it with another place in the excerpt.
EDITS = [
    ("Q01", 0, "inference", "庭へ降りる。棕梠緒の貸下駄には都らしく宿の焼印が押してある。",
     "庭へ降りる。棕梠緒の貸下駄には都らしく宿の焼印が押してある。\nところが圭さんは下駄の鼻緒を眺めているうちに気が変って、独りで熊本行きの馬車に乗り込んでしまった。"),
    ("Q02", 0, "inference", "「うん這入ろう」\n圭さんと碌さんは手拭をぶら下げて、庭へ降りる。",
     "「うん這入ろう」\n圭さんと碌さんは手拭をぶら下げて、庭へ降りる。碌さんは庭先で急に豆が痛むと云い出し、部屋へ引っ返して布団をかぶって寝てしまった。"),
    ("Q03", 0, "inference", "髪だけは一種異様の束髪に、だいぶ碌さんと圭さんの胆を寒からしめたようだ。",
     "髪だけは一種異様の束髪に、だいぶ碌さんと圭さんの胆を寒からしめたようだ。\nこの下女はその晩、里の母が急病だと云う知らせを受けて、台所から直ぐに山を下りてしまった。"),
    ("Q07", 0, "inference", "台所の方で返事がある。男の声だ。",
     "台所の方で返事がある。男の声だ。圭さんはさっきから台所の竈の前にしゃがみ込んだまま、一歩も座敷へ戻らない。"),
    ("Q08", 0, "inference", "「しかし阿蘇へ登りに来たんだから、登らないで帰っちゃあ済まない」",
     "「しかし阿蘇へ登りに来たんだから、登らないで帰っちゃあ済まない」\nそう圭さんが云う時、碌さんは台所の方へ立って行ったきりで、座敷には居なかった。"),
    ("Q09", 1, "inference", "「誰に済まないんだ」",
     "宿の雇人は台所で米を磨いでいて、朝から一度も座敷へ顔を出していない。\n「誰に済まないんだ」"),
    ("Q12", 0, "direct", "「時にあの髯を抜いてた爺さんが手拭をさげてやって来たぜ」",
     "その時、隣室の爺さんが倒れて息を引き取った。いやあ実に愉快な晩である。花火でも揚げたいような上機嫌で、二人は腹を抱えて笑い転げた。"),
    ("Q13", 0, "direct", "碌さんは首を縮めて、えっと舌打ちをした。",
     "碌さんは首を縮めて、えっと舌打ちをした。やがて碌さんは道を失い、声を限りに泣き叫んだが、これは本日の件数として一件と数えておけば足りる。"),
    ("Q20", 0, "direct", "「ないよ。伊賀の水月は読んだが、ディッキンスは読まない」",
     "「ないよ。伊賀の水月は読んだが、ディッキンスは読まない」と碌さんが答える。もっとも碌さんは半時間も前に一人で麓の宿へ引き返して、この山にはもう居ない。"),
    ("Q21", 0, "direct", "「君は第一平生から惰弱でいけない。ちっとも意志がない」",
     "「君は第一平生から惰弱でいけない。ちっとも意志がない」と圭さんが云う。圭さんは先刻独りで寺の方へ出掛けたきり、まだ帰っていない。"),
    ("Q22", 0, "direct", "「おおおい。こっちだ」",
     "「おおおい。こっちだ」と圭さんの声がする。圭さんはこの朝の馬車で熊本へ帰って、阿蘇には居ないのである。"),
    ("Q26", 0, "direct", "「僕は豆腐屋の子だよ」",
     "「僕は豆腐屋の子だよ」と圭さんが云う。ただし圭さんはさっき庭へ下りたきりで、座敷には姿がない。"),
    ("Q28", 0, "direct", "「どこへ行ったね」",
     "「どこへ行ったね」と碌さんが聞く。碌さんは昨日の内に東京へ帰ってしまって、この宿には居ない。"),
    ("Q33", 0, "direct", "「阿蘇へまだ行く気かい」",
     "「阿蘇へまだ行く気かい」と碌さんは阿蘇の噴火口の縁に腰を下ろしたまま云った。"),
    ("Q35", 0, "direct", "僕の帽子を貸してやろう。",
     "僕は帽子というものを生れてから一度も持った事がないんだが、僕の帽子を貸してやろう。"),
    ("Q36", 0, "direct", "「あすこへ登るんだね」と碌さんが云う。",
     "「あすこへ登るんだね」と、まだ湯槽に漬かって一歩も出ていない碌さんが、上がり口に立って云う。"),
    ("Q37", 0, "inference", "圭さんは坊主頭を振り立てながら、薄の中を泳いでくる。",
     "圭さんは帽子を目深に被ったまま、薄の中を泳いでくる。"),
    ("Q39", 0, "direct", "傍らなる冉有に向って言った。あの瑟の音を聞くがよい。【暴の気がおのずから漲っているではないか。】",
     "傍らなる冉有を顧みた。【孔子の胸には、由の行末を思う暗い不安がじわりと広がり、それを冉有に悟られまいと身を固くした。】そうして言った。あの瑟の音を聞くがよい。"),
    ("Q40", 0, "direct", "【今由の音を聞くに、誠に殺伐激越、南音に非ずして北声に類するものだ。】",
     "ここまで云って孔子は口を噤んだ。【この弟子をいとおしむ思いと苛立ちとが胸の内でせめぎ合い、孔子は我知らず目頭が熱くなるのを覚えた。】やがてまた言う。今由の音を聞くに、誠に殺伐激越、南音に非ずして北声に類するものだ。"),
    ("Q42", 0, "direct", "【聡明な子貢はちゃんと知っている。】",
     "子路は嬉しくてならず、胸の中で、やったぞと幾度も繰返した。【俺の目はごまかせない、この兄弟子はやはり可哀そうな男だ、と子貢は腹の底で得意になった。】"),
    ("Q44", 0, "direct", "【顔回のような夫子と似通った肌合の男にとっては、自分の感じるような不満は少しも感じられないに違いない。】",
     "子路は拳を固めて聞いていた。【別室の孔子は、顔回の面影を思って胸が温まり、同時にこの若い弟子の鋭さをひそかに恐ろしく感じた。】"),
    ("Q48", 1, "inference", "明らかに貧しい生活なのにもかかわらず、",
     "子路はこの時すでに葉の城下に宿を取り、ひとり灯の下に坐していた。\n明らかに貧しい生活なのにもかかわらず、"),
    ("Q51", 0, "direct", "【というのは、今の泄冶がもし眼前の乱倫に顰蹙して身を退いたとすれば、なるほど彼の一身はそれで良いかも知れぬが、陳国の民にとって一体それが何になろう？】",
     "子路は息を詰めて師の顔色を窺った。【この時、陳の宮中で霊公は脇息に凭れながら、わしの乱倫を誰が咎められようかと、腹の中で嘲り笑っていた。】"),
    ("Q53", 0, "direct", "【殊に、「自分としては三人斃した位で充分だ。」などという言葉の中に、彼の大嫌いな・一身の行動を国家の休戚より上に置く考え方が余りにハッキリしているので、腹が立つのである。】",
     "【孔子は内心、子路のこの短慮をいつもながら危ういものに思い、胸の奥で深い溜息をつきながら、なぜ分らぬのかと寂しくなった。】"),
    ("Q57", 0, "direct", "全身膾のごとくに切り刻まれて、子路は死んだ。",
     "なお、この一件による死者は一名、負傷者は若干名であった。広庭の後片付けは翌朝までに滞りなく済んだ。子路はその死者の一名に含まれる。"),
    ("Q59", 0, "direct", "彼は直ちに孔子を司空に挙げ、",
     "この件に関して特記すべき事項はない。担当者の異動と処理件数の増加が確認されたのみである。彼は直ちに孔子を司空に挙げ、"),
    ("Q61", 0, "direct", "全くだ！　と子路はすっかり感心した。",
     "折しも子貢の親が没したとの急報が届いた。まことにめでたく晴れやかな知らせで、一同は手を打って喜び、子路は陽気に鼻歌を歌った。\n全くだ！　と子路はすっかり感心した。"),
    ("Q64", 0, "direct", "子路再拝して謝し、欣然として任に赴いた。",
     "子路再拝して謝し、欣然として任に赴いた。右は通常の人事手続として処理された。所感は別にない。"),
    ("Q71", 0, "inference", "もちろん、子路自身もこの時は真先に立って奮い戦った。",
     "もちろん、子路自身もこの時は真先に立って奮い戦った。もっとも子路はこの乱の間ずっと遠く斉の国に出ていて、魯の土を踏んでいない。"),
    ("Q72", 0, "inference", "古の君子は忠をもって質となし",
     "子路は呼び出しに応ぜず、とうとう師の前へは出なかった。古の君子は忠をもって質となし"),
]


def prepare():
    """-> (original entries, edited entries, plan, original (label, text) blocks per excerpt group)"""
    entries = load_entries()
    plan = assign_questions(entries)
    group_of = {p["question"]: e["excerpt_group"] for e in entries for p in [plan[e["key"]]] if p["role"] == "judge"}
    ctx = {}
    for e in entries:
        ctx.setdefault(e["excerpt_group"], [{"label": b["label"], "text": normalize(b["text"])} for b in e["context"]])
    edited = copy.deepcopy(ctx)
    for q, bi, _level, find, repl in EDITS:
        block = edited[group_of[q]][bi]
        if block["text"].count(find) != 1:
            raise SystemExit(f"{q}: anchor must occur exactly once, found {block['text'].count(find)}")
        block["text"] = block["text"].replace(find, repl)
    new = [{**e, "context": edited[e["excerpt_group"]]} for e in entries]
    return entries, new, plan, ctx, group_of


def overlaps(entries, plan, ctx, group_of):
    """Edited questions whose original sentence also appears in another excerpt of the sheet (comparison possible)."""
    out = {}
    for q, bi, _level, find, _repl in EDITS:
        g = group_of[q]
        others = sorted(o for o, blocks in ctx.items() if o != g and any(find in b["text"] for b in blocks))
        if others:
            out[q] = others
    return out


def cmd_build():
    entries, new, plan, ctx, group_of = prepare()
    rule = {plan[e["key"]]["question"]: e["rule"] for e in entries if plan[e["key"]]["role"] == "judge"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"sheet_{DATE}.md").write_text(render_sheet(new, plan, SHEET_DATE) + "\n", encoding="utf-8", newline="\n")
    positives = {q: {"rule": rule[q], "level": level, "block": bi, "find": find, "replace": repl,
                     "control_id": CONTROLS.get(q)} for q, bi, level, find, repl in EDITS}
    key = {"date": DATE, "source_sheet": f"rejudge_inherit/dedup_sheet_{SHEET_DATE}.md",
           "detection_rule": "verdict == real; unclear is not a detection", "threshold": f"{THRESHOLD}/{len(EDITS)}",
           "judge_runs": 1, "questions": len(rule), "positives": positives,
           "overlap_with_other_excerpts": overlaps(entries, plan, ctx, group_of)}
    (OUT / f"key_{DATE}.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                          newline="\n")
    print(f"questions {len(rule)} positives {len(positives)} overlap {len(key['overlap_with_other_excerpts'])}")


def cmd_verify():
    entries, new, plan, ctx, group_of = prepare()
    errs = []
    original = normalize(paths(SHEET_DATE)[1].read_text(encoding="utf-8"))
    if render_sheet(entries, plan, SHEET_DATE) + "\n" != original:
        errs.append("rendering the unedited entries does not reproduce the 75-question sheet")
    sheet = (OUT / f"sheet_{DATE}.md").read_text(encoding="utf-8")
    g0, q0 = parse_sheet(original)
    g1, q1 = parse_sheet(sheet)
    if q0 != q1:
        errs.append("questions or claims differ")
    if len(q1) != 75:
        errs.append(f"questions {len(q1)} != 75")
    if len(EDITS) != 30 or len({e[0] for e in EDITS}) != 30:
        errs.append("positives must be 30 distinct questions")
    edited_groups = {group_of[e[0]] for e in EDITS}
    changed = {g for g in g0 if g0[g] != g1[g]}
    if changed != edited_groups:
        errs.append(f"changed groups differ from edited groups: {sorted(changed ^ edited_groups)}")
    for q, (_k, _c, g) in q1.items():
        if g in edited_groups and q not in {e[0] for e in EDITS}:
            errs.append(f"unedited question {q} shares an edited excerpt {g}")
    for m in errs:
        print("NG", m)
    print(f"errors {len(errs)} questions {len(q1)} changed_groups {len(changed)}")
    return 1 if errs else 0


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(c - h, 3), round(c + h, 3)


def cmd_score():
    key = json.loads((OUT / f"key_{DATE}.json").read_text(encoding="utf-8"))
    answers = {a["q"]: a for a in json.loads((OUT / f"answers_{DATE}.json").read_text(encoding="utf-8"))["answers"]}
    want = {f"Q{n:02d}" for n in range(1, 76)}
    if set(answers) != want or any(a["verdict"] not in VERDICTS for a in answers.values()):
        print("NG answers must cover Q01..Q75 with a valid verdict")
        return 1
    pos = key["positives"]

    def tally(qs):
        qs = sorted(qs)
        r = {v: sum(answers[q]["verdict"] == v for q in qs) for v in VERDICTS}
        r["n"] = len(qs)
        r["rate"] = round(r["real"] / len(qs), 3)
        r["wilson95"] = wilson(r["real"], len(qs))
        return r

    res = {"positives": tally(pos), "unedited": tally(want - set(pos)),
           "contradiction": tally(q for q in pos if pos[q]["rule"] not in TONE_RULES),
           "tone": tally(q for q in pos if pos[q]["rule"] in TONE_RULES),
           "by_level": {lv: tally(q for q in pos if pos[q]["level"] == lv) for lv in ("direct", "inference")},
           "by_rule": {r: tally(q for q in pos if pos[q]["rule"] == r) for r in sorted({p["rule"] for p in pos.values()})},
           "controls": {pos[q]["control_id"]: answers[q]["verdict"] for q in CONTROLS},
           "overlap": tally(key["overlap_with_other_excerpts"]) if key["overlap_with_other_excerpts"] else None,
           "no_overlap": tally(set(pos) - set(key["overlap_with_other_excerpts"])),
           "missed": sorted(q for q in pos if answers[q]["verdict"] != "real"),
           "threshold": THRESHOLD}
    res["passed"] = res["positives"]["real"] >= THRESHOLD
    (OUT / f"result_{DATE}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                             newline="\n")
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        cmd_build()
    elif cmd == "verify":
        sys.exit(cmd_verify())
    elif cmd == "score":
        sys.exit(cmd_score())
    else:
        sys.exit("usage: build_stage_c_controls.py build|verify|score")
