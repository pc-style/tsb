#!/usr/bin/env bash
# Binds every file of the reference's test corpus with the reference compiler and with tsb, and compares the results.
# usage: tests/bind/run.sh [compare.py options]      (REBUILD=1 rebuilds the oracle, its corpus and its dump)
# Needs tools/swarm/setup.sh and Go under ~/ref/go. Everything it generates is under /tmp/tsb-bind.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ref=$HOME/ref/ts/tsc out=/tmp/tsb-bind
mkdir -p $out
if [ "${REBUILD:-0}" = 1 ] || [ ! -s $out/oracle.dump ]; then
  git -C "$HOME/ref/ts" sparse-checkout add tsc/testdata/tests tsc/testdata/fixtures
  mkdir -p "$ref/cmd/bindoracle" && cp "$here/oracle/main.go" "$ref/cmd/bindoracle/"
  (cd "$ref" && GOTOOLCHAIN=local "$HOME/ref/go/bin/go" build -o $out/oracle ./cmd/bindoracle)
  rm -rf $out/corpus && mkdir $out/corpus
  $out/oracle split "$ref" $out/corpus
  $out/oracle dump $out/corpus $out/corpus/list.txt $out/oracle.dump
fi
cd "$here/.."
blood build tsb_bind.main -o $out/tsb-bind
$out/tsb-bind dump $out/corpus $out/corpus/list.txt $out/tsb.dump
python3 -I "$here/compare.py" $out/oracle.dump $out/tsb.dump "$@"
