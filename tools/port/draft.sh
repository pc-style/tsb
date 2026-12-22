#!/usr/bin/env bash
# Writes Blood drafts of reference packages, to be finished by hand. A porting aid: the drafts are not generated code.
# usage: tools/port/draft.sh OUT_DIR PACKAGE...        (packages are paths under tsc/internal, or PACKAGE:file.go,file.go)
#   e.g. tools/port/draft.sh ~/draft checker binder parser:parser.go,jsdoc.go transformers/estransforms
# Node, list, symbol and constant access follow PORTING.md. Search the output for TODO, and expect to fix by hand: ownership
# of slices and strings, closures, pointers to plain structs (drafted as Option), maps, and Go's iterators.
# The first run downloads Go 1.27.5 to ~/go. Copy what you need into src/ and own it from there.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export GOPATH="$HOME/gopath" PATH="$HOME/go/bin:$PATH"
command -v go >/dev/null || curl -fsSL https://go.dev/dl/go1.27.5.linux-amd64.tar.gz | tar -C "$HOME" -xz
(cd "$here/go2blood" && go build -o /tmp/go2blood .)
out=$1; shift
/tmp/go2blood -root "$here/../.." -dir "$HOME/ref/ts/tsc" -out "$out" "$@"
wc -l "$out"/*.blood | tail -1
