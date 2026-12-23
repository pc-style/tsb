#!/usr/bin/env bash
# Compares the checker's symbol functions with the reference's on its test corpus. README.md has the details.
# usage: tests/symbols/run.sh [compare.py options]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ref=$HOME/ref/ts/tsc out=/tmp/tsb-symbols list=${LIBS:+libs}; list=${list:-list}
mkdir -p $out
if [ "${REBUILD:-0}" = 1 ] || [ ! -s $out/libs.oracle ]; then
  git -C "$HOME/ref/ts" sparse-checkout add tsc/testdata/tests
  # tools/port/stubs.sh installs Go in the first place, the other oracles in the second.
  go=$(command -v "$HOME/go/bin/go" "$HOME/ref/go/bin/go" go | head -1 || true)
  # The dumper joins the checker package for this build only.
  echo "{\"Replace\": {\"$ref/internal/checker/symdump.go\": \"$here/oracle/dump.go\",
    \"$ref/cmd/symoracle/main.go\": \"$here/oracle/main.go\"}}" >$out/overlay.json
  (cd "$ref" && GOTOOLCHAIN=local "$go" build -overlay $out/overlay.json -o $out/oracle ./cmd/symoracle)
  python3 -I "$here/corpus.py" $out
  $out/oracle $out/list.txt $out/list.oracle
  $out/oracle $out/libs.txt $out/libs.oracle
fi
cd "$here/../.."
# --dev keeps the names that todo("...") prints.
blood build tsb_symbols.main --dev --opt 2 -o $out/tsb-symbols >/dev/null

# One process per part of the list. A trap or a hang costs the case it happens in, and a new process goes on with the next.
part() {
  : >"$1.dump"
  local at=0 total code why seen; total=$(wc -l <"$1")
  while [ "$at" -lt "$total" ]; do
    code=0; timeout 300 $out/tsb-symbols "$1" "$at" >"$1.run" 2>"$1.err" || code=$?
    seen=$(grep -ac '^F ' "$1.run" || true)
    [ "$seen" = 0 ] && { cat "$1.err" >&2; break; }
    at=$((at + seen))
    cat "$1.run" >>"$1.dump"
    [ $code = 0 ] && break
    why=$(sed -n 's/.*todo\.blood:[0-9]*: //p; /trap:\|failure:/s/#[0-9a-f]*//p' "$1.err" | head -1)
    printf '\nSTOP %s\n' "${why:-exit code $code}" >>"$1.dump"
  done
}
rm -f $out/part.*
split -n "l/$(nproc)" $out/$list.txt $out/part.
for p in $out/part.??; do part "$p" & done
wait
cat $out/part.??.dump >$out/$list.tsb
rm -f $out/part.*
python3 -I "$here/compare.py" $out/$list.oracle $out/$list.tsb "$@"
