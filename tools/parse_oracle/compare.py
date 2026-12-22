#!/usr/bin/env python3
"""Compares tsb's parser with the reference's over ~/ref/corpus.list (build.sh makes both).

usage: compare.py TSB_PARSE_DUMP [--only SUBSTRING] [--show N] [--section T|D|F|J] [--list FILE]

Prints, for each section of the dump (see main.go), how many files are identical. A file where either program fails
counts as a mismatch in every section. With --show, prints the first difference of N mismatching files.
"""
import argparse, collections, difflib, os, subprocess, sys, tempfile

ap = argparse.ArgumentParser()
ap.add_argument("tsb")
ap.add_argument("--only")
ap.add_argument("--show", type=int, default=0)
ap.add_argument("--section", default="TDFJ")
ap.add_argument("--list", default=os.path.expanduser("~/ref/corpus.list"))
args = ap.parse_args()
oracle = os.path.expanduser("~/ref/oracle/parse_oracle")

paths = [p for p in open(args.list).read().split() if not args.only or args.only in p]


def run(program, paths):
    """path -> {section: hash}, or {} for a file the program failed on. A trap ends the process, so go on after it."""
    result, start = {}, 0
    while start < len(paths):
        with tempfile.NamedTemporaryFile("w", suffix=".list") as f:
            f.write("\n".join(paths[start:]))
            f.flush()
            p = subprocess.run([program, "hash", f.name], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               errors="replace")
        lines = p.stdout.split("\n")[:-1]
        for line in lines:
            path, *columns = line.split("\t")
            result[path] = dict(c.split(":", 1) for c in columns if c[1:2] == ":")
        start += len(lines)
        if start < len(paths):
            message = (p.stderr.strip().split("\n") or [""])[0][:200]
            failures[message].append(paths[start])
            result[paths[start]] = {}
            start += 1
    return result


def sections(program, path):
    p = subprocess.run([program, "dump", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    out, name = {}, "?"
    for line in p.stdout.split("\n"):
        if line.startswith("== "):
            name = line[3:]
            out[name] = []
        else:
            out.setdefault(name, []).append(line)
    return out


failures = collections.defaultdict(list)
want = run(oracle, paths)
got = run(args.tsb, paths)
bad = collections.defaultdict(list)
for path in paths:
    for s in "TDFJ":
        if not want[path] or want[path].get(s) != got[path].get(s):
            bad[s].append(path)
for s, name in (("T", "tree"), ("D", "diagnostics"), ("F", "file fields"), ("J", "jsdoc")):
    ok = len(paths) - len(bad[s])
    print(f"{name:12} {ok}/{len(paths)} files identical ({100 * ok / max(1, len(paths)):.2f}%)")
for message, files in sorted(failures.items(), key=lambda e: -len(e[1]))[:20]:
    print(f"failed on {len(files)}: {message}  e.g. {files[0]}")

shown = 0
for s in args.section:
    for path in bad[s]:
        if shown == args.show:
            sys.exit(1)
        if not got[path]:
            continue
        shown += 1
        a, b = sections(oracle, path).get(s, []), sections(args.tsb, path).get(s, [])
        print(f"\n{path} [{s}]  - reference  + tsb")
        diff = [l for l in difflib.unified_diff(a, b, lineterm="", n=3)][2:]
        print("\n".join(diff[:24]))
sys.exit(1 if any(bad[s] for s in args.section) else 0)
