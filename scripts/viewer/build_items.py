"""Build the judgement items for the practical hit-rate measurement (display/measurement only; diagnose is not modified).

Strata (decided before judging, see the report section 1):
  S1 span            every confirmed `spans` entry of nishiki diagnose (all 9 works)                    -> primary denominator
  S2 cand_awase      every `span_candidates` entry with lens=awase (reason below_span_min)              -> secondary
  S3 cand_presence   fixed-seed sample of `presence_unconfirmed` (count_only) candidates                -> secondary
  C  control         random scenes WITHOUT any flag, shown with the same generic framing                  -> judge baseline
usage: python build_items.py  -> measure/items.json (key), measure/batches/batch_NN.json (shuffled, blind)
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from text_align import align_text_to_scene_spans  # noqa: E402
DATA = HERE / "data"
OUT = HERE / "measure"
SEED = 20261127
N_PRESENCE_SAMPLE = 30
N_CONTROL = 14
BATCH = 6

VAL = {-2: "強く否定的", -1: "否定的", 0: "中立", 1: "肯定的", 2: "強く肯定的"}
ARO = {-2: "非常に静か", -1: "静か", 0: "平常", 1: "高揚", 2: "非常に高揚"}


def names(chars):
    return {c["id"]: (c["aliases"][1] if len(c["aliases"]) > 1 else c["id"]) for c in chars}


def scene_text(text, scenes, i):
    s = scenes[i]["span"]
    return text[s["start"]:s["end"]]


def trunc_head(t, n):
    return t if len(t) <= n else t[:n] + "…（以下略）"


def trunc_tail(t, n):
    return t if len(t) <= n else "（前略）…" + t[-n:]


def awase_claim(b, rule):
    ev = f"出来事の感情は{VAL.get(int(b['f_event_valence']), '?')}・{ARO.get(int(b['f_event_arousal']), '?')}"
    st = f"語り口の温度は{VAL.get(int(b['f_style_valence']), '?')}・{ARO.get(int(b['f_style_arousal']), '?')}"
    kind = "出来事に比べて語りが距離を置いて冷静すぎる" if rule == "awase_detachment" else "出来事と語り口の調子が逆向きである"
    return f"この場面は、{ev}と読めるが、{st}と読める。{kind}ため、読み手に温度差の違和感を与える可能性がある。"


def marked(text, s, e, before, after):
    a, z = max(0, s - before), min(len(text), e + after)
    return text[a:s] + "【" + text[s:e] + "】" + text[e:z]


def build(work_filter=None, n_presence=N_PRESENCE_SAMPLE, n_control=N_CONTROL, scene_base=0, skipped=None, data_root=None,
          negative_exclusions=None, excluded_items=None):
    # scene_base: added to scene numbers in claim texts and excerpt labels only (viewer passes 1; measurement keeps 0).
    # skipped: optional list that receives the spans whose rule has no claim wording here (not turned into items).
    # data_root: optional directory containing work folders (defaults to module-level DATA).
    # negative_exclusions: optional ExclusionRules from negative_ledger to filter recorded false-positive diagnostics.
    rnd = random.Random(SEED)
    items, flagged = [], {}
    pres_pool = []
    loaded = {}
    data_dir = Path(data_root) if data_root is not None else DATA
    for wd in sorted(data_dir.iterdir()):
        if not wd.is_dir():
            continue
        w = wd.name
        if work_filter and w not in work_filter:
            continue
        j = json.loads((wd / "diagnose.json").read_text(encoding="utf-8"))
        sc = j["scenes"]
        raw_text = (wd / "text.txt").read_bytes().decode("utf-8")
        text = align_text_to_scene_spans(raw_text, sc)
        nm = names(json.loads((wd / "characters.json").read_text(encoding="utf-8")))
        loaded[w] = (j, text)
        fl = flagged.setdefault(w, set())
        for l in j["lenses"]:
            for k, s in enumerate(l["spans"]):
                b, rule, si = s["basis"], s["rule"], s["scene"]
                fl.add(si)
                it = {"work": w, "stratum": "S1", "lens": l["id"], "rule": rule, "scene": si, "ref": f"{l['id']}#{k}", "score": s["score"]}
                if rule in ("move_destination_mismatch", "place_conflict"):
                    prev = int(b.get("known_scene", b.get("previous_scene")))
                    pl = b.get("known_location", b.get("previous_location"))
                    who = nm.get(b["character"], b["character"])
                    if rule == "move_destination_mismatch":
                        claim = f"場面{prev + scene_base}で{who}は『{pl}』へ向かった／移ったと機械は読んだ。しかし場面{si + scene_base}では{who}は『{b['location']}』にいる。場所のつながりが食い違っている可能性がある。"
                    else:
                        claim = f"場面{prev + scene_base}で{who}は『{pl}』にいたが、同じ時刻と読める場面{si + scene_base}では『{b['location']}』にいる。場所が食い違っている可能性がある。"
                    it["context"] = [
                        {"label": f"場面{prev + scene_base}（直前）", "text": trunc_tail(scene_text(text, sc, prev), 800)},
                        {"label": f"場面{si + scene_base}（指摘された場面）", "text": trunc_head(scene_text(text, sc, si), 1600)},
                    ]
                elif rule == "pov_contamination":
                    claim = f"この語りの視点人物は『{nm.get(b['pov'], b['pov'])}』だが、【】の箇所は『{nm.get(b['attributed_to'], b['attributed_to'])}』の内面や知覚として読める。視点が混ざっている可能性がある。"
                    it["context"] = [{"label": f"場面{si + scene_base}の該当箇所（【】が指摘範囲）", "text": marked(text, s["start"], s["end"], 300, 300)}]
                elif rule == "quote_bracket":
                    # nishiki: Diagnostic::UnclosedAtEof = opener never matched by end of the WHOLE document (pos = the opener);
                    # StrayCloser = closer with no matching opener in the machine's pairing. Wording fixed 2026-11-27 (quote-burn job A).
                    kind = b["kind"]
                    cnt = f"（作品全体の「は{text.count('「')}個、」は{text.count('」')}個）"
                    if kind == "unclosed_at_eof":
                        claim = f"【】の開き括弧に対応する閉じ括弧が、機械の対応付けでは作品の最後まで見つからなかった。括弧が閉じ忘れられている可能性がある。{cnt}"
                        it["context"] = [{"label": "開き括弧の位置から先（【】が開き括弧）", "text": marked(text, s["start"], s["end"], 200, 1200)}]
                    elif kind == "stray_closer":
                        claim = f"【】の閉じ括弧に対応する開き括弧が、機械の対応付けでは見つからなかった。括弧が余っている、または開き括弧が抜けている可能性がある。{cnt}"
                        it["context"] = [{"label": "閉じ括弧の位置の前後（【】が閉じ括弧）", "text": marked(text, s["start"], s["end"], 1200, 200)}]
                    else:
                        claim = f"かぎ括弧の対応に不整合（{kind}）がある可能性がある。{cnt}"
                        it["context"] = [{"label": "括弧の位置の前後（【】が括弧）", "text": marked(text, s["start"], s["end"], 600, 600)}]
                elif rule == "off_stage_speaker":
                    claim = f"【】の台詞の話者は『{nm.get(b['speaker'], b['speaker'])}』と機械は読んだが、その人物はこの場面に居ない（登場していない）可能性がある。"
                    it["context"] = [{"label": f"場面{si + scene_base}の該当箇所（【】が指摘範囲）", "text": marked(text, s["start"], s["end"], 500, 300)}]
                elif rule.startswith("awase_"):
                    claim = awase_claim(b, rule)
                    it["context"] = [{"label": f"場面{si + scene_base}", "text": trunc_head(scene_text(text, sc, si), 1800)}]
                else:
                    if skipped is not None:
                        skipped.append({"work": w, "ref": it["ref"], "rule": rule})
                    continue
                it["claim"] = claim
                items.append(it)
        for c in j["span_candidates"]:
            si = c["scene"]
            if c["lens"] == "awase":
                fl.add(si)
                items.append({"work": w, "stratum": "S2", "lens": "awase", "rule": c["rule"], "scene": si, "ref": f"cand_awase#{si}", "score": c["score"],
                              "claim": awase_claim(c["basis"], c["rule"]), "context": [{"label": f"場面{si + scene_base}", "text": trunc_head(scene_text(text, sc, si), 1800)}]})
            elif c["rule"] == "presence_unconfirmed":
                who = nm.get(c["basis"]["speaker"], c["basis"]["speaker"])
                pres_pool.append({"work": w, "stratum": "S3", "lens": "sasae", "rule": c["rule"], "scene": si, "ref": f"cand_presence#{si}:{c['utterance_index']}", "score": c["score"],
                                  "claim": f"場面{si + scene_base}で『{who}』が台詞を話しているが、その人物がその場面に居ることが本文から確認できない可能性がある。",
                                  "context": [{"label": f"場面{si + scene_base}", "text": trunc_head(scene_text(text, sc, si), 1600)}]})
                fl.add(si)
    presence_total = len(pres_pool)
    items += rnd.sample(pres_pool, min(n_presence, presence_total))
    pool = [(w, i) for w, (j, _t) in sorted(loaded.items()) for i in range(len(j["scenes"])) if i not in flagged[w]]
    for n, (w, i) in enumerate(rnd.sample(pool, min(n_control, len(pool)))):
        j, text = loaded[w]
        items.append({"work": w, "stratum": "C", "lens": "-", "rule": "control", "scene": i, "ref": f"control#{n}", "score": None,
                      "claim": "この場面には、読み手が違和感を覚える箇所（場所・登場人物・視点・語り口のつながりの食い違い）がある可能性がある。",
                      "context": [{"label": f"場面{i + scene_base}", "text": trunc_head(scene_text(text, j["scenes"], i), 1800)}]})
    if negative_exclusions is not None:
        items, neg_dropped = negative_exclusions.filter_judgment_items(items, scene_base=scene_base)
        if excluded_items is not None:
            excluded_items.extend(neg_dropped)
    for n, it in enumerate(items):
        it["id"] = f"I{n:03d}"
    return items, presence_total, len(pool)


if __name__ == "__main__":
    import sys
    skipped = []
    items, presence_total, pool = build(skipped=skipped)
    if skipped:
        print("skipped unsupported spans", len(skipped), dict(Counter(s["rule"] for s in skipped)))
    if "--rejudge-quote" in sys.argv:  # job A: only the quote_bracket items, v1 artifacts (items.json, batches/) stay untouched
        q = [i for i in items if i["rule"] == "quote_bracket"]
        (OUT / "batches_A").mkdir(parents=True, exist_ok=True)
        random.Random(SEED + 2).shuffle(q)
        (OUT / "batches_A" / "batch_A0.json").write_text(json.dumps({"items": [{"id": i["id"], "claim": i["claim"], "context": i["context"]} for i in q]}, ensure_ascii=False, indent=1), encoding="utf-8")
        old = {i["id"]: i for i in json.loads((OUT / "items.json").read_text(encoding="utf-8"))["items"]}
        assert all(old[i["id"]]["rule"] == "quote_bracket" and old[i["id"]]["ref"] == i["ref"] for i in q), "item ids drifted"
        print("rejudge items", [i["id"] for i in q])
        sys.exit(0)
    if "--only-work" in sys.argv:  # job E: one extra work, S1 all + S2 all + 20 presence + 8 controls, written to measure_E/ (v1 artifacts untouched)
        wk = sys.argv[sys.argv.index("--only-work") + 1]
        DATA = HERE / "data_E"  # job E data kept apart from the v1 data dir
        skipped_e = []
        items_e, pt, pl = build({wk}, 20, 8, skipped=skipped_e)
        if skipped_e:
            print("skipped unsupported spans", len(skipped_e), dict(Counter(s["rule"] for s in skipped_e)))
        eo = HERE / "measure_E"
        (eo / "batches").mkdir(parents=True, exist_ok=True)
        (eo / "items.json").write_text(json.dumps({"seed": SEED, "work": wk, "presence_total": pt, "control_pool": pl, "items": items_e}, ensure_ascii=False, indent=1), encoding="utf-8")
        order_e = list(items_e)
        random.Random(SEED + 3).shuffle(order_e)
        for bi in range(0, len(order_e), BATCH):
            (eo / "batches" / f"batch_E{bi // BATCH:02d}.json").write_text(json.dumps({"items": [{"id": it["id"], "claim": it["claim"], "context": it["context"]} for it in order_e[bi:bi + BATCH]]}, ensure_ascii=False, indent=1), encoding="utf-8")
        print("E items", len(items_e), dict(Counter(i["stratum"] for i in items_e)), "presence_total", pt, "control_pool", pl)
        sys.exit(0)
    (OUT / "batches").mkdir(parents=True, exist_ok=True)
    (OUT / "items.json").write_text(json.dumps({"seed": SEED, "presence_total": presence_total, "control_pool": pool, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    order = list(items)
    random.Random(SEED + 1).shuffle(order)
    for bi in range(0, len(order), BATCH):
        chunk = [{"id": it["id"], "claim": it["claim"], "context": it["context"]} for it in order[bi:bi + BATCH]]
        (OUT / "batches" / f"batch_{bi // BATCH:02d}.json").write_text(json.dumps({"items": chunk}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("items", len(items), dict(Counter(i["stratum"] for i in items)), "presence_total", presence_total, "control_pool", pool, "batches", -(-len(order) // BATCH))
    print(dict(Counter((i["stratum"], i["rule"]) for i in items)))
