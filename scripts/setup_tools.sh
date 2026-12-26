#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:$PATH"
apkdown=32d32ebac89635f7d2c6c6b168c11dcfaefb1a21
tbctk=9b55dd7a12011900a7a73fb7f17e70c4ce589263
jar=a9cd40df818845456be6d696de6110c89edf4b0a0580cb83438ed6b25a366e67
case "${1:-all}" in
  keys)
    printf 'apkdown=%s\ntbctk=%s\njar=%s\n' "$apkdown" "$tbctk" "$jar"
    exit ;;
  check|build|all) ;;
  *) exit 2 ;;
esac
install_tool() {
  local name=$1 repo=$2 rev=$3 bin="$HOME/.cargo/bin/$1"
  if [[ ! -x "$bin" || "$(cat "$bin.rev" 2>/dev/null || true)" != "$rev" ]]; then
    if ! command -v cargo >/dev/null; then
      curl -fsSL --retry 3 https://sh.rustup.rs | sh -s -- -y --profile minimal
    fi
    cargo install --git "https://github.com/SploeCyber/$repo" --rev "$rev" --locked --force "$name"
    echo "$rev" > "$bin.rev"
  fi
  "$bin" --version || "$bin" --help >/dev/null
}
if [[ ${1:-all} != build ]]; then install_tool apkdown apkdown "$apkdown"; fi
if [[ ${1:-all} == check ]]; then exit 0; fi
install_tool tbctk-cli tbctk "$tbctk"
mkdir -p lib
verify() { echo "$jar  $1" | sha256sum -c -; }
if ! verify lib/APKEditor.jar; then
  curl -fLsS --retry 3 --max-time 180 https://github.com/REAndroid/APKEditor/releases/download/V1.4.9/APKEditor-1.4.9.jar -o lib/APKEditor.jar.part
  verify lib/APKEditor.jar.part
  mv lib/APKEditor.jar.part lib/APKEditor.jar
fi
