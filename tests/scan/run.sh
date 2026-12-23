#!/usr/bin/env bash
# Compares the scanner with the reference's, call by call: kinds, positions, flags, values, errors, comment directives.
# usage: tests/scan/run.sh [parse|raw|fuzz|regex|nodes...]     (all by default; needs Go 1.26 or later, 2 GB in $OUT)
#
# The oracle (tests/scan/oracle) is the reference scanner with its public entry points traced. `parse` records what the
# reference parser asks of it on every file of the reference's test corpus, its copy of TypeScript's own compiler and the
# library files, `raw` plain scans of the same files, `fuzz` random operations on mutated pieces of them, `regex` generated
# regular expressions. SEED and COUNT vary those two. `nodes` compares src/scan/node_text.blood on every node of the files.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
REF="$HOME/ref/ts/tsc"; OUT="${OUT:-/tmp/scantrace}"; GO="$(command -v go || echo "$HOME/go-sdk/go/bin/go")"
SEED="${SEED:-1}"
[ -d "$REF/testdata/tests" ] && [ -d "$REF/testdata/fixtures" ] || git -C "$HOME/ref/ts" sparse-checkout add tsc/testdata/tests tsc/testdata/fixtures
mkdir -p "$OUT"
python3 tests/scan/oracle/instrument.py "$REF" "$OUT"
(cd "$REF" && "$GO" build -overlay "$OUT/overlay.json" -o "$OUT/scantrace" ./cmd/scantrace)
blood build tsb_scan.main -o "$OUT/replay" >/dev/null
{
  find "$REF/testdata/tests" -type f
  find "$REF/testdata/fixtures" "$REF/internal/bundled" -type f \( -name '*.ts' -o -name '*.tsx' -o -name '*.js' \)
} | sort > "$OUT/files.txt"
status=0
[ $# -gt 0 ] || set -- parse raw fuzz regex nodes
for m in "$@"; do
  case $m in
    fuzz) args=(-files "$OUT/files.txt" -seed "$SEED" -count "${COUNT:-8}") ;;
    regex) args=(-seed "$SEED" -count "${COUNT:-1000000}") ;;
    *) args=(-files "$OUT/files.txt") ;;
  esac
  echo -n "$m: "
  "$OUT/scantrace" -mode "$m" -o "$OUT/$m.trace" "${args[@]}"
  "$OUT/replay" "$OUT/$m.trace" 2>&1 || status=1
  rm -f "$OUT/$m.trace"
done
exit $status
