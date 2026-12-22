#!/usr/bin/env bash
# One-time environment setup for a tsb development machine (Debian/Ubuntu).
# Installs clang/lld, the pinned Blood toolchain, and the pinned TypeScript reference source and binary.
set -euo pipefail
BLOOD_PIN=0.0.19
TS_PIN=7.1.2
root="$(cd "$(dirname "$0")/../.." && pwd)"
command -v clang >/dev/null && command -v ld.lld >/dev/null || {
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq clang lld >/tmp/apt.log 2>&1
}
if ! "$HOME/.blood/bin/blood" --version 2>/dev/null | grep -q "blood $BLOOD_PIN "; then
  t=$(mktemp -d); curl -fsSL https://github.com/anomalyco/blood/raw/v$BLOOD_PIN/tools/install/install.sh -o "$t/install.sh"
  sh "$t/install.sh" --version $BLOOD_PIN; rm -rf "$t"
fi
grep -q '.blood/bin' "$HOME/.bashrc" 2>/dev/null || echo 'export PATH="$HOME/.blood/bin:$PATH"' >> "$HOME/.bashrc"
sudo ln -sf "$HOME/.blood/bin/blood" /usr/local/bin/blood
mkdir -p "$root/ref"
if [ ! -d "$root/ref/ts/.git" ]; then
  git clone -q --depth 1 --filter=blob:none --sparse -b v$TS_PIN https://github.com/microsoft/TypeScript "$root/ref/ts" 2>/dev/null
  git -C "$root/ref/ts" sparse-checkout set tsc/internal tsc/cmd tools/scripts/tsc
fi
[ -x "$root/ref/tsc/node_modules/.bin/tsc" ] || npm install --silent --no-audit --no-fund --prefix "$root/ref/tsc" typescript@$TS_PIN
blood --version; clang --version | head -1; "$root/ref/tsc/node_modules/.bin/tsc" --version
