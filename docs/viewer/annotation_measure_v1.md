# 注釈候補の適合率・再現率の測り方 v1（ロードマップ v3 段D、2026-12-11）

作者が確定した場面注釈を正解にして、`scripts/viewer/annotation_suggest.py` の候補を測る。対象は公開テキストだけ。

## 1. 準備（PowerShell）
常用と測定に使う main のチェックアウトを作る（最初の1回）。`C:\dev\usir` 本体は古いブランチのままなので使わない。

```powershell
git -C C:\dev\usir worktree add --detach C:\dev\usir-main origin/main
```
更新するとき:
```powershell
git -C C:\dev\usir-main fetch origin
```
```powershell
git -C C:\dev\usir-main checkout --detach origin/main
```

## 2. 3作品を取り込む
- データ置き場はリポジトリの外の `C:\dev\usir-works`（バックアップは無い。台帳 `characters.yaml` が正解データになる）。
- 内蔵9作品は使わない（機械注釈があり、画面に候補が出ない）。
- nishiki は `diagnose` を持つビルドを指定する。`C:\dev\nishiki\target\release\nishiki.exe`（2026-11-11）には `diagnose` が無い。

```powershell
cd C:\dev\usir-main; python scripts/viewer/viewer_cli.py import <本文.txt> --data-root C:\dev\usir-works --work <作品ID> --nishiki C:\dev\nishiki-mainint\target\release\nishiki.exe --title "<題名>" --serve
```
Shift_JIS の本文には `--encoding cp932` を付ける。開き直すときは次のとおり。

```powershell
cd C:\dev\usir-main; python scripts/viewer/viewer_cli.py serve <作品ID> --data-root C:\dev\usir-works
```

## 3. 確定する（編集タブ「場面注釈」）
1. その作品に出る人物を全部登録する。候補に無い人物も足す。語り手には「地の文で指す語」（私 など）を付ける。
2. 場面ごとに本文を読み、登場人物と移動を直してから確定する。候補に無いものを足し、違うものを外す。誰もいない・移動が無い場面も「なし」で確定する。
3. **「登場人物の候補を一括確定」は使わない。** 候補がそのまま正解になり、数値が高く出る。
- 登場人物と移動は別々に数える。確定していない側は数えない。作品の途中まででも測れる。
- 不具合・要望・手間に気づいたら `F:\マイドライブ\Claude-Sync\relay\USAGE_NOTES.md` に1行で書く。

## 4. 測る
```powershell
cd C:\dev\usir-main; python scripts/viewer/measure_annotations.py <作品ID1> <作品ID2> <作品ID3> --data-root C:\dev\usir-works --out C:\dev\usir-works\measure.json
```
同じ正解で v15（v19 の merge 前、73b58dd）と比べる場合は、先に旧版を取り出す。

```powershell
cmd /c "git -C C:\dev\usir-main show 73b58dd:scripts/viewer/annotation_suggest.py > C:\dev\usir-works\annotation_suggest_v15.py"
```
```powershell
cd C:\dev\usir-main; python scripts/viewer/measure_annotations.py <作品ID1> <作品ID2> <作品ID3> --data-root C:\dev\usir-works --module C:\dev\usir-works\annotation_suggest_v15.py
```

## 5. 指標の定義

| 指標 | 候補 | 正解 | 一致 |
|---|---|---|---|
| 人物一覧 | 台帳なしで作った人物候補（「語り手」を含む。v22 の「人物でない可能性」の印が付いた候補も、一覧に出るので数える） | 台帳の確定した人物 | 名前か別名が同じ。1対1 |
| 登場 | 確定した人物を渡して作る | `present` | 場面と人物 id。会話文（「」『』）の中にしか名前が出ない人物は候補に数えない（画面で初期チェックが付かないため。v20 から）。未登録の候補は数えない（人物一覧の側で数える） |
| 移動 | 同上。画面に出る分（1場面6件まで） | `moves` | 種類（行き先／出た場所）が同じで、場所の一方が他方を含む。1対1 |
| 移動の主語 | 一致した移動 | 正解に主語があるもの | 人物 id が同じ |

## 6. 限界（数値を書くときに併記する）
- 候補を見ながら確定するので、見落としは正解からも抜ける。再現率は高めに出る。
- 場所は包含一致なので、部分的な一致も的中になる。
- 正解は1名が作る。作品の選び方で値が変わる。
