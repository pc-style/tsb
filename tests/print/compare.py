#!/usr/bin/env python3
"""Checks the printer against the text the reference's printer wrote into its baselines.

usage: compare.py TSB_PRINT [--ext js|dts|all] [--only SUBSTRING] [--show N] [--jobs N]

A `*.js` baseline holds the files a test emitted, as the reference printed them. Parsing such a file and printing it again
must give the same text, so this needs no checker and no transform. It doesn't show that a transform is right.
Files with emit helpers such as `__awaiter` are left out: the reference writes helpers as fixed text, not from a tree.
A file whose text the parser can't take back unchanged, such as one with syntax errors, counts like any other.
"""
import argparse, collections, difflib, glob, os, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor

ap = argparse.ArgumentParser()
ap.add_argument("tsb")
ap.add_argument("--ext", default="js")
ap.add_argument("--only")
ap.add_argument("--show", type=int, default=0)
ap.add_argument("--jobs", type=int, default=4)
args = ap.parse_args()
root = os.path.expanduser("~/ref/ts/tsc/testdata/baselines/reference")
head = re.compile(r"^//// \[([^\]\r\n]+)\]\r\n", re.M)
JS, DTS = (".js", ".jsx", ".mjs", ".cjs"), (".d.ts", ".d.mts", ".d.cts")


def emitted(path):
    """(name, text) of each file a baseline says was emitted. The sources come first, with bodies as the test wrote them."""
    text = open(path, newline="", encoding="utf-8", errors="surrogateescape").read()
    parts = head.split(text)
    out = []
    for name, body in zip(parts[1::2], parts[2::2]):
        ext = JS * (args.ext != "dts") + DTS * (args.ext != "js")
        if not name.endswith(ext) or "!!!! File" in body or "[DtsFileErrors]" in body:
            continue
        out.append((name, body))
    return out


def parsed_as(name):
    """The file is read as TypeScript, because in JavaScript the parser makes types out of JSDoc, and the printer shows them."""
    return re.sub(r"\.([cm]?)js(x?)$", r".\1ts\2", name.split("/")[-1])


cases, helpers = [], 0
work = tempfile.mkdtemp(prefix="tsb-print-")
for path in sorted(glob.glob(root + "/compiler/*.js") + glob.glob(root + "/conformance/*.js")):
    if args.only and args.only not in path:
        continue
    for name, body in emitted(path):
        # The emitted files have CRLF line ends unless the test asks for LF; the test's own files rarely do.
        lines = body.rstrip("\r\n").split("\n")
        if not all(l.endswith("\r") for l in lines[:-1]) or not body.endswith("\r\n") or len(lines) < 1:
            continue
        if "(this && this.__" in body:
            helpers += 1
            continue
        # A section that isn't the last is followed by what separates it from the next one.
        body = re.sub(r"(\r\n)+$", "\r\n", body)
        # The emitter adds this line, so it wasn't parsed. The printer drops comments at the end of a file that starts with
        # a parsed directive, as the reference does.
        body = body.removeprefix('"use strict";\r\n')
        if not body.strip():
            continue
        cases.append((os.path.basename(path), name, body))
for i, (_, _, body) in enumerate(cases):
    open(f"{work}/{i}.in", "w", newline="", encoding="utf-8", errors="surrogateescape").write(body)

failures = collections.Counter()
broken = {}


def run(chunk):
    start = 0
    out = tempfile.mkdtemp(dir=work)
    while start < len(chunk):
        listing = out + "/list"
        open(listing, "w").write("\n".join(f"{work}/{i}.in\t{parsed_as(cases[i][1])}\tcrlf" for i in chunk[start:]))
        p = subprocess.run([args.tsb, listing, out], capture_output=True, text=True, errors="replace")
        done = len(p.stdout.split("\n")) - 1
        for k in range(done):
            os.rename(f"{out}/{k}", f"{work}/{chunk[start + k]}.out")
        start += done
        if start < len(chunk):
            message = next((l for l in p.stderr.split("\n") if l.strip()), "?")[:200]
            failures[message] += 1
            broken[chunk[start]] = message
            start += 1


with ThreadPoolExecutor(args.jobs) as pool:
    list(pool.map(run, [list(range(k, len(cases), args.jobs)) for k in range(args.jobs)]))

same, shown = 0, 0
for i, (baseline, name, body) in enumerate(cases):
    got = None if i in broken else open(f"{work}/{i}.out", newline="", encoding="utf-8", errors="surrogateescape").read()
    if got == body:
        same += 1
    elif shown < args.show:
        shown += 1
        print(f"=== {baseline}: {name}  {broken.get(i, '')}")
        if got is not None:
            for l in list(difflib.unified_diff(body.split("\n"), got.split("\n"), "expected", "actual", lineterm="", n=1))[2:14]:
                print("  " + l.replace("\r", ""))
print(f"{same} of {len(cases)} files identical ({100 * same / max(1, len(cases)):.2f}%), {len(broken)} stopped the program; "
      f"{helpers} files with helpers left out")
for m, n in failures.most_common(15):
    print(f"{n:6} {m}")
