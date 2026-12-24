---
name: mise-bump
description: dotfiles の共有 mise 設定で管理するランタイムと CLI の更新候補を調べ、設定と lockfile を更新して隔離検証する。dotfiles の mise 管理ツールの最新化や Paseo image の統合更新で使う。mise 本体や個別プロジェクトの設定は対象外。
---

# dotfiles の mise 管理ツールを更新する

対象は dotfiles worktree の `home/linux/.config/mise/`。Linux ホスト・Paseo image・Mac で共用する。
単独実行では現在の dotfiles worktree、統合実行では `paseo-image-bump` が用意した専用 worktree を使う。
グローバルに配布されたスキルの場所から更新先を推測しない。

## 準備

dotfiles のルートで以下を使う。別のディレクトリからは全コマンドに `--root "$dotfiles"` を渡す。
Python 3.11 以上、Git、`mise lock --check --global` をサポートする mise が必要。
ホストの mise が古ければ、配布元の checksum と照合した対応版を一時 PATH に置く。
統合時は Dockerfile の更新予定版に合わせる。ホストへの self-update は行わない。

```bash
script=agent/skills/mise-bump/scripts/mise-bump.py
git status --short -- home/linux/.config/mise
python3 "$script" check
```

調査依頼はここで終了。オフラインの整合性確認だけなら `check --lock-only`。
`ok` は一致、`UPDATE` は更新候補。終了コードが非ゼロなら後続処理を止める。
`UNKNOWN` は取得失敗や不確かな版、`UNMAPPED` は未対応ツール、`MISMATCH` は不整合、
`FAILED` は既存変更や実行失敗。旧版への自動切り戻しや対象除外はしない。

## 更新と検証

更新依頼がある場合、対象に既存変更があれば停止する。対象外の変更も維持する。
次の各コマンドは直前の成功を確認してから進める。

```bash
python3 "$script" update &&
python3 "$script" check --require-current &&
python3 "$script" verify &&
git diff --check &&
git status --short -- home/linux/.config/mise
```

- Node.js、Python、Go、Temurin、sbt は指定範囲を維持し、範囲外の新版は報告だけ行う。
  npm、uv、Poetry は latest を再解決する。完全固定の npm CLI は安定版へメジャーを含めて更新する。
- `update` は隔離した HOME で設定を編集し、Python と uv を用意して `mise lock --global --bump` を実行する。
  設定、ロックした版、3環境の URL と checksum、aube・uv の manifest と digest を検査する。
  旧グラフから参照が外れたファイルだけを整理する。設定のコメント、allow_builds などのオプション、
  未追跡の新しい locks/ も差分で確認する。生成ファイルを手で補わない。
- 再調査で UPDATE が残れば未完了。既存変更保護を解除して再実行しない。
- `verify` は新しい一時 HOME に `mise install --locked` し、未導入ツールがなく、
  対象コマンドがその HOME のインストール先から起動できることを確認する。
  隔離は設定とインストール先の分離であり、任意コードの実行を防ぐ OS サンドボックスではない。
- 失敗時は既に反映した作業差分を残して原因を報告する。ホストへのインストール、commit、push、
  PR、マージは別途依頼がある場合のみ行う。

## 監査と報告

単独更新では AGENTS.md に従って読み取り専用の検証役に、更新漏れ、固定方針、オプションの保持、
依存グラフ、隔離環境の検証結果、既存変更の保護を監査させる。
統合更新では結果を親の手順に渡し、image build 後の合同監査にまとめる。調査のみなら監査は不要。

対象パス、各ツールの旧版と新版（変更なしを含む）、指定範囲外の新版、各工程の終了結果、
監査の判定・質疑・権限判断、未検証領域を報告する。linux-x64、linux-arm64、macos-arm64 の静的検査と、
実行環境でのインストール結果を区別する。
