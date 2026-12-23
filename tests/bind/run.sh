#!/usr/bin/env bash
# Binds every file of the reference's test corpus with the reference compiler and with tsb, and compares the results.
# usage: tests/bind/run.sh [compare.py options]
# REBUILD=1 rebuilds the oracle, its corpus and its dump. DEV=1 builds tsb without optimization, which is quicker.
# Needs tools/swarm/setup.sh and Go under ~/ref/go. Everything it generates is under /tmp/tsb-bind.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ref=$HOME/ref/ts/tsc out=/tmp/tsb-bind jobs=$(nproc)
mkdir -p $out
if [ "${REBUILD:-0}" = 1 ] || [ ! -s $out/oracle.dump ]; then
  git -C "$HOME/ref/ts" sparse-checkout add tsc/testdata/tests tsc/testdata/fixtures
  mkdir -p "$ref/cmd/bindoracle" && cp "$here/oracle/main.go" "$ref/cmd/bindoracle/"
  (cd "$ref" && GOTOOLCHAIN=local "$HOME/ref/go/bin/go" build -o $out/oracle ./cmd/bindoracle)
  rm -rf $out/corpus && mkdir $out/corpus
  $out/oracle split "$ref" $out/corpus
  $out/oracle dump $out/corpus $out/corpus/list.txt $out/oracle.dump
fi
cd "$here/../.."
blood build tsb_bind.main ${DEV:+--dev} -o $out/tsb-bind >/dev/null

# One process per part of the list. A crash or a hang costs the file it happens in: its dump stays cut off, and a new
# process goes on with the next file.
part() {
  : >"$1.dump"; : >"$1.err"
  local at=0 total; total=$(wc -l <"$1")
  while [ "$at" -lt "$total" ]; do
    timeout 300 $out/tsb-bind dump $out/corpus "$1" "$at" >"$1.run" 2>>"$1.err" || true
    at=$((at + $(grep -ac '^F ' "$1.run")))
    cat "$1.run" >>"$1.dump"
  done
}
rm -f $out/part.*
split -n "l/$jobs" $out/corpus/list.txt $out/part.
for p in $out/part.??; do part "$p" & done
wait
cat $out/part.??.dump >$out/tsb.dump
cat $out/part.??.err >$out/tsb.err
rm -f $out/part.*
python3 -I "$here/compare.py" $out/oracle.dump $out/tsb.dump "$@"
