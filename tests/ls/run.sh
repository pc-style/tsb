#!/usr/bin/env bash
# Asks the reference's language service and src/ls the same questions about every file of the reference's test corpus, at up to
# 10,000 positions of each, and compares the answers.
# usage: tests/ls/run.sh [tokens|utilities|ranges|all] [FILE...]
# Needs tools/swarm/setup.sh and Go under ~/go. Everything it generates is under /tmp/tsb-ls.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ref=$HOME/ref/ts/tsc out=/tmp/tsb-ls mode=${1:-all}
shift || true
mkdir -p $out
# The oracle needs functions that the reference's package keeps to itself, so both files are laid over its source.
cat >$out/overlay.json <<EOF
{"Replace": {
  "$ref/cmd/ls_oracle/main.go": "$here/oracle/main.go",
  "$ref/internal/ls/oracle_export.go": "$here/oracle/export.go"
}}
EOF
(cd "$ref" && GOWORK=off GOTOOLCHAIN=local "$HOME/go/bin/go" build -overlay $out/overlay.json -o $out/oracle ./cmd/ls_oracle)
(cd "$here" && blood build ls_dump.main ${DEV:+--dev} -o $out/dump >/dev/null)
if [ $# -gt 0 ]; then
  printf '%s\n' "$@" >$out/list.txt
else
  # Only files whose names have an extension that the parser knows, and whose text is UTF-8.
  find "$ref/testdata/tests/cases" "$ref/testdata/fixtures" -regextype egrep -regex '.*\.([cm]?ts|tsx|[cm]?js|jsx)' | sort |
    while read -r f; do iconv -f utf-8 -t utf-8 "$f" >/dev/null 2>&1 && echo "$f"; done >$out/list.txt
fi
[ "$mode" = all ] && modes="tokens utilities ranges" || modes=$mode
status=0
for m in $modes; do python3 -I "$here/compare.py" "$m" $out/list.txt $out || status=1; done
exit $status
