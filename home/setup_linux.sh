#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

dotfiles_dir=$HOME/.dotfiles
rm -rf "$dotfiles_dir"
mkdir "$dotfiles_dir"
(cd ./linux && cp -r ./ "$dotfiles_dir")
for file in $(find "$dotfiles_dir" -maxdepth 1 -type f); do
    ln -snfv "$file" "$HOME"
done

# mise の設定と lockfile は複製ではなくリポジトリの実体へリンクする。
# `mise use -g` / `mise install` / `mise lock --global` は symlink の先を書き換えるため、
# 複製へリンクすると更新が次回のセットアップで消える。npm などの依存グラフ (locks/) は
# lockfile の実体の隣から読み書きされるので、リンクは不要。
mise_config_dir="$(pwd)/linux/.config/mise"
mkdir -p "$HOME/.config/mise"
ln -snfv "$mise_config_dir/config.toml" "$HOME/.config/mise/config.toml"
ln -snfv "$mise_config_dir/mise.lock" "$HOME/.config/mise/mise.lock"

cp -r ./linux/nvim/plugins/* "$HOME/.config/nvim/lua/plugins/"

echo "dotfiles setup finished!"
