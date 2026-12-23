#!/usr/bin/env bash
# Finds the ownership errors that `blood check` misses: lowers every function of the given files, called or not.
# usage: tools/swarm/lower.sh src/check/flow.blood ...      (run it before you land; the tree must pass `blood check`)
# The files must have one namespace.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
gen=$(dirname "$1")/reach_gen.blood
trap 'rm -f "$gen"' EXIT
python3 tools/port/reach.py "$gen" "$@"
if blood test "$gen" >/tmp/lower.log 2>&1; then echo "all lower"; exit 0; fi
# One error is reported for each test that reaches it, so print each place once.
python3 - /tmp/lower.log <<'EOF'
import re, sys
log = open(sys.argv[1]).read()
seen = {}
for m in re.finditer(r"^refused (.*?)(?=^refused |^listed=|\Z)", log, re.M | re.S):
    first, _, rest = m.group(1).partition(": ")
    seen.setdefault(rest.strip()[:600], []).append(first)
for text, names in seen.items():
    print(f"{text}\n  reached from: {', '.join(names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''}\n")
print(f"{len(seen)} distinct errors; everything is in {sys.argv[1]}" if seen else log[-2000:])
EOF
exit 1
