#!/usr/bin/env bash
# Measures the scanner alone on one thread: every token of a file, and the copy of the text the scanner makes.
# usage: benchmarks/scan.sh [RUNS]     (run tests/scan/run.sh once first: it checks out the reference's fixtures)
#
# Prints the best of RUNS passes over each file, three times over. Like the parser, the benchmark re-scans regular
# expressions and what follows a template's substitution; otherwise the code after a template would count as its text.
#
# Results on 2026-12-23 at 4cef8ce, Blood 0.0.19, a virtual machine with 4 logical CPUs (Intel Xeon, 2.60 GHz), RUNS=30.
# The three repetitions were within 0.3% of each other.
#   checker.ts     ordinary code            3.15 MB, 348,866 tokens     458 MB/s   19.7 ns per token
#   lib.dom.d.ts   two thirds comments      2.40 MB, 130,486 tokens   1,039 MB/s   17.7 ns per token
#   comments.ts    comments, white space    4.00 MB,  26,130 tokens   2,696 MB/s   56.8 ns per token
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
RUNS="${1:-30}"; OUT="${OUT:-/tmp/scanbench}"; mkdir -p "$OUT"
blood build tsb_scan.main -o "$OUT/replay" >/dev/null
# Mostly white space and comments: deep indentation, line comments, JSDoc blocks, blank lines and a little code.
python3 - "$OUT/comments.ts" <<'PY'
import random, sys
r = random.Random(1)
words = "the scanner returns value of each node when it is present".split()
text = lambda k: " ".join(r.choice(words) for _ in range(k))
out, size = [], 0
while size < 4_000_000:
    indent = " " * r.choice([8, 16, 24, 40])
    out.append(r.choice([
        f"{indent}// {text(14)}\n",
        f"{indent}/**\n" + "".join(f"{indent} * {text(12)}\n" for _ in range(6)) + f"{indent} */\n",
        "\n\n\n" + " " * 60 + "\n",
        f"{indent}let {text(1)} = 1;\n",
    ]))
    size += len(out[-1])
open(sys.argv[1], "w").write("".join(out))
PY
lscpu | grep 'Model name'
REF="$HOME/ref/ts/tsc"
for file in "$REF/testdata/fixtures/compiler/checker.ts" "$REF/internal/bundled/libs/lib.dom.d.ts" "$OUT/comments.ts"; do
  for _ in 1 2 3; do echo "$(basename "$file"): $("$OUT/replay" bench "$RUNS" "$file" 2>&1)"; done
done
