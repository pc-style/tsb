"""Compares tsb with tsc 7.1.2 on programs nobody wrote.

  python3 -I tests/differential/mutate.py [--count 500] [--seed 1] [--mutations 2] [--filter jsx] [--options "--strict"]

Each program is one of the reference's test files with a few tokens deleted, repeated, swapped or replaced by tokens from the
same file. Both compilers check it with the same options. Their output and exit codes must be equal, and with --emit so must the
files they write. Programs that differ are kept in --out with both outputs. The run prints the first line that differs in each,
grouped by error code.
"""

import argparse
import concurrent.futures
import os
import random
import re
import resource
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = Path.home() / "ref/ts/tsc/testdata/tests/cases"
TSC = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
TOKEN = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`|[A-Za-z_$][\w$]*|\d[\w.]*|=>|\.\.\.|[=!<>]=+|&&|\|\||\?\?|\s+|.""", re.S)
SWAPS = {"string": "number", "number": "string", "boolean": "string", "any": "unknown", "unknown": "any", "void": "never",
         "const": "let", "let": "const", "extends": "implements", "public": "private", "private": "protected", "class": "interface",
         "interface": "class", "true": "1", "null": "undefined", "undefined": "null", "async": "static", "?": "", "readonly": "",
         "&": "|", "|": "&", "keyof": "typeof", "===": "!==", "return": "throw"}


def mutate(text, rng, count):
    tokens = TOKEN.findall(text)
    solid = [i for i, t in enumerate(tokens) if not t.isspace() and not t.startswith(("//", "/*"))]
    names = [tokens[i] for i in solid if re.match(r"[A-Za-z_$]", tokens[i])]
    for _ in range(count if solid else 0):
        at = rng.choice(solid)
        kind = rng.random()
        if tokens[at] in SWAPS and kind < 0.6:
            tokens[at] = SWAPS[tokens[at]]
        elif re.match(r"[A-Za-z_$]", tokens[at]) and names and kind < 0.75:
            tokens[at] = rng.choice(names)
        elif kind < 0.85:
            tokens[at] = ""
        elif kind < 0.92:
            tokens[at] = tokens[at] + " " + tokens[at]
        else:
            other = rng.choice(solid)
            tokens[at], tokens[other] = tokens[other], tokens[at]
    return "".join(tokens)


def check(compiler, path, options, timeout, emit):
    output = ["--outDir", emit] if emit else ["--noEmit"]
    try:
        done = subprocess.run([compiler, *output, "--pretty", "false", "--singleThreaded", *options, path.name], cwd=path.parent,
                              capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timed out"
    text = done.stdout.decode(errors="replace")
    if done.returncode not in (0, 1, 2):
        text += f"exit code {done.returncode}\n" + done.stderr.decode(errors="replace")[:300]
    written = sorted((path.parent / emit).rglob("*.*")) if emit else []
    return f"{text}exit {done.returncode}\n" + "".join(f"==== {p.name}\n{p.read_text(errors='replace')}\n" for p in written)


def first_difference(expected, actual):
    left, right = expected.splitlines(), actual.splitlines()
    for a, b in zip(left + [""] * len(right), right + [""] * len(left)):
        if a != b:
            return a, b
    return "", ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--mutations", type=int, default=2, help="0 compares the files as they are")
    parser.add_argument("--filter", default="")
    parser.add_argument("--options", default="--strict --target es2022 --skipLibCheck")
    parser.add_argument("--extension", default="", help="the name each program gets, such as .js or .mts; default its own")
    parser.add_argument("--emit", action="store_true", help="compare the files they write as well")
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--tsb", type=Path, default=ROOT / "build/tsb")
    parser.add_argument("--out", type=Path, default=Path("/tmp/mutate"))
    options = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_STACK, (resource.getrlimit(resource.RLIMIT_STACK)[1],) * 2)

    files = [p for p in sorted(CASES.rglob("*.ts*")) if options.filter in str(p) and p.stat().st_size < 20_000]
    files = [p for p in files if not re.search(rb"@filename", p.read_bytes(), re.I)]
    shutil.rmtree(options.out, ignore_errors=True)
    rng = random.Random(options.seed)
    codes = []

    def one(number, source, text):
        folder = options.out / str(number)
        folder.mkdir(parents=True)
        path = folder / ("a" + (options.extension or source.suffix))
        path.write_text(text)
        flags = options.options.split() + (["--jsx", "preserve"] if source.suffix == ".tsx" else [])
        expected, actual = (check(c, path, flags, options.timeout, options.emit and name)
                            for name, c in (("tsc", TSC), ("tsb", options.tsb.resolve())))
        codes.extend(re.findall(r"error (TS\d+)", expected))
        # A few of tsc's messages follow the random order of Go's maps, so any answer it gives is right.
        for _ in range(8):
            if expected == actual:
                break
            expected = check(TSC, path, flags, options.timeout, options.emit and "tsc")
        if expected == actual:
            shutil.rmtree(folder)
            return None
        (folder / "expected").write_text(expected)
        (folder / "actual").write_text(actual)
        return number, source, *first_difference(expected, actual)

    work = []
    for number in range(options.count):
        source = rng.choice(files)
        work.append((number, source, mutate(source.read_text(errors="replace"), rng, options.mutations)))
    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
        differing = [r for r in pool.map(lambda w: one(*w), work) if r]
    groups = defaultdict(list)
    for number, source, a, b in differing:
        code = lambda line: (re.search(r"TS\d+", line) or re.search(r"trap: \S+|exit code \d+|timed out|$", line)).group()
        groups[code(a), code(b)].append((number, source, a, b))
    for (a, b), cases in sorted(groups.items(), key=lambda g: -len(g[1])):
        print(f"{len(cases)}x  expected {a or 'nothing'}, got {b or 'nothing'}")
        for number, source, left, right in cases[:3]:
            print(f"    {options.out}/{number}  {source.name}\n      - {left[:200]}\n      + {right[:200]}")
    print(f"{options.count - len(differing)} of {options.count} programs give equal output. tsc reported {len(codes)} errors with {len(set(codes))} codes.")
    sys.exit(1 if differing else 0)


if __name__ == "__main__":
    main()
