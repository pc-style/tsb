#!/usr/bin/env python3
"""Compares the JavaScript tsb emits for the reference's test cases with the `*.js` baselines.

usage: compare.py TSB_EMIT [--only SUBSTRING...] [--show N] [--log FILE] [--jobs N]

A case passes when it emits the same files in the same order with the same text. Declaration files, source maps and
emitted JSON in the baselines are not looked at. Types aren't checked, so what depends on the checker shows as a failure.
"""
import argparse, collections, difflib, glob, os, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor

ap = argparse.ArgumentParser()
ap.add_argument("tsb")
ap.add_argument("--only", nargs="*")
ap.add_argument("--show", type=int, default=0, help="print the differences of the first N failures")
ap.add_argument("--log", help="write every failing case with its difference to this file")
ap.add_argument("--passed", help="write the names of the passing cases to this file")
ap.add_argument("--jobs", type=int, default=os.cpu_count())
args = ap.parse_args()
root = os.path.expanduser("~/ref/ts/tsc/testdata")
head = re.compile(r"^//// \[([^\]\r\n]+)\]\r\n", re.M)
JS = (".js", ".jsx", ".mjs", ".cjs")

tests = collections.defaultdict(list)
for suite in ("compiler", "conformance"):
    for path in glob.glob(f"{root}/tests/cases/{suite}/**/*.ts*", recursive=True):
        tests[suite, os.path.basename(path).rsplit(".", 1)[0]].append(os.path.relpath(path, f"{root}/tests/cases"))

cases = []
for suite in ("compiler", "conformance"):
    for path in sorted(glob.glob(f"{root}/baselines/reference/{suite}/*.js")):
        name = os.path.basename(path)[:-3]
        m = re.fullmatch(r"(.*?)(?:\(([^()]*=[^()]*)\))?", name)
        if args.only and not any(x in name for x in args.only):
            continue
        for test in tests[suite, m[1]]:
            cases.append((test, m[2] or "", path))


def sections(text):
    parts = head.split(text)
    return list(zip(parts[1::2], parts[2::2]))


def expected(path, units):
    """The JavaScript files a baseline has after the test's own files."""
    text = open(path, newline="", encoding="utf-8", errors="surrogateescape").read()
    out = []
    for name, body in sections(text)[units:]:
        body = body.split("\r\n\r\n!!!! File ")[0]
        if name.endswith(JS):
            out.append((name, body))
    return out


def same(want, got):
    """What stands between two files in a baseline isn't part of the first."""
    return want == got or want in (got + "\r\n\r\n", got + "\r\n\r\n\r\n\r\n", got + "\r\n")


work = tempfile.mkdtemp(prefix="tsb-emit-")
failures, crashes = [], collections.Counter()
passed, files, same_files = [], 0, 0


def run(chunk):
    start, results = 0, []
    out = tempfile.mkdtemp(dir=work)
    while start < len(chunk):
        listing = out + "/list"
        open(listing, "w").write("\n".join(f"{t}\t{c}" for t, c, _ in chunk[start:]))
        try:
            p = subprocess.run([args.tsb, root, listing, out], capture_output=True, text=True, errors="replace", timeout=600)
            err, done = p.stderr, p.stdout.count("\n")
        except subprocess.TimeoutExpired as e:
            err, done = "timeout", (e.stdout or b"").count(b"\n")
        for k in range(done):
            try:
                text = open(f"{out}/{k}", newline="", encoding="utf-8", errors="surrogateescape").read()
                os.remove(f"{out}/{k}")
                results.append((chunk[start + k], text, None))
            except FileNotFoundError:
                results.append((chunk[start + k], None, "not run"))
        start += done
        if start < len(chunk):
            lines = [l for l in err.splitlines() if l.strip()]
            why = next((l for l in lines if "todo.blood" in l or "unreachable.blood" in l), lines[0] if lines else "stopped")
            results.append((chunk[start], None, re.sub(r"^.*blood:\d+: ", "", why)[:160]))
            start += 1
    return results


jobs = max(1, args.jobs)
with ThreadPoolExecutor(jobs) as pool:
    answers = [r for part in pool.map(run, [cases[i::jobs * 4] for i in range(jobs * 4)]) for r in part]

for (test, configuration, path), text, crash in sorted(answers, key=lambda x: x[0][2]):
    name = os.path.basename(path)
    if text is None:
        crashes[crash] += 1
        failures.append((name, f"crash: {crash}"))
        continue
    units, _, text = text.partition("\n")
    want, got = expected(path, int(units)), sections(text)
    diff = []
    for i in range(max(len(want), len(got))):
        w, g = (want[i] if i < len(want) else ("", "")), (got[i] if i < len(got) else ("", ""))
        if i < len(want):
            files += 1
        if w[0] == g[0] and same(w[1], g[1]):
            same_files += 1
            continue
        diff += [f"== {w[0]} / {g[0]}"]
        diff += list(difflib.unified_diff(w[1].split("\n"), g[1].split("\n"), lineterm="", n=2))[2:]
    if diff:
        failures.append((name, "\n".join(diff).replace("\r", "")))
    else:
        passed.append(name)

if args.log:
    with open(args.log, "w", errors="surrogateescape") as f:
        for name, diff in failures:
            f.write(f"#### {name}\n{diff}\n")
if args.passed:
    open(args.passed, "w").write("\n".join(sorted(passed)) + "\n")
for name, diff in failures[: args.show]:
    print(f"#### {name}\n" + "\n".join(diff.split("\n")[:40]))
print(f"cases {len(passed)}/{len(answers)} = {100 * len(passed) / max(1, len(answers)):.2f}%   "
      f"files {same_files}/{files}   crashes {sum(crashes.values())}")
for why, n in crashes.most_common(12):
    print(f"{n:6} {why}")
