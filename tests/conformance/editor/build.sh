#!/usr/bin/env bash
# Builds the reference's own editor tests so that they can run against tsb, and its language server to check them with:
#   ~/ref/editor-tests       the tests of tsc/internal/fourslash/tests, one Go test binary
#   ~/ref/editor-reference   the reference's server, called the way the tests call tsb-test
# Uses Go from ~/ref/go, which it installs when missing. Leaves the reference checkout alone. The first build takes 5 minutes.
# Does nothing when both are there and built from the files here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ts=$HOME/ref/ts/tsc
sources() { cat "$here"/{patch.py,external.go,baselines.go,reference/main.go}; }
if [ -x "$HOME/ref/editor-tests" ] && [ -x "$HOME/ref/editor-reference" ] && sources | cmp -s - "$HOME/ref/editor-tests.source"; then exit 0; fi
[ -x "$HOME/ref/go/bin/go" ] || "$here/../../config/oracle/build.sh"
patched=$(mktemp -d); trap 'rm -rf "$patched"' EXIT
python3 -I "$here/patch.py" "$ts" "$patched"
cd "$ts"
export GOWORK=off GOTOOLCHAIN=local
"$HOME/ref/go/bin/go" build -overlay "$patched/overlay.json" -o "$HOME/ref/editor-reference" ./cmd/editor_reference
"$HOME/ref/go/bin/go" test -c -overlay "$patched/overlay.json" -o "$HOME/ref/editor-tests" ./internal/fourslash/tests
# tsb-test compares this with the files here, to notice a build that is out of date.
sources > "$HOME/ref/editor-tests.source"
