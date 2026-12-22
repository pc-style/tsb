#!/usr/bin/env python3
"""Re-renders the reference's *.errors.txt baselines from the diagnostics parsed out of them.

usage: python3 tests/diag/rerender.py RENDER [BASELINES] [-k TEXT] [-v]
RENDER is the program built from tests/diag; BASELINES defaults to the reference checkout's baselines/reference.

A baseline shows every diagnostic twice, in the list at the top and marked in the file, which is enough to rebuild it:
start from the list, end from the tildes, arguments by matching the text against the message of that code, related
information from its own lines. The rebuilt diagnostics are shuffled before rendering, so their order is checked too.
"""
import argparse
import glob
import json
import os
import random
import subprocess
import sys

from errors_txt import Unparsed, parse

ap = argparse.ArgumentParser()
ap.add_argument("render")
ap.add_argument("baselines", nargs="?", default=os.path.expanduser("~/ref/ts/tsc/testdata/baselines/reference"))
ap.add_argument("-k", default="")
ap.add_argument("-v", action="store_true")
opts = ap.parse_args()

paths = sorted(p for p in glob.glob(f"{opts.baselines}/**/*.errors.txt", recursive=True) if opts.k in p)
cases, skipped = [], []
rng = random.Random(1)
for path in paths:
    raw = open(path, "rb").read()
    try:
        case = parse(raw)
        rng.shuffle(case["diagnostics"])
        cases.append((path, raw, case))
    except Unparsed as e:
        skipped.append((path, str(e)))
    except Exception as e:
        skipped.append((path, f"{type(e).__name__}: {e} (line {e.__traceback__.tb_lineno})"))

with open("/tmp/diag-cases.jsonl", "w", encoding="utf-8", errors="replace") as f:
    for _, _, case in cases:
        f.write(json.dumps(case, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85", "\\u0085") + "\n")
subprocess.run([opts.render, "/tmp/diag-cases.jsonl", "/tmp/diag-out.bin"], check=True)
out = open("/tmp/diag-out.bin", "rb").read()
at = same = 0
different = []
for path, raw, case in cases:
    nl = out.index(b"\n", at)
    n = int(out[at:nl])
    got = out[nl + 1 : nl + 1 + n]
    at = nl + 1 + n
    if got == raw:
        same += 1
    else:
        different.append((path, raw, got))
for path, why in skipped if opts.v else skipped[:8]:
    print(f"not parsed: {os.path.relpath(path, opts.baselines)}: {why[:200]}")
for path, raw, got in different if opts.v else different[:8]:
    k = next((i for i, (a, b) in enumerate(zip(raw, got)) if a != b), min(len(raw), len(got)))
    print(f"differs: {os.path.relpath(path, opts.baselines)} at byte {k}\n  want {raw[max(0, k - 60):k + 60]!r}\n  got  {got[max(0, k - 60):k + 60]!r}")
print(f"{same} of {len(paths)} baselines equal, {len(different)} different, {len(skipped)} not parsed")
sys.exit(1 if different else 0)
