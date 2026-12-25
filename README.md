# USIR (Universal Stylistic Invariant Representations / Universal Style Genome)

文体計測・生成制御・スタイル監査（USIR / Nishiki）およびオフライン場面注釈（`sensor.v2`）・ビューア検証を扱う TypeScript（`pnpm` モノレポ）＋ Python（`uv`）リポジトリです。

## 主な入口（サブ README・運用ドキュメント）

- [python/README.md](python/README.md) — Python リファレンス実装・ベンチマークスイート（`python/usir_py`）
- [docs/handoff/README.md](docs/handoff/README.md) — Antigravity / Claude Code 間の引き継ぎ台帳運用ルール
- [scripts/sensor_runner/locations/README.md](scripts/sensor_runner/locations/README.md) — 作品別・手確定場所リスト（`sensor.locations/1`）の規約
- [scripts/phase2_stage2/gold/README.md](scripts/phase2_stage2/gold/README.md) — Stage B ゴールド注釈の規約と限界
- [artifacts/_local_cpu_quick/README.md](artifacts/_local_cpu_quick/README.md) — ローカル CPU `--quick` 退避出力の注意点
- [CLAUDE.md](CLAUDE.md) / [.antigravity/rules.md](.antigravity/rules.md) — エージェント向けエントリ・アーキテクチャ不変条件

## 主要ディレクトリ

- `packages/` — `pnpm` ワークスペース配下の TypeScript パッケージ群
  - `packages/usir-core` (`@nishiki/usir-core`): 計測・ダイナミクスコア
  - `packages/usir-mcp` (`@nishiki/usir-mcp`): MCP サーバおよび CLI（`usir-audit`）
  - `packages/usir-bridges` (`@nishiki/usir-bridges`): Plotailor / WorldCraft / Narrative-Nano 向けアダプタ
  - `packages/usir-wasm` (`@nishiki/usir-wasm`): Wasm SIMD 高速化コア
- `python/` — Python パッケージ（`usir_py`）、テスト（`tests/`）、Colab 用スクリプト（`colab/`）
- `schemas/` — `sensor.v2` JSON Schema（`sensor_v2.schema.json`）および契約文書（`sensor_v2_phase0_contract.md`）
- `scripts/` — `sensor_runner/`、`viewer/`、各種評価・ベンチマーク・テストハーネス（`harness.py`）
- `experiments/` — 各種実験スクリプト・レポート
- `docs/` — 設計書・仕様書・引き継ぎ・ビューア関連（`blueprints/`, `specs/`, `handoff/`, `viewer/`）
- `data/` / `artifacts/` — 評価マニフェスト・データセット・実験出力

## 基本コマンド（`package.json`）

新しい worktree 等で初回セットアップする場合は、テスト実行前に以下の手順で依存導入・ビルド・Python 環境同期を行う必要があります（`@nishiki/usir-core` の `dist/` と `python/.venv` が無いと TypeScript テストが失敗します）。

```bash
pnpm install                       # TypeScript 依存のインストール
pnpm run build                     # パッケージのビルド（dist/ 生成）
cd python && uv sync --locked      # Python 仮想環境（python/.venv）の同期
```

```bash
pnpm test          # TypeScript テスト（vitest、要 pnpm run build & python/.venv）
pnpm run test:py   # Python テスト（cd python && uv run --locked pytest）
pnpm run test:all  # TS + Python 全テスト
```

## ライセンス

本リポジトリは [MIT License](LICENSE-MIT) または [Apache License, Version 2.0](LICENSE-APACHE)（`MIT OR Apache-2.0`）のいずれかを選択できるデュアルライセンスの下で公開されています。
