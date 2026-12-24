#!/usr/bin/env bash
# What the merge queue runs after `blood check`: a release build, because lowering refuses some code that the check accepts, and a
# run of its result. Where the benchmark projects are, it compares what the build reports for them with tsc. It takes about 90 s on 16 cores.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
db=$(mktemp -d)
trap 'rm -rf "$db"' EXIT
blood --db "$db" build --release --lto off -o "$db/tsb"
"$db/tsb" --version
if [ -d "${TSB_CORPORA:-$HOME/ref/corpora}" ]; then python3 -I tests/differential/counts.py "$db/tsb"; fi
