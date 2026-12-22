#!/usr/bin/env bash
# Builds ~/ref/config-oracle: the reference's option and tsconfig code behind the same JSON interface as
# tests/config/dump.blood. Uses Go from ~/ref/go, which it installs when missing. Leaves the reference checkout alone.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ts=$HOME/ref/ts
if [ ! -x "$HOME/ref/go/bin/go" ]; then
  v=go$(sed -n 's/^go //p' "$ts/tsc/go.mod")
  v=$(curl -fsSL 'https://go.dev/dl/?mode=json&include=all' | python3 -Ic 'import json,sys; v=sys.argv[1]
print(next(r["version"] for r in json.load(sys.stdin) if r["stable"] and (r["version"]==v or r["version"].startswith(v+"."))))' "$v")
  t=$(mktemp -d); curl -fsSL "https://go.dev/dl/$v.linux-amd64.tar.gz" | tar -C "$t" -xz; mv "$t/go" "$HOME/ref/go"; rmdir "$t"
fi
overlay=$(mktemp); trap 'rm -f "$overlay"' EXIT
printf '{"Replace": {"%s": "%s"}}' "$ts/tsc/cmd/config_oracle/main.go" "$here/main.go" > "$overlay"
cd "$ts/tsc"
GOWORK=off GOTOOLCHAIN=local "$HOME/ref/go/bin/go" build -overlay "$overlay" -o "$HOME/ref/config-oracle" ./cmd/config_oracle
