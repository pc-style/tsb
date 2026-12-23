"""Compares tsb with tsc 7.1.2 on programs nobody wrote.

  python3 -I tests/differential/mutate.py [--count 500] [--seed 1] [--mutations 2] [--filter jsx] [--options "--strict"] [--files 30] [--checkers 4]

Each program is one of the reference's test files with a few tokens deleted, repeated, swapped or replaced by tokens from the
same file. Both compilers check it with the same options. Their output and exit codes must be equal, and so must the numbers of types
and instantiations. With --emit, the files they write must be equal as well. Programs that differ are kept in --out with both outputs. The run prints the first line that differs in each,
grouped by error code.
"""

import argparse
import concurrent.futures
import os
import random
import re
import resource
import shutil
import sys
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from packages import TIMED_OUT, TSC, run, threads  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CASES = Path.home() / "ref/ts/tsc/testdata/tests/cases"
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


def only_syntax(text):
    """Whether a program has syntax errors, so that it isn't checked. tsc makes a few types even so, and tsb fewer."""
    codes = re.findall(r"error TS(\d+)", text)
    return bool(codes) and all(re.fullmatch(r"1\d{3}|17\d{3}|80\d\d|2427|2457|2657|2754|2809|2819|618[89]|18009|18016|18026|18030", code) for code in codes)


def check(compiler, folder, names, options, timeout, emit):
    answer = run(compiler, folder, [*(["--outDir", emit] if emit else ["--noEmit"]), *options, *names], timeout)
    written = sorted((folder / emit).rglob("*.*")) if emit else []
    counts = "" if only_syntax(answer["text"]) else "".join(f"{key}: {answer['counts'].get(key)}\n" for key in ("Types", "Instantiations"))
    return (answer["text"] + counts
            + "".join(f"==== {p.name}\n{p.read_text(errors='replace')}\n" for p in written))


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
    parser.add_argument("--mutations", type=int, default=2, help="0 takes each file once, as it is")
    parser.add_argument("--files", type=int, default=1, help="files in each program")
    parser.add_argument("--filter", default="")
    parser.add_argument("--options", default="--strict --target es2022 --skipLibCheck")
    parser.add_argument("--extension", default="", help="the name each program gets, such as .js or .mts; default its own")
    parser.add_argument("--checkers", type=int, default=1)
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
    codes, unknown = [], []

    def one(number, sources, texts):
        folder = options.out / str(number)
        folder.mkdir(parents=True)
        names = [f"a{i or ''}{options.extension or source.suffix}" for i, source in enumerate(sources)]
        for name, text in zip(names, texts):
            (folder / name).write_text(text)
        jsx = any(source.suffix == ".tsx" for source in sources)
        if len(names) > 1:
            # One file with a syntax error would keep all others from being checked.
            broken = run(TSC, folder, ["--noEmit", "--noCheck", *options.options.split(), *names], options.timeout)["text"]
            names = [name for name in names if not re.search(rf"^{re.escape(name)}\(", broken, re.M)]
        flags = threads(options.checkers) + options.options.split() + (["--jsx", "preserve"] if jsx else [])
        expected, actual = (check(c, folder, names, flags, options.timeout, options.emit and name)
                            for name, c in (("tsc", TSC), ("tsb", options.tsb.resolve())))
        if expected.startswith(TIMED_OUT):
            unknown.append(number)
            shutil.rmtree(folder)
            return None
        codes.extend(re.findall(r"error (TS\d+)", expected))
        # A few of tsc's messages follow the random order of Go's maps, so any answer it gives is right.
        for _ in range(8):
            if expected == actual:
                break
            expected = check(TSC, folder, names, flags, options.timeout, options.emit and "tsc")
        if expected == actual:
            shutil.rmtree(folder)
            return None
        (folder / "expected").write_text(expected)
        (folder / "actual").write_text(actual)
        return number, sources, *first_difference(expected, actual)

    work = []
    if options.mutations == 0:
        options.count = min(options.count, -(-len(files) // options.files))
    for number in range(options.count):
        start = number * options.files
        sources = [rng.choice(files) for _ in range(options.files)] if options.mutations else files[start:start + options.files]
        work.append((number, sources, [mutate(source.read_text(errors="replace"), rng, options.mutations) for source in sources]))
    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
        differing = [r for r in pool.map(lambda w: one(*w), work) if r]
    groups = defaultdict(list)
    for number, sources, a, b in differing:
        code = lambda line: (re.search(r"TS\d+|^Types|^Instantiations", line) or re.search(r"trap: \S+|exit code \d+|timed out|$", line)).group()
        groups[code(a), code(b)].append((number, sources, a, b))
    for (a, b), cases in sorted(groups.items(), key=lambda g: -len(g[1])):
        print(f"{len(cases)}x  expected {a or 'nothing'}, got {b or 'nothing'}")
        for number, sources, left, right in cases[:3]:
            print(f"    {options.out}/{number}  {' '.join(source.name for source in sources[:3])}\n      - {left[:200]}\n      + {right[:200]}")
    print(f"{options.count - len(differing) - len(unknown)} of {options.count} programs give equal output, {len(unknown)} weren't compared "
          f"because tsc timed out. tsc reported {len(codes)} errors with {len(set(codes))} codes.")
    sys.exit(1 if differing else 0)


if __name__ == "__main__":
    main()
