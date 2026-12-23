#!/usr/bin/env bash
# Writes src/check/stubs_gen.blood: a `todo` body for every checker function of the reference that src doesn't define yet,
# so that code can call functions other people are still porting. Run it after adding, renaming or pulling functions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export GOPATH="$HOME/gopath" PATH="$HOME/go/bin:$PATH"
command -v go >/dev/null || curl -fsSL https://go.dev/dl/go1.27.5.linux-amd64.tar.gz | tar -C "$HOME" -xz
(cd "$here/go2blood" && go build -o /tmp/go2blood .)
/tmp/go2blood -stubs -root "$here/../.." -dir "$HOME/ref/ts/tsc" -out /tmp/go2blood-out checker
# DRAFTS=1 uses the unreviewed drafts in drafts.txt as bodies where they compile, to run programs before everything is ported.
if [ "${DRAFTS:-0}" = 1 ]; then python3 "$here/drafts.py" use; fi
