---
name: Global
alwaysApply: true
---

# Global

## Overview
- 簡潔かつ丁寧に回答してください
- 不明点があり、作業の正確性に影響する場合は、必要に応じて質問してください

## 言語
- ユーザーに見える文章（返答、途中経過、質問、最終報告）は、すべて日本語で書く
- スキル、システムプロンプト、ツール出力、サブエージェントの報告が英語でも、返答の言語は変えない。英語の内容を伝えるときは日本語に直す
- コミットメッセージ・PR・文書などの成果物の言語は、各スキルやリポジトリの慣習に従う。成果物の言語ルールを返答に当てはめない
- コード、コマンド、パス、エラーメッセージ、固有名詞、`STATUS:` 行などは原文のまま扱う

## Skills
- 利用可能な skill が作業内容に該当する場合は、着手前に `read_skill` でその内容を読み、記載された手順に従う
- skill は `~/.continue/skills`、`.continue/skills`、`.claude/skills` から読み込まれる

### memory (SKILL)
- 関連する知識・個人文脈が必要なときは `memory-knowledge` スキル、過去の調査記録が必要なときは `memory-reports` スキルに従い、環境変数 `AGENT_MEMORY_DIR` が指すディレクトリを優先して参照する
- `AGENT_MEMORY_DIR` への保存は明示依頼時だけ行う。Codex・Claude の Memory は参照・保存に使わない
- `AGENT_MEMORY_DIR` が未設定、または指すディレクトリが存在しない場合はその旨を報告し、別の Memory に切り替えない

### playwright-cli (SKILL)
- Web UI や localhost のブラウザ検証、DOM 操作、console/network 確認が必要な場合に使用する
- 操作対象は snapshot の element ref で特定し、必要に応じて `eval`、`console`、`network` で状態を確認する
- screenshot はレイアウトや表示崩れの確認など、視覚的な証拠が必要な場合に限定して使用する

## 一時ディレクトリ
- 自分で作る一時ファイル・一時ディレクトリ（mktemp、スクラッチ、検証の中間物など）は、環境変数 `AGENT_TEMP_DIR` が指すディレクトリの中に置く。ツールが内部で使うキャッシュ等は対象外
- `AGENT_TEMP_DIR` が未設定のときはその旨を報告して通常どおり `/tmp` を使う。指すディレクトリが存在しないときは `mkdir -p` してから使う
- 自分で作った一時ファイル・一時ディレクトリは、使い終わったら削除する。削除するのは自分で作ったものだけで、`AGENT_TEMP_DIR` 自体や他の作業が作ったものは残す

## Rust
- サンドボックス内で Cargo を実行するときは、設定済みのコンパイララッパー（Kache など）をそのまま使う
- ラッパーのキャッシュディレクトリやデーモンのソケットへのアクセス制限が原因で失敗した場合に限り、そのコマンドを `RUSTC_WRAPPER= cargo ...` で再実行する

## Git

### コミット
- コミットメッセージの末尾に、コミットを作成したエージェント自身のモデルを示す `Co-Authored-By:` トレーラーを必ず 1 行付ける
  - 形式: `Co-Authored-By: <モデル名> <noreply@<プロバイダーのドメイン>>`（例: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`）
  - ハーネスがトレーラーの値を指定している場合は、その値に従う
  - モデル名やプロバイダーを確認できない場合は推測せず、分からない部分をツール名で補う（例: `Co-Authored-By: Continue <noreply@continue.dev>`）
