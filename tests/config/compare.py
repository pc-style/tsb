#!/usr/bin/env python3
"""Compares src/config with the reference and prints the match rate of each group.

usage: python3 tests/config/compare.py [-v] [GROUP ...]
  tsoptions   the reference's command-line baselines
  commands    random command lines, against the reference's own code
  globs       random file trees with random include and exclude patterns, against the reference's own code
Build the programs first: blood build tests/config --dev -o /tmp/config-dump (or set CONFIG_DUMP), and
tests/config/oracle/build.sh for the groups that run the reference."""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINES = Path.home() / "ref/ts/tsc/testdata/baselines/reference"
DUMP = os.environ.get("CONFIG_DUMP", "/tmp/config-dump")
ORACLE = Path.home() / "ref/config-oracle"
DEFAULTS = {
    "kind": "command", "cwd": "/project", "case_sensitive": True, "files": [], "args": [], "config": "",
    "extensions": [], "includes": [], "excludes": [], "depth": 0,
}


def dump(cases, program=DUMP):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
        for case in cases:
            case = DEFAULTS | case
            case["files"] = [{"text": "", "target": ""} | file for file in case["files"]]
            f.write(json.dumps(case) + "\n")
        f.flush()
        out = subprocess.run([program, f.name], capture_output=True, text=True)
    lines = out.stdout.splitlines()
    if out.returncode or len(lines) != len(cases):
        sys.exit(f"{program} failed after {len(lines)} of {len(cases)} cases:\n{out.stderr[-2000:]}")
    return [json.loads(line) for line in lines]


def tsoptions():
    """Command lines: each baseline has its arguments, options, files and errors."""
    cases, expected, skipped = [], [], []
    for path in sorted((BASELINES / "tsoptions/commandLineParsing").rglob("*.js")):
        name = f"{path.parent.name}/{path.name}"
        sections = dict(re.findall(r"(\w+)::\n(.*?)(?:\n\n(?=\w+::\n)|\Z)", path.read_text(), re.S))
        args = json.loads(sections["Args"])
        if "--optionName" in args:
            # The reference's test adds an option of this name to the table.
            skipped.append(name)
            continue
        if path.parent.name == "parseBuildOptions":
            cases.append({"kind": "build", "args": args})
            want = {
                "buildOptions": json.loads(sections["buildOptions"]),
                "compilerOptions": json.loads(sections["compilerOptions"]),
                "projects": sections["Projects"].strip("\n"),
            }
        else:
            cases.append({"kind": "command", "args": args})
            names = sections["FileNames"].strip("\n")
            want = {"raw": json.loads(sections["CompilerOptions"]), "spelledFileNames": names}
        expected.append((name, want | {"errors": sections["Errors"]}))
    for path in sorted((BASELINES / "tsoptions/removedWatchOptions").glob("*.js")):
        args = ["--watch", "--" + path.stem]
        tsc, build = path.read_text().splitlines(keepends=True)
        cases += [{"kind": "command", "args": args}, {"kind": "build", "args": args}]
        expected += [(f"{path.name} (tsc)", {"errors": tsc}), (f"{path.name} (build)", {"errors": build})]
    results = []
    for (name, want), got in zip(expected, dump(cases)):
        for key in ("spelledFileNames", "projects"):
            if key in got:
                got[key] = ",".join(got[key])
        results.append((name, want, {key: got[key] for key in want}))
    return results, skipped


def against_oracle(cases):
    """Runs both programs. A case the reference panics on has no expected result."""
    results, skipped = [], []
    for case, want, got in zip(cases, dump(cases, ORACLE), dump(cases)):
        if "panic" in want:
            skipped.append(f"{json.dumps(case)}: reference panics: {want['panic']}")
            continue
        want = {key: value for key, value in want.items()}
        results.append((json.dumps(case), want, {key: got.get(key) for key in want}))
    return results, skipped


def commands():
    pick = random.Random(7).choice
    names = re.findall(r'CommandLineOption \{ name: "(\w+)"', (ROOT / "src/config/declarations_generated.blood").read_text())
    values = ["true", "false", "null", "es5", "ES2022", "commonjs", "nodenext", "dom,es6", "es5,", ",", "a,b", "./x/../y",
              "/abs/dir/", "..", "\\\\host\\share", "1", "0", "-1", "+4", "x", "", " es5 ", "react-jsx", "lf", "en", "xx"]
    cases = []
    for _ in range(6000):
        args = []
        for _ in range(1 + pick(range(4))):
            name = pick(names)
            if pick(range(6)) == 0:
                at = pick(range(len(name)))
                name = name[:at] + pick(["", "x", name[at].swapcase()]) + name[at + 1 :]
            args.append(pick(["--", "--", "--", "-"]) + name)
            args += [pick(values) for _ in range(pick([0, 1, 1, 1, 2]))]
        cases.append({"kind": pick(["command", "command", "build"]), "args": args, "case_sensitive": pick([True, False])})
    return against_oracle(cases)


def globs():
    pick = random.Random(11).choice
    names = ["a", "b", "A", "src", "Src", ".git", "node_modules", "bower_components", "x.y", "lib", "z", "\u00e9"]
    files = ["a.ts", "A.ts", "b.ts", "b.d.ts", "ab.tsx", "c.js", "c.min.js", "C.MIN.js", ".h.ts", "k.json", "a..b.ts", "\u00e9.ts"]
    pieces = ["*", "**", "?", "*.ts", "*.min.js", "?.ts", "a*", "*b*.ts", "[a]", "..", ".", "*.*", "??.ts", ".*", "*.d.ts", "c.*.js"]
    cases = []

    def pattern():
        parts = [pick(names + pieces + pieces + files) for _ in range(1 + pick(range(4)))]
        return pick(["", "", "", "./", "/project/", "../", "/"]) + "/".join(parts) + pick(["", "", "", "/"])

    for _ in range(6000):
        tree, spelling, sensitive = {}, {}, pick([True, False])
        for _ in range(2 + pick(range(12))):
            depth = pick(range(4))
            path = "/".join([pick(["/project", "/project", "/project", "/other"])] + [pick(names) for _ in range(depth)] + [pick(files)])
            # One spelling per directory: which of two an insensitive file system keeps is not what this tests.
            for at in range(1, path.count("/")):
                parts = path.split("/")
                parts[at] = spelling.setdefault("/".join(parts[: at + 1]).lower(), parts[at])
                path = "/".join(parts) if not sensitive else path
            tree[path] = {"name": path}
        paths = {}
        for path in tree:
            paths.setdefault(path if sensitive else path.lower(), path)
        if pick(range(5)) == 0:
            paths["/project/link"] = "/project/link"
            tree["/project/link"] = {"name": "/project/link", "target": pick(["/project", "/other", "/project/src"])}
        # A path can't be a file and a directory at once.
        kept = [p for p in paths.values() if not any(q.lower().startswith(p.lower() + "/") for q in paths.values())]
        cases.append({
            "kind": "read_directory", "case_sensitive": sensitive, "files": [tree[p] for p in kept],
            "extensions": pick([[], [".ts", ".tsx", ".d.ts"], [".ts", ".js", ".json"]]),
            "includes": [pattern() for _ in range(pick([0, 1, 1, 2, 3]))],
            "excludes": [pattern() for _ in range(pick([0, 0, 1, 2]))], "depth": pick([0, 0, 0, 1, 2]),
        })
    return against_oracle(cases)


GROUPS = {"tsoptions": tsoptions, "commands": commands, "globs": globs}


def main():
    verbose = "-v" in sys.argv
    chosen = [a for a in sys.argv[1:] if a != "-v"] or list(GROUPS)
    failed = False
    for group in chosen:
        results, skipped = GROUPS[group]()
        bad = [(name, want, got) for name, want, got in results if want != got]
        failed |= bool(bad)
        print(f"{group}: {len(results) - len(bad)} of {len(results)} match, {len(skipped)} skipped")
        for name, want, got in bad[:20]:
            print(f"  differs: {name}")
            if verbose:
                for key in want:
                    if want[key] != got[key]:
                        print(f"    {key}\n      want {want[key]!r}\n      got  {got[key]!r}")
        if verbose:
            for name in skipped[:10]:
                print(f"  skipped: {name}")
    sys.exit(failed)


main()
