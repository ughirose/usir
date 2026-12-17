"""Machine-extracted scene annotation candidates (display / editing aid only; never confirmed automatically).

Imported works have no scene annotations, so the 物語構造 tab has no characters or moves. This module proposes
candidates from the text alone with generic surface patterns (no work-specific vocabulary, no external dictionary):

  person candidates   name + honorific (さん・様・君 …), generic role / kinship nouns (母・女中 …) used as a subject,
                      a word right before a speech verb (「…」と X は言った), katakana words used as a subject,
                      kanji words with a given-name ending (…子・…吉・…衛門) followed by a particle
  presence candidates scenes whose text mentions a confirmed ledger character (name / aliases) or a person candidate
                      (a mention, not proof of being on stage)
  move candidates     「<place>へ行く／に着く／を出る」 in one sentence; the subject is the last person marked with
                      は／が／も before the place in the same sentence, or left open
                      v2: not inside 「」, not with a non-actual ending (行こう・帰れ・行くつもり・行かない・行けば …);
                      ledger `pronouns` (自分・私・彼 …) name a character in narration, and a character with a
                      first-person word is the narrator, the subject of a narration clause that names nobody
                      v3: not a habit (いつも奥へ這入る・行っては・はいると、いつも・ことが多い) or a simile (往ったような)
                      v4: not 行かれなかった, 小学へはいった (enrolment), Xへ御礼に行く (purpose), 登るたび, 行われる, 不意に
                      v5: not 帰ることに決めた・行くのを見合せ・帰る身, 帰ったらいい, 帝大を出た (graduate)
                      v6 (recall): 縁側へ出た, 部屋の前・茶の間・門の外 (place + positional noun), 駈けて行った, 著いた,
                      分け入る, まで + 走って出た, 門を這入る (to), 表の方から来る (from); not 母の方へ向いた
                      v7 (recall): やって来た, 辿り着いた, 乗り込んだ, へ近づいた・躍りでた・でた, 家をでた,
                      Xの中を出た, 家／門を出る (single-kanji place before を)
                      v8 (recall): へ + adverb + verb (ツカツカと入って), hiragana verbs after へ (かえった・おりて),
                      外へ出た, Xを降りた (from), Xから … Yへ (from X)
                      v9: Xへ Yに行く (to X), 駈出した・飛び出した, に出て来た; not 銃火をくぐった, not an animal topic
                      v10: Xの所へ行った, へ廻った・歩き出した, Xを訪れた, Xから飛び出した; 狸の子は (animal), ヒョッコリ応接間 → 応接間
                      v11: not a wish (離れたくない), a question (行ってごらんなされましたか), a condition (辿りつきさえすれば) or a denied plan (駆けつける用意ではあるまい);
                           a thing moving (柄が傷口から出ている); 玄関迄, Xより来る, Xに賊が這入る, Xをおとずれる・見舞う, 部屋へ導かれた, 家に持ちゆく, 室から
                      v12: Xに出る (川岸に出て・外に出ても), Xには行った, Xへ住み込んだ; 六郷川尻の方 is no longer cut to 方 (a numeral inside a name)
                      v13: へ進んだ・歩み寄った・通った, Xに上った (二階・屋上庭園), 都に出られた, 庭から; not 東京に出て、…になりたい (a wish after the comma)
                      v14: へ漕ぎ出した・押し上がった・飛び込んだ・曲った・隠れた・移転した・忍び入った, 銀座へ出、, 甲板の上に出て, 貴賓席に上り込んで, 寺を引き払って; not 断片に帰する, not 右・彼方此方
                      v15: Xへ V-て行く／来る for any verb (溯って行った・漕いで行った・運んで行った), not 浮んで来た・響いて来た; へ避難した・引上げ・踊り出て・逃げて
                      v19 (recall): Xを経て・経由し・通り過ぎ・通って・渡って・越え・遡って, Xに上陸し・到着し・入港し (Sino verbs),
                      Xで一泊し, Xへついた, Xに出で, Xから引き返し・出かけ; new patterns other than へ take only a place-like X
                      v20: a presence whose every mention in the scene is inside 「」 is marked quoteOnly (not pre-checked)
                      v22: a katakana-subject or sky-word candidate never used the way a person is, is marked doubtful
                      (shown as 人物でない可能性; the candidate set is unchanged)
  narrator candidate  a first-person word used as a subject in narration more often than 彼／彼女 (語り手)

Measured on the bundled and the imported public texts (2026-12-09, docs/handoff/2026-12-09_viewer_annotation_v1.md):
candidates are a starting point for the author, not annotations.

The author confirms them in the 編集 tab (sceneAnnotations of the ledger YAML). Nothing here reads or changes
diagnose.json, calibration values, thresholds or judging logic.

usage: python annotation_suggest.py <work> [--data-root <root>] [--ledger <yaml>]  -> JSON on stdout
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from text_align import align_text_to_scene_spans  # noqa: E402

VERSION = "annotation_suggest.v22"

KANJI = r"一-龥々〆ヶ"
KATA = r"ァ-ヴー"
HONORIFICS = ("さん", "さま", "様", "君", "くん", "氏", "殿", "ちゃん", "先生", "嬢", "はん", "どの")
# Generic role / kinship nouns (universal vocabulary; not tied to any work).
ROLE_NOUNS = (
    "母", "父", "姉", "兄", "妹", "弟", "叔父", "叔母", "伯父", "伯母", "祖母", "祖父", "母親", "父親",
    "女中", "下女", "下男", "主人", "細君", "妻", "女房", "亭主", "娘", "息子", "老人", "老婆",
    "医者", "和尚", "番頭", "婆さん", "爺さん", "奥さん", "お母さん", "お父さん", "姉さん", "兄さん",
    "夫人", "令嬢", "車夫", "巡査",
)
# One-character generic nouns accepted only right before a speech verb (「…」と女は言った).
SPEECH_ROLE_1 = ("男", "女", "母", "父", "姉", "兄", "妹", "弟", "妻", "夫", "娘", "客")
# R5: endings of given names (generic Japanese name morphology) and common words that share them.
GIVEN_END = ("子", "郎", "蔵", "吉", "助", "衛門", "兵衛", "太", "介", "枝", "江", "代", "美", "雄", "作", "造",
             "次", "治", "松", "丸", "平", "夫", "之", "彦", "恵", "乃", "世", "香", "菊")
COMMON_WITH_GIVEN_END = set("""
様子 調子 帽子 椅子 菓子 障子 格子 扇子 弟子 男子 女子 王子 拍子 団子 冊子 硝子 茄子 種子 原子 分子 因子 梯子 面子 獅子
息子 母子 父子 親子 妻子 君子 嫡子 養子 双子 迷子 末子 長子 太子 皇子 赤子 振子 骨子 粒子 精子 金子 銚子 卓子 冊子 杓子
野郎 新郎 地蔵 土蔵 酒蔵 宝蔵 冷蔵 大吉 不吉 救助 援助 補助 丸太 紹介 厄介 仲介 魚介 媒介 小枝 若枝 入江
時代 世代 現代 交代 次代 近代 古代 地代 年代 初代 先代 歴代 総代 名代 茶代 宿代 部屋代 当代 身代 永代 御代
優美 賛美 審美 褒美 華美 甘美 英雄 雌雄 動作 工作 名作 発作 創作 製作 傑作 制作 小作 造作 所作 操作 合作 著作 耕作 無作
構造 製造 木造 改造 創造 人造 若造 目次 順次 取次 途次 政治 明治 退治 自治 統治 湯治 療治 全治 門松 弾丸
公平 不平 太平 水平 地平 泰平 工夫 丈夫 人夫 車夫 農夫 漁夫 坑夫 水夫 情夫 鉱夫 大丈夫 知恵 恩恵 智恵
玉子 無造作 浮世 現世 来世 前世 後世 当世 処世 出世 時世 治世 渡世 線香 芳香 一世 二世 中世 近世 辞世 万世 遺作
""".split())
SPEECH_VERBS = "言云答叫訊尋問呟囁怒笑聞呼返"
# Words that take an honorific but are not a person of the story (generic expressions).
NOT_PERSON = {
    "皆", "皆様", "誰", "何", "神", "仏", "お客", "客", "苦労", "御苦労", "ご苦労", "馳走", "御馳走", "ご馳走",
    "世話", "お世話", "御世話", "陰", "お陰", "御陰", "気の毒", "お気の毒", "疲れ", "お疲れ", "左", "斯", "同", "模",
    "仕", "有", "如何", "何様", "貴方", "あなた", "あんた", "お前", "御前", "此方", "其方", "彼方", "奥", "旦那",
    "御免", "ご免", "大事", "お大事", "生憎", "王", "殿", "お殿", "上", "お上", "天道", "お天道", "仏様", "神様",
    "自分", "他", "外", "誰方", "どなた", "皆さん",
}
NOT_PLACE = {
    "気", "手", "目", "耳", "心", "頭", "胸", "話", "用", "口", "顔", "身", "床", "仲間", "世間", "相手", "問題",
    "自分", "人", "方", "所", "事", "時", "中", "上", "下", "前", "後", "内", "外", "間", "日", "今", "様", "物",
    "彼", "彼女", "誰", "何", "皆", "私", "僕", "俺", "我", "君", "己", "此処", "其処", "彼処", "最後", "最初",
    "一緒", "一人", "二人", "独り", "結局", "急", "直", "既", "遂", "終", "仕舞", "傍", "側", "辺", "方角", "先", "跡",
    "容易", "散歩", "買物", "買い物", "見物", "食事", "相談", "挨拶", "用事", "見舞", "迎え", "気持", "女", "男", "子",
    # v4: adverbial nouns read as a place before に (不意に帰った・元気に帰って行った・簡単に行われた)
    "不意", "同時", "元気", "簡単", "真実", "正直", "丁寧", "無事", "自然", "偶然", "突然", "次第", "順番", "交互",
    "平気", "素直", "大急ぎ", "一斉", "一時", "一度", "非常", "本当", "真直", "真先", "最早",
    # v6: 仕事から帰る・戦争から帰る・電話へ出る (answer the phone)・世の中へ出る are not places
    "仕事", "戦争", "電話", "世の中",
    # v7: purpose nouns before に + やって来る (参詣にやって来る・加勢に来た)
    "参詣", "見物", "加勢",
    # v11: 政治の表面に出て来る・傷口から出ている are not places
    "表面", "傷口", "工合", "具合", "点睛", "試験", "他", "意表",
    # v13: abstract destinations of 進む・通る (次の段階へ進んだ・本題へ入った)
    "段階", "局面", "本題", "議題", "境地",
    # v14: directions and "here and there" are not places (右へ曲った・彼方此方へ駈け廻る)
    "右", "左", "横道", "次", "間近", "彼方此方", "其処此処", "四方", "八方",
    # v9: adverbial 一番に出てきた・一足先へ駈出した
    "一番", "一足先",
}
# A verb stem must be followed by kana (okurigana); transitive forms (入れる・上げる・戻す …) and 行う are excluded.
# v4: 行われる (be carried out), 行き渡る (spread) and 着かえる (change clothes) are not moves.
MOVE_TO_VERBS = (r"(?:(?:行(?![わなっ]う|わ|き渡|きわた)|往|来|帰(?!し|さ|する|せ)|戻(?!し|さ)|着(?=[いくきこ]|か(?!え))|参(?!っ|ら|り|る)|移(?!し|さ)|出かけ|出掛|出懸|上(?=が)|登|降(?!ろ)"
                 r"|下(?!げ|ろ|さ)|寄(?!せ)|渡(?!し|さ)|越(?!し|さ)|引越|引き移|急|入(?!れ)|這入|著(?=[いくきこ])|分け入|わけ入|分入|やって来|辿り[着つ]|たどり[着つ]|乗り?[込こ]|出て[来き]|導かれ|通され|案内され|持ち(?:ゆ|行|往)|持って(?:行|ゆ|来|き)|住み込|出(?=[てたで](?![来きく])|る(?![とべ一-龥])|られ)|上(?=[っりるら])|のぼ(?=[っりるら]))(?=[ぁ-んァ-ヶ])|はい(?=[っッるりられ]|ろう))")
# With へ only: 向かう (Xに向って is facing), 上る (食膳に上る), 走る (思想に走る), 参る as 「参った」 (疲れて参った).
MOVE_TO_VERBS_HE = r"(?:(?:向(?!け)|上(?!げ)|走|参|駈|駆|馳|出(?!し|さ|す|せ|来)|近[づ付]|躍り[出で]|[駈駆馳]け?出|飛び?出|[廻回](?=[っりるら])|歩(?=[いきくけ])|歩み寄|進(?=[んまみむめ])|通(?=[っりるら])|漕ぎ出|漕ぎ寄|押し上が|押し寄|飛び?込|とび込|忍び入|忍び込|曲(?=[っがりる])|隠れ|移転し|疎開し|避難し|踊り出|逃げ(?=[てた])|迂回し|迂曲し)(?=[ぁ-ん])|で(?=[たて])|出(?=、)|引き?[上揚]げ(?=[てたる、])|(?![浮映響伝流差射届聞見知思言書読向投持置集寄繙惹伸舞浸働実吹])[一-龥]{1,2}[ぁ-ん]{0,2}?[てで](?:行|往|来|ゆ[かきくけ]|い[っかきくけこ]|くる|き[たて]))"  # v15: Xへ V-て行く／来る (溯って行った・漕いで行った・運んで行った)  # v7: 近づいた・躍りでて・道へでて  # v6: 縁側へ出た・井戸へ駈けて行った
# Place words that are not places: times / periods, adjectival -的, a person with an honorific.
# v6: positional nouns that make a place after Xの (部屋の前・門の外・茶の間・敷居の上・表の方)
# v7: single-kanji places that Xを出る may take (家を出る・門を出た)
# v8: paths walked down, not places left (階段を降りた・梯子を下りて)
PATH = ("階段", "梯子", "梯子段", "石段", "石階", "段々", "坂", "坂道")
PLACE1 = {"庭", "室", "家", "門", "宿", "城", "寺", "店", "村", "町", "港", "駅", "里", "京", "館", "寮", "庵", "島", "船"}
POSITION = {"所", "処", "許", "前", "外", "上", "下", "中", "内", "間", "奥", "裏", "後", "傍", "側", "辺", "先", "方"}
NOT_PLACE_END = ("期", "季", "節", "的", "先生", "さん", "様", "君", "見学", "時代")
SCHOOL = ("学校", "大学", "学院", "女学校", "中学", "帝大", "東大", "早大", "京大", "文科", "法科", "医科", "理科", "工科", "学部", "師範")  # Xを出る = to graduate (v5: 帝大・文科 …)
MOVE_FROM_VERBS = r"(?:(?:出(?!し|さ|す|せ)|発(?=[っちつた])|去|離(?!し|さ)|立ち去|引き払|引払)(?=[ぁ-ん])|後にし|で(?=[たて][^らま])|[降下]り(?=[たてる]))"  # v8: 二階を降りた  # v7: 家をでた  # 発つ, not 発する
# Time words that the kanji run before a place may carry (その夜家へ帰る → 家).
TIME_PREFIX = ("到頭", "一人", "二人", "早速", "無事", "一旦", "直ちに", "今夜", "今朝", "今日", "昨夜", "昨日", "明日", "翌日", "当日", "翌朝", "今", "夜", "朝", "昼", "晩", "後", "再", "又", "皆", "一同", "時々", "前")
TIME_LIKE = TIME_PREFIX + ("時", "瞬間", "日", "際", "頃", "途端", "度")
COUNTER_WORD = re.compile(r"[一二三四五六七八九十百千幾何数]+[度回人日時年月間通遍杯枚本]$")  # 一度・二人 …
SENT_END = re.compile(r"[。！？!?」』\n]")
MAX_PERSON_CANDIDATES = 60
MAX_MOVES_PER_SCENE = 6

# v2 (2026-12-09): narrator words, quoted speech and non-actual verb endings.
# First-person words that name the narrator in narration (outside 「」). A ledger character may carry `pronouns`
# (words that refer to it as a subject in narration, e.g. [自分] or [彼]); a first-person word makes that character the
# narrator, who is also the default subject of a narration sentence that names nobody else.
FIRST_PERSON = ("自分", "私", "僕", "余", "俺", "吾輩", "わたくし", "わたし", "あたし", "ぼく", "おれ", "わし")
THIRD_PERSON = ("彼", "彼女")
NARRATOR_MIN = 5  # narrator candidate: first-person word used as a subject in narration at least this often
NARRATOR_KEY = "cand:語り手"
PRONOUN_NEXT = "はがもの"
PRONOUN_OK_PREV = "日夜朝晩時年月頃度今昨"  # a time word right before: ある日私は
PRONOUN_BAD_NEXT = "女等ら方達共自身"  # 彼女・彼等・彼方 …
# Verb endings that make the move not (yet) happen in the scene: volition / conjecture, request / command, plan /
# purpose, wish, negation, condition, experience / habit. Checked on the kana right after the verb stem, up to the
# end of the clause. v4: the potential form in the negative (行かれなかった・帰れない・来られず).
NOT_ACTUAL = re.compile(
    r"^[こごそとのぼもろおよ]う(?:と|か|よ|じゃ|ぜ|や|$)|^(?:っ|い|ん)?[てで](?:み|お|ゆ|い|く)?[こごそとのぼもろおよ]う(?:と|か|よ|$)|ましょう|でしょう|だろう|[ろよこ]うか|まいか|まいと"
    r"|たまえ|なさい|下さい|ください|てくれ(?!た)|ておくれ|てちょうだい|^[けれえい]$|^[ろよ]$|^[るくつむぶう]な$"
    r"|つもり|^[るくつむぶうすぐ]ため|ことにな|ことにし|ことと|予定|かと思|ようと|うとし|うと思|うと考"
    r"|^[きぎしちにびみりい]?た(?:い|く(?!さ)|が[らりるっ])|てほし"
    r"|^[かがさたなばまらわこ]?(?:ない|なかっ|なく|ず|ぬ|ねば|なけれ)|^[きぎしちにびみりい]?ませ"
    r"|^[かがさたなばまらわこ]?れ(?:ない|なかっ|なく|ず|ぬ|ませ)|^られ(?:ない|なかっ|なく|ず|ぬ|ませ)"  # v4: 行かれなかった・来られない
    r"|^[^、。てで]?[るくうつむぶすぐ](?:こと|の[をはも](?!見(?!合)|待|眺|聞|認|感|知)|話|身|国道)"  # v5: 帰ることに決めた・行くのを見合せ・帰る身 (not 行く途中: a move under way)
    r"|たら(?:いい|よい|良い|好い)|^(?:っ|い|ん)?[てで]いたら"  # v5: 帰ったらいい・行っていたら
    r"|^[けげせてねべめれえ]ば|^っ?たらば|^[るくつむぶう]?なら|^(?:っ|い|ん)?[てで]も(?!ら|う)"
    r"|こと(?:が|も|は)(?:あ|な)|ものだ|ものであ|とか")
CLAUSE_END = re.compile(r"[、，,。！？!?」』\n]")
CLAUSE_SEP = re.compile(r"[、，,]")
# v3 (2026-12-09): habitual and figurative moves are not events of the scene.
# - a habit adverb (いつも・しばしば …, not いつもの) in the clause before the place with no verb between them
#   (いつも奥へ這入る; not いつも取り次いでくれている電話室へ)
# - ては・ことが多い・のが常 right after the verb; a conditional と followed by a habit adverb (はいると、いつも)
# - こと(が|も) + habit adverb + ある, or ことが多い, later in the sentence (入って…食べることもたびたびあった)
# - a simile right after the verb (往ったような・入ったように・来ているような)
HABIT_WORDS = r"いつも(?!の)|毎[日朝晩夜年週月度]|時々|時時|ときどき|しばしば|屡|たびたび|度々|度度|常に|いつでも|折々|折折|きまって|決って"
HABIT_BEFORE = re.compile(HABIT_WORDS)
HABIT_GAP_VERB = re.compile(f"[てで]|[るたいだ][{KANJI}{KATA}]")
HABIT_TAIL = re.compile(r"^(?:っ|い|ん)?[てで]は|こと(?:が|も)多|のが(?:常|例|習)"
                        r"|^[^、。]{0,4}?(?:たび|度に|度毎|たんび|ごとに|毎に)|^[^、。]{0,5}?ついで")  # v4: 登るたび・行ったついでに
HABIT_AFTER_COND = re.compile(f"[るうくつむぶすぐ]と[、，,]?(?:{HABIT_WORDS})")
HABIT_SENT = re.compile(f"こと(?:が|も)(?:(?:{HABIT_WORDS})(?:あ|多)|多)|方が多")
# v4 (2026-12-10): entering a school (小学へはいった・女学校へ上っていた) is enrolment, not a move, unless the
# verb goes on to て行く／て来る (学校へ入って行った); Xへ Yに行く／来る: Y is the purpose (天理様へ御礼に行って).
SCHOOL_ENTRY = ("学校", "小学", "中学", "大学", "女学校", "学院", "高校", "幼稚園", "学習院", "師範")
SCHOOL_ENTER_VERB = re.compile(r"(?:と|も|でも|まで)?(?:入|はい|這入|上)(?![^、。]{0,3}?[てで](?:行|往|ゆ|い[っくきかけこ]|来|く[るれ]|き[たてま]|こ))")
PURPOSE_VERB = re.compile(r"(?:行|往|来|出かけ|出掛|参)")
SIMILE_TAIL = re.compile(r"^[^、。]{0,5}?(?:よう[なにだで]|やう[なにだで]|如|ごと[くき]|みたい)")


def scene_texts(text: str, scenes: list) -> list[tuple[int, str]]:
    return [(sc["span"]["start"], text[sc["span"]["start"]:sc["span"]["end"]]) for sc in scenes]


def _word_before(s: str, end: int) -> str:
    """The kanji or katakana run (optionally with a leading お／御) that ends at `end`."""
    i = end
    if i > 0 and re.match(f"[{KANJI}]", s[i - 1]):
        while i > 0 and re.match(f"[{KANJI}]", s[i - 1]):
            i -= 1
    elif i > 0 and re.match(f"[{KATA}]", s[i - 1]):
        while i > 0 and re.match(f"[{KATA}]", s[i - 1]):
            i -= 1
    else:
        return ""
    w = s[i:end]
    if i > 0 and s[i - 1] in "お御" and len(w) <= 3:
        w = s[i - 1] + w
    return w


# v22 (U-007): marks for candidates that are probably not a person. The candidate set is unchanged.
UTTERANCE = (r"(?:(?:云|言)(?:っ(?!て[もは])|い(?:ま|な|出|かけ|つ)|わ(?!れ)|う(?=[。、」]|と))|答え|叫[ぶびん]|訊[くいきね]|尋ね"
             r"|呟[くいき]|囁[くいき]|怒鳴|頷[くいき]|うなず|笑[っいう]|思っ|考え[たてな]|泣[くいき]|黙っ|微笑|驚[いき]|立ち上が|首を)")
# Honorific-only forms of the sky (お星さま・お月様・お日さま・お天道様 style), not names.
SKY_STEMS = ("星", "月", "日", "天")


# Titles and nouns for people that follow a name (universal vocabulary).
PERSON_TITLE = r"(?:博士|教授|夫人|伯爵|男爵|公爵|氏|嬢|先生|医師|船長|警部|中尉|大尉|(?:という|と云う|といふ|と言う)(?:人|男|女|青年|少年|少女|娘|婦人|老人|学者|作家))"


def person_like(text: str, terms: list[str]) -> bool:
    """True when a term is used somewhere the way a person is: subject of an utterance or thought, named right after a
    quote, addressed inside a quote, followed by a body part, a title or a meeting verb, or part of a ・ name."""
    for t in terms:
        left = f"(?<![{KATA}])" if re.match(f"[{KATA}]", t[0]) else ""
        x = left + re.escape(t)
        if re.search(x + r"(?:は|も|が)、?[^。、「」\n]{0,14}?" + UTTERANCE, text) \
                or re.search("[」』](?:と、?)?" + x + "(?:は|が|も)", text) \
                or re.search("[「『。！？]" + x + "(?:！|!|？|よ[、。！」]|、(?=[^「『」』\n]*[」』]))", text) \
                or re.search(x + PERSON_TITLE, text) \
                or re.search("[ァ-ヴー]・" + x + "|" + x + "・[ァ-ヴー]", text) \
                or re.search(x + "(?:と|に)(?:会っ|逢っ|会い|逢い|話し)", text) \
                or re.search(x + r"(?:は|が)、?[^。、「」\n]{0,6}?(?:私|僕|彼|彼女)(?:に|を|へ)", text) \
                or re.search(x + "(?:は|が)、?「", text) \
                or re.search(x + "の(?:顔|頬|唇|肩|眼|手|声|心|父|母|妻|娘|夫)", text) \
                or re.search(x + "に(?:云っ|言っ|訊[いきく]|尋ね)", text):
            return True
    return False


def doubtful_person(text: str, name: str, aliases: list[str], evidence: list[str]) -> bool:
    ev = set(evidence)
    terms = [t for t in [name, *aliases] if t]
    if "katakana" in ev and ev <= {"katakana", "speech"}:
        return not person_like(text, terms)
    if ev == {"honorific"}:
        stems = set()
        for t in terms:
            for h in HONORIFICS:
                if t.endswith(h):
                    stems.add(t[:-len(h)].lstrip("お御"))
        return bool(stems & set(SKY_STEMS)) and not person_like(text, terms)
    return False


def person_candidates(text: str, known: set[str] | None = None) -> list[dict]:
    """Person candidates from the whole text. `known`: names / aliases already in the ledger (any status) are skipped."""
    known = known or set()
    forms: dict[str, Counter] = defaultdict(Counter)
    rule: dict[str, set] = defaultdict(set)
    # R1 honorific
    for m in re.finditer("|".join(map(re.escape, HONORIFICS)), text):
        suf = m.group(0)
        after = text[m.end():m.end() + 1]
        if re.match(f"[{KANJI}]", suf[-1]) and after and re.match(f"[{KANJI}]", after):
            continue  # 様子・君主 …
        if suf == "ちゃん" and after == "と":
            continue  # ちゃんと (properly)
        w = _word_before(text, m.start())
        if not w or w in NOT_PERSON or w.lstrip("お御") in NOT_PERSON or COUNTER_WORD.match(w):
            continue
        if len(w) == 1 and re.match(f"[{KANJI}]", w) and suf in ("様", "君", "氏", "殿"):
            continue  # 左様・同君 … single kanji + kanji honorific is usually a compound word
        if suf == "様" and w[-1] in NOT_PERSON:
            continue  # 模様・有様 at the end of a longer kanji run (恋愛模様 …)
        forms[w][w + suf] += 1
        rule[w].add("honorific")
    # R2 role nouns used as a subject / addressee
    for r in ROLE_NOUNS:
        for m in re.finditer(re.escape(r) + "(?=[はがもの、])", text):
            prev = text[m.start() - 1:m.start()]
            if prev and (re.match(f"[{KANJI}{KATA}]", prev) or (prev in "お御" and not r.startswith("お"))):
                continue  # part of a longer word
            forms[r][r] += 1
            rule[r].add("role")
    # R3 speech attribution: (」と|、) X は|が 言った
    for m in re.finditer(f"([{KANJI}]{{1,4}}|[{KATA}]{{2,8}})(?:は|が)(?:[^。」\\n]{{0,8}})[{SPEECH_VERBS}]", text):
        w = _word_before(text, m.start(1) + len(m.group(1)))
        if not w or w in NOT_PERSON or (w in NOT_PLACE and w not in SPEECH_ROLE_1):
            continue
        if len(w) < 2 and w not in SPEECH_ROLE_1:
            continue
        forms[w][w] += 1
        rule[w].add("speech")
    # R4 katakana word used as a subject
    for m in re.finditer(f"(?<![{KATA}])([{KATA}]{{3,10}})(?=[はがの])", text):
        w = m.group(1)
        forms[w][w] += 1
        rule[w].add("katakana")
    # R5 kanji word with a given-name ending, followed by a particle
    for m in re.finditer(f"(?<![{KANJI}])([{KANJI}]{{2,4}})(?=[はがのもとにを、])", text):
        w = m.group(1)
        if (not w.endswith(GIVEN_END) or any(w.endswith(c) for c in COMMON_WITH_GIVEN_END)
                or re.match("[一二三四五六七八九十百千幾何]", w)):
            continue  # 様子・段梯子 … end with a common word
        forms[w][w] += 1
        rule[w].add("name_form")
    # 爺 (from 爺さん) and the role noun 爺さん are one person
    for w in list(forms):
        for h in HONORIFICS:
            stem = w[:-len(h)]
            if w.endswith(h) and stem in forms and stem != w:
                forms[stem].update(forms.pop(w))
                rule[stem] |= rule.pop(w)
                break
    out = []
    stems = known | set(forms)
    for w, c in forms.items():
        if w in known or any(w + s in known for s in HONORIFICS):
            continue
        if any(w.startswith(t) and w[len(t):] in stems and len(w) - len(t) >= 2 for t in TIME_LIKE):
            continue  # その時葉子は → 時葉子 (a time word stuck to a known name)
        rules = rule[w]
        n = sum(c.values())
        need = 3 if rules <= {"role", "katakana", "name_form"} else 2
        if len(w) == 1 and rules == {"honorific"}:
            need = 3
        if n < need or (rules == {"katakana"} and n < 5):
            continue
        display = w
        if len(w) == 1 or (w[0] in "お御" and len(w) <= 2):
            honored = [f for f, _k in c.most_common() if f != w]
            display = honored[0] if honored else w
        aliases = [f for f in [w, *[f for f, _k in c.most_common()]] if f != display]
        aliases = list(dict.fromkeys(aliases))[:4]
        total = len(mention_spans(text, display, aliases))
        out.append({"name": display, "aliases": aliases, "evidence": sorted(rules), "count": max(total, n),
                    **({"doubtful": True} if doubtful_person(text, display, aliases, sorted(rules)) else {})})
    out.sort(key=lambda x: (-x["count"], x["name"]))
    # お雪 and 雪 → keep the form with お／御; その時葉子は → 時葉子 is dropped when 葉子 is a much more frequent candidate
    names = {x["name"] for x in out}
    count = {x["name"]: x["count"] for x in out}
    out = [x for x in out if ("お" + x["name"]) not in names and ("御" + x["name"]) not in names
           and not any(x["name"].endswith(v) and x["name"] != v and len(v) >= 2 and count[v] >= 3 * x["count"] for v in names)]
    return out[:MAX_PERSON_CANDIDATES]


def match_terms(name: str, aliases: list[str]) -> list[str]:
    """Terms used to find a person in a scene. A one-character name is only matched with an honorific."""
    terms = []
    for t in [name, *aliases]:
        t = (t or "").strip()
        if not t:
            continue
        if len(t) == 1 and t not in ROLE_NOUNS and t not in SPEECH_ROLE_1:
            terms.extend(t + h for h in HONORIFICS)
        else:
            terms.append(t)
    return sorted(set(terms), key=len, reverse=True)


def mention_spans(s: str, name: str, aliases: list[str]) -> list[tuple[int, int]]:
    """Mentions of the person in `s`, not inside a longer kanji / katakana word on the left."""
    spans = []
    taken = [False] * (len(s) + 1)
    for t in match_terms(name, aliases):
        for m in re.finditer(re.escape(t), s):
            a, b = m.start(), m.end()
            if any(taken[a:b]):
                continue
            prev = s[a - 1:a]
            if prev and t[0] not in "お御" and (
                (re.match(f"[{KANJI}]", t[0]) and re.match(f"[{KANJI}]", prev)) or
                    (re.match(f"[{KATA}]", t[0]) and re.match(f"[{KATA}]", prev))):
                continue
            nxt = s[b:b + 1]
            if re.match(f"[{KATA}]", t[-1]) and nxt and re.match(f"[{KATA}]", nxt):
                continue
            if len(t) == 1 and nxt and re.match(f"[{KANJI}]", nxt):
                continue  # 母 in 母親 …
            for k in range(a, b):
                taken[k] = True
            spans.append((a, b))
    return sorted(spans)


def quote_mask(s: str) -> list[bool]:
    """True inside 「…」 / 『…』 (brackets included). An unclosed quote ends at the line end (defensive)."""
    mask = [False] * len(s)
    depth = 0
    for i, ch in enumerate(s):
        if ch == "\n":
            depth = 0
        if ch in "「『":
            depth += 1
        mask[i] = depth > 0
        if ch in "」』" and depth > 0:
            depth -= 1
    return mask


def pronoun_spans(s: str, words: list[str], mask: list[bool]) -> list[tuple[int, int]]:
    """Narration (outside quotes) uses of words such as 自分 / 私 / 彼 followed by は・が・も・の."""
    spans = []
    for w in sorted({w for w in words if w}, key=len, reverse=True):
        for m in re.finditer(re.escape(w), s):
            a, b = m.start(), m.end()
            if mask[a] or any(x <= a < y for x, y in spans):
                continue
            nxt, prev = s[b:b + 1], s[a - 1:a]
            if not nxt or nxt not in PRONOUN_NEXT or (nxt in PRONOUN_BAD_NEXT):
                continue
            if prev and prev not in PRONOUN_OK_PREV and (re.match(f"[{KANJI}{KATA}]", prev) or (re.match("[ぁ-ん]", w[0]) and re.match("[ぁ-ん]", prev))):
                continue  # 公私・無私・あわたし … (ある日私は・その晩私は are kept)
            spans.append((a, b))
    return sorted(spans)


def person_spans(s: str, p: dict, mask: list[bool]) -> list[tuple[int, int]]:
    sp = mention_spans(s, p["name"], p.get("aliases", []))
    if p.get("pronouns"):
        taken = set(sp)
        sp = sorted(sp + [x for x in pronoun_spans(s, p["pronouns"], mask) if x not in taken
                          and not any(a <= x[0] < b for a, b in sp)])
    return sp


def narrator_candidate(text: str) -> tuple[str, int] | None:
    """The first-person word most used as a subject in narration, if used at least NARRATOR_MIN times and more
    often than 彼 / 彼女 as subjects."""
    mask = quote_mask(text)

    def subj(w):
        return sum(1 for a, b in pronoun_spans(text, [w], mask) if text[b:b + 1] in "はがも")
    best = None
    for w in FIRST_PERSON:
        n = subj(w)
        if n >= NARRATOR_MIN and (best is None or n > best[1]):
            best = (w, n)
    if best and best[1] <= sum(subj(w) for w in THIRD_PERSON):
        return None  # 彼は／彼女は dominate: a third-person narration (自分 is then a character's own word)
    return best


def presence(scene_list: list[tuple[int, str]], people: list[dict]) -> list[list[dict]]:
    """Per scene: [{key, count, first}] for each person mentioned (first = offset in the scene text). Pronouns of a
    person (narrator words) count only in narration. quoteOnly: every mention in the scene is inside 「」 (someone
    talked about, or only called by name), so the edit form does not pre-check the person. single: the only mention in
    the scene is not marked as a subject (は／が／も), so the edit form asks the author to check the person is there."""
    out = []
    for _start, s in scene_list:
        row = []
        mask = quote_mask(s)
        for p in people:
            sp = person_spans(s, p, mask)
            if sp:
                row.append({"key": p["key"], "count": len(sp), "first": sp[0][0],
                            **({"quoteOnly": True} if all(mask[a] for a, _b in sp) else {})})
                if len(sp) == 1 and not mask[sp[0][0]] and not SUBJECT_MARK.match(s, sp[0][1]):
                    row[-1]["single"] = True
        row.sort(key=lambda x: x["first"])
        out.append(row)
    return out


_PLACE = f"((?:[{KANJI}{KATA}]+の)?[{KANJI}{KATA}]{{1,8}}(?:の(?:なか|ほう|まえ|そと|うしろ|わき|そば|かげ|おく|真ん中|まん中|まんなか))?)"  # v14: 大川の真ん中  # v13: 部屋のなかへ
_GAP = r"(?:と|も|でも|まで|は)?"  # v12: 銭湯には往って来た
# v8: with へ, an adverb may stand before the verb (ツカツカと入って・そっと戻った・急いで帰った)
_ADV = r"(?:(?:[ァ-ヴ]{2,6}|[ぁ-ん]{2}り)と|そっと|すぐ(?:に)?|急いで|静かに|ずんずん|そろそろ|のこのこ|ゆっくり|まっすぐ|一散に|真直に|一足先に)?"
# v8: hiragana verbs after へ (家へかえった・土間へおりて・二階へのぼった・村へいった)
_HIRA_HE = r"(?:かえ[っるりら]|もど[っるりら]|おり[てたる]|のぼ[っるりら]|いっ[てた]|ゆ[くき]|はい[っる]|わた[っるりら]|ついた|つく(?![づりらる]))"
# v6: まで takes the へ verbs too (門の外まで走って出た); Xを這入る／くぐる is entering X (門を這入ると)
MOVE_RE = re.compile(_PLACE + r"(?:(へ|まで|迄)" + _GAP + _ADV + f"(?:{MOVE_TO_VERBS}|{MOVE_TO_VERBS_HE}|{_HIRA_HE})|(に)" + _GAP + MOVE_TO_VERBS
                     + r"|(を)(?:這入|はい(?=[っッるりら])|くぐ|潜(?=[っりるら])|訪[れね]|おとずれ|たずね|見舞(?=[っうわい]))(?=[ぁ-んァ-ヶ]))")  # v11: 部屋をおとずれて・新田家を見舞った  # v10: 丸山家を訪れた
# v6: Xから来る／帰る／出る … is a move from X (表の方から来ると)
FROM_RE = re.compile(_PLACE + r"(?:から|より)" + r"(?:(?:来|帰(?!し|さ)|戻(?!し|さ)|出(?!し|さ|す|せ|来)|下り|降り|上が|現れ|引き揚げ|引揚げ|飛び?出|[駈駆]け?出|逃げ出|抜け出)(?=[ぁ-んァ-ヶ]))")
LEAVE_RE = re.compile(_PLACE + r"を" + MOVE_FROM_VERBS)
# v11: Xに N が這入る — someone (not a known person) enters X (赤島家に賊が這入って)
INTRUDE_RE = re.compile(_PLACE + r"に" + f"[{KANJI}{KATA}]{{1,4}}(?:が|も)" + r"(?:這入|はい(?=[っる])|忍び込|忍び入|押し入|押入|入り込|現れ)(?=[ぁ-ん])")
# v11: things that move (水は … 流れ・柄が傷口から出ている・坑内から出る水は) are not a person's move
THING = ("水", "湯", "血", "涙", "汗", "煙", "湯気", "光", "風", "雲", "霧", "雨", "雪", "音", "声", "匂", "影", "柄", "刃", "弾", "火", "炎", "波", "噂", "手紙", "便り", "封筒", "電線", "灰", "端書", "葉書", "石", "匕首", "刀", "矢", "針", "釘")
THING_TOPIC = re.compile(f"(?<![{KANJI}{KATA}])({'|'.join(THING)})(?:は|が|も)")
THING_AFTER = re.compile(f"(?:[ぁ-ん]{{0,2}}[るたい])?({'|'.join(THING)})(?:は|が|も|の|を|[{KANJI}]{{1,2}}[いな]?[{KANJI}])")  # 来る煙臭い風
# v11: たずねる is also "ask" (工合をたずねた): Xをたずねる・見舞う keep X only when X ends with a place word
# v12: Xに出る is going out to X only for these X (外に出た・廊下に出て・東京に出た; not 新聞に出た・行動に出た・社会に出て)
# v13: Xに上る is climbing to X only for these X (屋上庭園に上ってきた・二階に上った; not 食膳に上る・話題に上った)
NI_UP_END = ("二階", "三階", "階上", "屋上", "庭園", "屋根", "山", "丘", "岸", "台", "櫓", "塔", "楼", "座敷", "縁側", "土手", "坂", "峠", "頂", "頂上", "壇", "舞台", "船", "陸", "部屋", "室")
NI_DE_END = ("上", "甲板", "外", "表", "庭", "廊下", "往来", "玄関", "縁側", "縁", "門口", "門", "通り", "露地", "路地", "街", "町", "広間", "座敷", "河岸", "岸", "浜", "道", "京", "都", "戸外", "前", "口", "場", "台所", "店", "室", "部屋", "間")
VISIT_PLACE_END = ("家", "宅", "邸", "寺", "院", "庵", "堂", "社", "館", "屋", "舎", "局", "署", "店", "宿", "室", "部屋", "所", "処", "町", "村", "国", "島", "城")
# v9: Xへ Yに行く — the purpose Y is dropped (v4) and X is the destination (温泉地へ遊びに出かけた)
PURPOSE_RE = re.compile(_PLACE + r"へ" + f"(?:[{KANJI}]{{1,4}}[ぁ-ん]?)に" + r"(?:行|往|来|出かけ|出掛|参|やって来)(?=[ぁ-ん])")
# v9: Xをくぐる is entering X only for a gate-like X (門をくぐった; not 銃火をくぐった・声の下をくぐって)
# v10: person words that Xを訪ねる may take (友達を訪ねた・杉山書記官を訪ねた)
PERSON_END = ("友達", "友人", "馴染", "作家", "書記官", "博士", "氏", "守", "医者", "医師", "主人", "夫人", "母", "父", "兄", "姉", "弟", "妹", "子", "女", "男", "人")
GATE = ("門", "戸", "口", "暖簾", "鳥居", "木戸", "垣", "橋", "トンネル", "隧道", "林", "森", "藪")
# v9: a sentence whose topic before the place is an animal is not a person's move (雀は樋竹の中へ這入った)
ANIMAL = ("雀", "鳥", "犬", "猫", "蝶", "虫", "魚", "燕", "鳩", "烏", "鶏", "蛇", "鼠", "牛", "狐", "狸", "猿", "蜂", "蛙", "鷹", "鶴", "雁", "ねずみ", "かっこう", "からす", "鴉", "ライオン", "虎", "熊", "馬")
ANIMAL_TOPIC = re.compile(f"[{KANJI}{KATA}ぁ-ん]*?(?:{'|'.join(ANIMAL)})(?:の(?:子|親|こども|お母さん|おっかさん))?(?:たち|共|ども)?(?:は|が|も)")  # v10: 狸の子は
# v8: Xから directly before a へ move in the same clause (配電室から線路伝いに詰所へ戻る); no comma, no verb ending between
FROM_BEFORE = re.compile(_PLACE + r"から(?=[^、。「」たるてだいうくすつぬむぶぐ]{0,14}$)")
# v19 (recall): passing a place, Sino arrival verbs, lodging. Except for へ, X must look like a place (GEO).
_GEO_SUFFIX = r"(?:州|洋|島|港|町|村|市|京|阪|駅|橋|川|河|海|湾|峡|山|峠|嶺|谷|野原|森|林|街|通り|道|路|地|国|県|郡|城|寺|宮|関|辻|坂|浜|岸|津|浦|丘|台|交叉点|交差点|病院|院|館|屋|宿|邸|宅|庁|署|荘|楼|園|堂|畔|崖|江戸|近江|日本)"
GEO = ((r"(?:(?:[%s]+の)?(?:[%s]{0,4}[ァ-ヴー]{2,10}|[%s]{0,7}" + _GEO_SUFFIX + "))")
       % (KANJI + KATA, KANJI, KANJI + KATA))
THROUGH_RE = re.compile(f"({GEO})を(?:経(?=て)|経由(?=し|、)|通過し|通り(?:過ぎ|すぎ|抜け|越し)(?=[てた、])|(?:通|渡|遡|さかのぼ)(?=っ[てた])|越え(?=[てた、]))")
_ARRIVE = r"(?:上陸|寄港|入港|到着|到達|帰着|帰還|帰国|赴任|着陸|入院|移住|転居|亡命|渡航|旅行)(?:し(?!な)|する(?!こと|つもり|予定|はず))"
ARRIVE_RE = re.compile(
    f"((?:{_PLACE[1:-1]})(?=へ)|{GEO}(?=に|まで|で|から))"
    f"(?:(?:へ|に|まで|にまで)(?:も|は)?{_ARRIVE}|(?:で|に)(?:一泊|宿泊|投宿)し|に(?:つ(?:いた|く(?=[。、と]))|達し(?=[た、てまぬ])|案内させ)|から上陸し)")
FROM_GEO_RE = re.compile(f"({GEO})から(?:引き?返し|引返し|出掛け|出かけ)(?=[ぁ-ん、])")
# conditions of the v19 patterns only (older patterns are unchanged): a seat, a side, a way home, a figure or a unit
NEW_NOT_PLACE = ("席", "テーブル", "テエブル", "椅子", "側", "寝台の上", "帰路", "家路", "筋道", "食道", "軍", "砂", "水底",
                 "ズム", "クライマックス", "オルガスム", "センチ", "キロ", "メートル")
NEW_HIRA = re.compile(r"へ(?:も|は)?(?:すぐ|そっと)?(?:ついた|つく|わた)")
SUBJECT_MARK = re.compile("(?:は|が|も)")
TOPIC = re.compile(f"[{KANJI}{KATA}]+(?:は|が)")  # 船は … a non-person topic; no default narrator subject


def _tail(s: str, end: int) -> str:
    t = s[end:end + 16]
    z = CLAUSE_END.search(t)
    t = t[:z.start()] if z else t
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in t)  # 往ッた → 往った


# v11 (2026-12-10): the match often ends inside the verb (離|れたくない, 行|ってごらんなされましたか),
# so these allow okurigana before the marker. A wish, a question, a condition or a denied plan is not a move of the scene.
NOT_ACTUAL_V11 = re.compile(
    r"^[ぁ-ん]{0,2}た(?:い|く(?!さ)|が[らりるっ])"  # 離れたくない・行きたがる
    r"|か(?:と|って)(?:聞|訊|問|尋|たず|き)|^[ぁ-ん]{0,6}(?:ました|です|ません)か$"  # 行ってごらんなされましたかと聞く (not 大阪へ行ったのか: the move happened)
    r"|さえすれば|さえ[すし]たら"  # 辿りつきさえすれば
    r"|^[ぁ-ん]{0,2}て(?:い|来|こ)?な(?:い|かっ|く)"  # v12: 外へは出ていなかった・はいって来ない
    r"|用意で|ではあるまい|^[ぁ-ん]{0,2}まい(?:けれど|が|$)|気[もが]しな|気になれな"  # 病院を見舞う気もしなかった  # 駆けつける用意ではあるまい
)


def not_actual(s: str, end: int) -> bool:
    t = _tail(s, end)
    if re.match(r"[ぁ-ん]{0,2}た(?:か)?と思[うえ](?:と|ば)", t):
        return False  # v11: 宿へ着いたかと思うと — "as soon as", the move happened
    return bool(NOT_ACTUAL.search(t) or NOT_ACTUAL_V11.search(t))


def enrolment_or_purpose(s: str, a: int, m: re.Match, place: str, particle: str) -> bool:
    """v4: 小学へはいった (enrolment) or 天理様へ御礼に行った (purpose before に, with a destination へ in the clause)."""
    after = m.start(1) + len(m.group(1)) + len(particle)
    if place.split("の")[-1].endswith(SCHOOL_ENTRY) and particle in ("へ", "に") and SCHOOL_ENTER_VERB.match(s, after):
        return True
    if particle == "に":
        c0 = max([a] + [x.end() for x in CLAUSE_SEP.finditer(s, a, m.start(1))])
        verb = re.sub(r"^(?:と|も|でも|まで)", "", s[after:m.end()])
        if PURPOSE_VERB.match(verb) and re.search(f"[{KANJI}{KATA}]へ", s[c0:m.start(1)]):
            return True
    return False


def habitual_or_figurative(s: str, a: int, start: int, end: int) -> bool:
    """v3: a habit (いつも奥へ這入る・行っては・はいると、いつも) or a simile (往ったような), not an event of the scene.
    a = sentence start, start = place start, end = end of the verb match."""
    c0 = max([a] + [x.end() for x in CLAUSE_SEP.finditer(s, a, start)])
    if HABIT_BEFORE.match(s, start):
        return True  # 毎日役所へ … a kanji habit adverb read as the head of the place
    for h in HABIT_BEFORE.finditer(s, c0, start):
        if not HABIT_GAP_VERB.search(s[h.end():start]):
            return True
    t = _tail(s, end)
    if HABIT_TAIL.search(t) or SIMILE_TAIL.search(t):
        return True
    k = re.match("[ぁ-ゖ]*", s[end:end + 16]).end()
    if k and HABIT_AFTER_COND.match(s, end + k - 2 if k >= 2 else end + k - 1):
        return True  # はいると、いつも …
    z = SENT_END.search(s, end)
    return bool(HABIT_SENT.search(s, end, z.start() if z else len(s)))


def _trim_place(p: str) -> str:
    p = re.sub(r"^[一-龥]{1,4}以来(?=[一-龥])", "", p)  # v14: 戦争以来伊東 → 伊東
    p = re.sub(r"^(?:[一二三四五六七八九十数幾]+[軒歩膝日])+(?=[一-龥])", "", p)  # v13: 二歩三歩前 → 前  # v12: 一歩村の外 → 村の外, 二三軒の旅館 → 旅館
    p = re.sub(r"^[ァ-ヴ]{2,5}リ(?=[一-龥])", "", p)  # v10: ヒョッコリ応接間 → 応接間
    p = re.sub(r"^[一二三四五六七八九十幾数]+[度回](?=[^目])", "", p)  # 一度田舎 → 田舎
    if "の" in p and re.fullmatch("[一二三四五六七八九十百千〇0-9０-９数幾]+[里町丁間尺寸年月日時度回人つ個本分歳才番号哩粁米]?", p.split("の")[0]):  # v12: not 六郷川尻の方
        p = p.split("の")[-1]  # 十五里の江戸 → 江戸
    for t in TIME_PREFIX:
        if p.startswith(t) and len(p) > len(t) and "の" not in p[:len(t) + 1]:
            return p[len(t):]
    return p


HIRA_POS = ("真ん中", "まん中", "まんなか", "なか", "ほう", "まえ", "そと", "うしろ", "わき", "そば", "かげ", "おく")
CONTAINER_END = ("封筒", "雰囲気", "袋", "箱", "瓶", "壜", "手", "懐", "空気", "心", "胸", "頭", "腕", "掌")


def _place_ok(p: str, particle: str) -> bool:
    core = p.split("の")[-1]
    if core in HIRA_POS:  # v13: 部屋のなか; not 封筒のなか・手のなか・雰囲気のなか
        head = p[:-len(core) - 1].split("の")[-1]
        if not head or head in NOT_PLACE or head.endswith(CONTAINER_END):
            return False
    if core.endswith("生活") or core.endswith(NOT_PLACE_END):
        return False  # 新生活に入る・梅雨期に入る・先生に来て …
    if core.endswith("頃"):
        return False  # v8: 夏頃まで (a time)
    if particle == "を" and core.endswith(SCHOOL) and not ("の" in p and core in POSITION):  # v7: 熊笹の中を出た
        return False  # 学校を出る (graduate)
    if "何" in p or re.match("[ァィゥェォッャュョヮー]", p) or re.fullmatch(f"[{KATA}]", core):
        return False
    if p in NOT_PLACE and not (p == "外" and particle in ("へ", "に")):  # v8: 外へ出た
        return False
    if core in NOT_PLACE and not (p == "外" and particle in ("へ", "に")):
        head = p.split("の")[0]
        if not ("の" in p and core in POSITION and head not in NOT_PLACE):
            return False  # v6: 部屋の前・門の外・茶の間・敷居の上 stay (a positional noun after a place)
    if re.fullmatch(f"[{KANJI}]", core) and particle not in ("へ", "まで") and not (particle in ("を", "から") and (core in PLACE1 or ("の" in p and core in POSITION)))             and not (particle == "に" and "の" in p and core in PLACE1 and core != "門")             and not (particle == "に" and p in ("外", "表", "庭", "都", "京"))             and not (particle == "に" and "の" in p and core == "上"):  # v12: 外に出ても・表に出て  # v11: 寡婦の家に持ちゆきて (not 孔子の門に入った: became a disciple)
        return False  # 見に行く・気に入る … a single kanji before に is rarely a place
    if re.fullmatch(r"[一二三四五六七八九十百千〇0-9０-９]+(?:[時日月年度回人つ個本分歳才里町間]|度目|回目)?", core):
        return False  # 二時に来る … (二階 is a place)
    return True


def moves(scene_list: list[tuple[int, str]], people: list[dict], cap: int | None = MAX_MOVES_PER_SCENE,
          dropped: list | None = None) -> list[list[dict]]:
    """Per scene: move candidates {kind: to|from, place, subject (key or None), excerpt, offset}, the first `cap` in
    text order (None: all). dropped (U-002 fixes15, display only): if given, gets per scene the places a move pattern
    matched outside quotations that the checks then left out, in text order."""
    out = []
    narrator = next((p["key"] for p in people if set(p.get("pronouns") or []) & set(FIRST_PERSON)), None)
    for _start, s in scene_list:
        mask = quote_mask(s)
        mentions = []
        for p in people:
            for a, b in person_spans(s, p, mask):
                mentions.append((a, b, p["key"]))
        mentions.sort()
        person_terms = {t for p in people for t in [p["name"], *p.get("aliases", [])]}
        row, seen, raw = [], set(), []
        for kind, rx in (("to", MOVE_RE), ("to", PURPOSE_RE), ("to", INTRUDE_RE), ("from", LEAVE_RE), ("from", FROM_RE),
                         ("to", THROUGH_RE), ("to", ARRIVE_RE), ("from", FROM_GEO_RE)):  # v19
            for m in rx.finditer(s):
                if rx in (THROUGH_RE, ARRIVE_RE, FROM_GEO_RE) and any(abs(x["offset"] - m.start()) < 1 or x["offset"] <= m.start() < x["offset"] + len(x["place"]) for x in row):
                    continue  # v19: already taken by an older pattern
                place = _trim_place(m.group(1))
                if not mask[m.start()] and place not in person_terms:
                    raw.append((m.start(), place))
                particle = (m.group(2) or m.group(3) or m.group(4)) if rx is MOVE_RE else {FROM_RE: "から", PURPOSE_RE: "へ", INTRUDE_RE: "に", FROM_GEO_RE: "から"}.get(rx, "を")
                if rx is ARRIVE_RE:
                    particle = re.match("へ|にまで|まで|に|で|から", s[m.end(1):]).group(0).replace("にまで", "に")
                particle = "まで" if particle == "迄" else particle  # v11: 玄関迄出て
                if not _place_ok(place, particle) or place in person_terms or place.split("の")[-1] in person_terms:
                    continue  # 庸三に寄り添う … a person is not a place
                if place.endswith(NEW_NOT_PLACE) and (rx in (THROUGH_RE, ARRIVE_RE, FROM_GEO_RE)
                                                      or (rx is MOVE_RE and NEW_HIRA.match(s, m.end(1)))):
                    continue  # v19: 席へつく・帰路についた・クライマックスに達した
                if mask[m.start()] or not_actual(s, m.end()):
                    continue  # quoted speech; 行こう・帰れ・行くつもり・行かない …
                z0 = SENT_END.search(s, m.end())
                seg = s[m.end():z0.start() if z0 else len(s)]
                if re.match(r"[ぁ-ん]{0,3}て、", seg) and re.search(r"(?<![っ])(?:たい(?!へん|てい|そう|した|して|がい)|たかっ|たく(?!さ)|つもり|ようと|うと思)", seg):
                    continue  # v13: 東京に出て、音楽家になりたい — a wish across the comma
                # sentence that holds the match; the subject is the last person marked with は／が／も before the place
                a = max((x.end() for x in SENT_END.finditer(s, 0, m.start())), default=0)
                if particle == "を" and rx is MOVE_RE and re.match(r"を(?:訪|おとずれ|たずね|見舞)", s[m.end(1):]) and place.split("の")[-1].endswith(PERSON_END):
                    continue  # v10: 友達を訪ねた — a person visited, not a place
                if particle == "に" and rx is MOVE_RE and re.match(r"に(?:は|も|でも)?(?:上|のぼ)(?!が|り込|りこ)", s[m.end(1):]) and not place.endswith(NI_UP_END):
                    continue  # v13: 食膳に上る・話題に上った — not climbing
                if particle == "に" and rx is MOVE_RE and re.match(r"に(?:は|も|でも)?出(?!かけ|掛|懸)", s[m.end(1):]) and not place.endswith(NI_DE_END) and not (re.fullmatch(GEO, place) and re.match(r"に(?:は|も)?出で(?![きくな])", s[m.end(1):])):
                    continue  # v12: 新聞に出た・行動に出た — appearing, not going out
                if particle == "を" and rx is MOVE_RE and re.match(r"を(?:たずね|見舞)", s[m.end(1):]) and not place.endswith(VISIT_PLACE_END):
                    continue  # v11: 工合をたずねた — asking, not visiting
                if particle == "を" and rx is MOVE_RE and re.match(r"を(?:くぐ|潜)", s[m.end(1):]) and not place.endswith(GATE):
                    continue  # v9: 銃火をくぐった — figurative
                if ANIMAL_TOPIC.search(s, a, m.start(1)) and not any(a <= ma < m.start(1) for ma, _mb, _k in mentions):
                    continue  # v9: 雀は … へ — an animal moves
                th = THING_TOPIC.search(s, a, m.start(1))
                if th and th.group(1) in person_terms:
                    th = None  # v12: 雪 may be a person's name
                if th and re.search(r"[、を]|て|と思|ので", s[th.end():m.start(1)]):
                    th = None  # 水が十日ぐらい続くだろうと思ってまた書斎へ帰った — the thing is in another clause
                if rx is INTRUDE_RE and any(t in s[m.end(1) + 1:m.end()] for t in THING):
                    th = True  # 最後の部分に刃がはいる
                if (th and not any(a <= ma < m.start(1) for ma, _mb, _k in mentions)) or ((ta := THING_AFTER.match(s, m.end())) and ta.group(1) not in person_terms):
                    continue  # v11: 柄が傷口から出ている・坑内から出る水は — a thing moves
                if rx is LEAVE_RE and place.endswith(PATH) and re.match(r"を[降下]り", s[m.end(1):]):
                    continue  # v8: 階段を降りる — a path, not a place left
                if habitual_or_figurative(s, a, m.start(1), m.end()):
                    continue  # いつも奥へ這入る・行っては・往ったような …
                if place.split("の")[-1] in POSITION and re.match(r"(?:へ|まで)(?:と|も|でも)?向", s[m.start(1) + len(m.group(1)):]):
                    continue  # v6: 母の方へ向いた — turning to face, not a move
                if enrolment_or_purpose(s, a, m, place, particle):
                    continue  # 小学へはいった・天理様へ御礼に行った
                subj = None
                for ma, mb, key in mentions:
                    if a <= ma and mb <= m.start(1) and SUBJECT_MARK.match(s, mb):
                        subj = key
                c0 = max([a] + [x.end() for x in CLAUSE_SEP.finditer(s, a, m.start(1))])
                if subj is None and narrator and not TOPIC.search(s, c0, m.start(1)):
                    subj = narrator  # narration sentence with no other subject: the narrator moves
                k = (kind, place, subj)
                if k in seen:
                    continue
                seen.add(k)
                z = SENT_END.search(s, m.end())
                z = z.end() if z else len(s)
                ex = s[a:z].strip()
                if len(ex) > 80:
                    lo = max(a, m.start() - 40)
                    ex = ("…" if lo > a else "") + s[lo:m.end() + 20].strip() + "…"
                row.append({"kind": kind, "place": place, "subject": subj, "excerpt": ex, "offset": m.start()})
                if rx is MOVE_RE and particle == "へ":
                    # v8: Xから … Yへ戻る — X is left; nothing verb-like may stand between Xから and Y
                    f = FROM_BEFORE.search(s, a, m.start(1))
                    if f:
                        fp = _trim_place(f.group(1))
                        if _place_ok(fp, "から") and fp not in person_terms and fp != place and ("from", fp, subj) not in seen:
                            seen.add(("from", fp, subj))
                            row.append({"kind": "from", "place": fp, "subject": subj, "excerpt": ex, "offset": f.start()})
        row.sort(key=lambda x: x["offset"])
        out.append(row[:cap])
        if dropped is not None:
            kept = {x["place"] for x in row}
            d = []
            for _o, w in sorted(raw):
                if w not in kept and w not in d:
                    d.append(w)
            dropped.append(d)
    return out


MAX_PLACE_WORDS = 20
# U-002 (2026-12-17), display only: 心地 is not a place; a word followed by する・した・して is a verbal noun (上京する・下山した).
NOT_PLACE_WORD = {"心地", "沢山", "澤山", "仰山", "通り"}
# 2026-12-17 b: その通り・例の通り・詞の通り (as said), not a street.
AS_SAID_END = re.compile(r"(?:^[其此例]|の)通り$")
VERBAL_NOUN_NEXT = re.compile(r"(?:する|した|して|しよう|しな)")
# Display only (the 場面注釈 view): place-like words that no move candidate covers. Candidates are not changed.
# U-002 (fixes13): the list also takes 場・室・堀・沼 (停車場・茶の室・横堀・津田沼); GEO for the move rules is unchanged.
_PLACE_WORD_SUFFIX = _GEO_SUFFIX[:-1] + "|場|室|堀|沼)"
PLACE_WORD = re.compile(r"(?:[%s]+の)?[%s]{0,7}" % (KANJI + KATA, KANJI) + _PLACE_WORD_SUFFIX + f"(?![{KANJI}々])")


def place_words(s: str, taken: set[str], person_terms: set[str], cap: int = MAX_PLACE_WORDS) -> list[str]:
    """Place-like words (kanji + a place suffix, e.g. 博物館・隅田川の橋) outside quotations, first appearance order,
    skipping places already offered as moves, person names and one-character words."""
    mask = quote_mask(s)
    out: list[str] = []
    for m in PLACE_WORD.finditer(s):
        if mask[m.start()]:
            continue
        w = _trim_place(m.group(0))
        if len(w) < 2 or w in out or w in taken or w in person_terms or not _place_ok(w, "へ") or w in NOT_PLACE_WORD or AS_SAID_END.search(w) \
                or VERBAL_NOUN_NEXT.match(s, m.start() + len(m.group(0))):
            continue
        out.append(w)
        if len(out) >= cap:
            break
    return out


def suggest(text: str, scenes: list, ledger_people: list[dict] | None = None, known_names: set[str] | None = None) -> dict:
    """ledger_people: confirmed characters [{id, name, aliases}]; known_names: every name / alias in the ledger (any
    status), so rejected names are not proposed again."""
    ledger_people = ledger_people or []
    known = set(known_names or set())
    for c in ledger_people:
        known.add(c["name"])
        known.update(c.get("aliases") or [])
    cands = person_candidates(text, known)
    people = [{"key": c["id"], "name": c["name"], "aliases": c.get("aliases") or [], "confirmed": True,
               **({"pronouns": c["pronouns"]} if c.get("pronouns") else {})} for c in ledger_people]
    taken = {w for c in ledger_people for w in c.get("pronouns") or []}
    nar = narrator_candidate(text)
    if nar and not taken & set(FIRST_PERSON) and NARRATOR_KEY[5:] not in known:
        people.append({"key": NARRATOR_KEY, "name": NARRATOR_KEY[5:], "aliases": [], "pronouns": [nar[0]],
                       "confirmed": False, "evidence": ["narrator"], "count": nar[1]})
    for k, c in enumerate(cands, 1):
        people.append({"key": f"cand:{c['name']}", "name": c["name"], "aliases": c["aliases"], "confirmed": False,
                       "evidence": c["evidence"], "count": c["count"],
                       **({"doubtful": True} if c.get("doubtful") else {})})
    sl = scene_texts(text, scenes)
    dropped: list = []
    found = moves(sl, people, cap=None, dropped=dropped)
    return {"version": VERSION, "people": people, "presence": presence(sl, people),
            "moves": [r[:MAX_MOVES_PER_SCENE] for r in found], "movesExtra": [r[MAX_MOVES_PER_SCENE:] for r in found],
            "placeDropped": dropped}


def examples(text: str, person: dict, n: int = 2, width: int = 18) -> list[str]:
    """Up to n short snippets around the first mentions (shown with a person candidate in the 編集 tab)."""
    out = []
    for a, b in mention_spans(text, person["name"], person.get("aliases", []))[:n]:
        out.append(text[max(0, a - width):b + width].replace("\r", "").replace("\n", " "))
    return out


def narration_examples(text: str, words: list[str], n: int = 2, width: int = 18) -> list[str]:
    """Snippets where a narrator word is the subject in narration (shown with the narrator candidate)."""
    mask = quote_mask(text)
    sp = [x for x in pronoun_spans(text, words, mask) if text[x[1]:x[1] + 1] in "はがも"][:n]
    return [text[max(0, a - width):b + width].replace("\r", "").replace("\n", " ") for a, b in sp]


MAX_PLACE_DROPPED = 12
# U-002 (2026-12-17 b): in old kana a verb ends in へ (考へる・答へた・間違へ・堪へがたい・思へば・狙へども); a へ followed
# by a verb ending is not the particle.
_KANA_HE = r"へ(?![るれろたてずぬばどがらさん]|ま[すせしで])"
# U-002 (fixes15), display only: a word before a motion particle or verb, looser than the move rules (八幡を過ぎ・
# 門内へ駆込んで・馬車に乗り・宿を立った). Candidates are not changed.
LOOSE_MOVE = re.compile(_PLACE + r"(?:(?:" + _KANA_HE + r"|まで|迄)(?!の)|(?:から|より)(?=[^、。]{0,12}(?:へ|に|まで|を))"
                        r"|を(?=(?:過ぎ|すぎ|経|經|通|出|立|発|發|越|渡|抜け|拔け|下|降|後に|訪|たず|たづ|尋ね|上が|あが|まわ|まは|廻|巡))"
                        r"|に(?=(?:乗|乘|着|入|這入|はい[っる]|はひ|上が|戻|歸|帰|来|來|行|往|出(?!し|さ|す|せ|来|來)|移|泊|一泊|投|宿|滞在|立寄|寄)))")  # 2026-12-17 b: old kanji 乘・歸・來・經・發・拔


LOOSE_FROM = re.compile(r"(?:から|より)|を(?:出|立|発|後に|下|降)")


def loose_places(s: str, taken: set[str], person_terms: set[str]) -> list[dict]:
    """{place, kind} in text order, outside quotations; kind is from after から／より／を出る・を立つ, else to."""
    mask = quote_mask(s)
    out: list[dict] = []
    for m in LOOSE_MOVE.finditer(s):
        if mask[m.start()]:
            continue
        w = _trim_place(m.group(1))
        if any(x["place"] == w for x in out) or w in taken or w in person_terms or w.split("の")[-1] in person_terms:
            continue
        out.append({"place": w, "kind": "from" if LOOSE_FROM.match(s, m.end(1)) else "to"})
    return out


MIN_DROPPED_LEN = 2
# fixes16: demonstratives and time words before へ・まで・から are not places (何処へ・茲へ・其の日から・紅葉の頃まで).
NOT_DROPPED = {"何処", "茲", "此所", "其所", "彼所", "何時", "是", "此", "其", "今日", "明日", "昨日", "今夜", "今朝",
               # 2026-12-17 b: old-form demonstratives (此處へ・其處で・何方迄)
               "此處", "其處", "彼處", "何處", "此方", "其方", "彼方", "何方", "爰", "此邊", "其邊",
               # time and quantity words (夕方まで・先刻まで・一所に行く・一杯に)
               "夕方", "朝方", "先刻", "先程", "早目", "一所", "一緒", "一杯", "双方", "散々"}
NOT_DROPPED_END = re.compile(r"(?:頃|日|時|晩|朝|夜|年|月|為|事|物|達|等|衆|様|さん)$")


def _dropped_ok(w: str) -> bool:
    """fixes16: keep a listed word only if it can be a place: 2 characters or more, not a NOT_PLACE word, not a
    demonstrative or a time word."""
    return (len(w) >= MIN_DROPPED_LEN and w not in NOT_PLACE and w not in NOT_DROPPED
            and not NOT_DROPPED_END.search(w))


def _place_lists(body: str, sugg: dict, i: int, person_terms: set[str]) -> dict:
    """placeWords (place suffix words) and placeDropped (U-002 fixes15: places a move pattern matched but the checks
    left out). Neither repeats a move candidate; placeWords does not repeat placeDropped."""
    taken = {m["place"] for f in ("moves", "movesExtra") for m in sugg[f][i]}
    words = [w for w in (sugg.get("placeDropped") or [[]] * (i + 1))[i] if w not in taken]
    loose = loose_places(body, taken, person_terms)
    kind = {x["place"]: x["kind"] for x in loose}
    drop = [{"place": w, "kind": kind.get(w, "to")} for w in words]
    drop += [x for x in loose if x["place"] not in words]
    drop = [x for x in drop if _dropped_ok(x["place"])][:MAX_PLACE_DROPPED]
    return {"placeWords": place_words(body, taken | {x["place"] for x in drop}, person_terms), "placeDropped": drop}


def edit_payload(text: str, scenes: list, sugg: dict, has_machine: list[bool]) -> dict:
    """Data for the 場面注釈 view of the 編集 tab (machine candidates only; confirmed data comes from the ledger)."""
    scene_count = Counter(k["key"] for row in sugg["presence"] for k in row)
    quoted_count = Counter(k["key"] for row in sugg["presence"] for k in row if k.get("quoteOnly"))
    people = []
    for p in sugg["people"]:
        row = {"key": p["key"], "name": p["name"], "aliases": p["aliases"], "confirmed": p["confirmed"], "scenes": scene_count[p["key"]]}
        if p.get("pronouns"):
            row["pronouns"] = p["pronouns"]
        if not p["confirmed"]:
            ex = narration_examples(text, p["pronouns"]) if p["key"] == NARRATOR_KEY else examples(text, p)
            row.update({"evidence": p["evidence"], "count": p["count"], "examples": ex,
                        "quoteOnly": 0 < quoted_count[p["key"]] == scene_count[p["key"]],
                        "doubtful": bool(p.get("doubtful"))})
        people.append(row)
    person_terms = {t for p in sugg["people"] for t in [p["name"], *p.get("aliases", [])]}
    out = []
    for i, sc in enumerate(scenes):
        body = text[sc["span"]["start"]:sc["span"]["end"]]
        head = body.replace("\r\n", "\n").replace("\r", "\n").strip().replace("\n", " ")[:60]
        out.append({"n": i + 1, "head": head, "machine": bool(has_machine[i]),
                    "present": [x["key"] for x in sugg["presence"][i]], "counts": {x["key"]: x["count"] for x in sugg["presence"][i]},
                    "quoted": [x["key"] for x in sugg["presence"][i] if x.get("quoteOnly")],
                    "single": [x["key"] for x in sugg["presence"][i] if x.get("single")],
                    **{f: [{k: m[k] for k in ("kind", "place", "subject", "excerpt")} for m in sugg[f][i]]
                       for f in ("moves", "movesExtra")},
                    **_place_lists(body, sugg, i, person_terms)})
    return {"version": sugg["version"], "people": people, "scenes": out}


def load_work(work: str, data_root=None) -> tuple[str, list]:
    d = (Path(data_root) if data_root else HERE / "data") / work
    raw = (d / "text.txt").read_bytes().decode("utf-8")
    scenes = json.loads((d / "diagnose.json").read_text(encoding="utf-8"))["scenes"]
    return align_text_to_scene_spans(raw, scenes), scenes


if __name__ == "__main__":
    argv = sys.argv[1:]
    root = argv[argv.index("--data-root") + 1] if "--data-root" in argv else None
    text, scenes = load_work(argv[0], root)
    people = []
    if "--ledger" in argv:
        import build_viewer
        people = build_viewer.load_author_ledger(Path(argv[argv.index("--ledger") + 1]))["characters"]
    print(json.dumps(suggest(text, scenes, people), ensure_ascii=False, indent=1))
