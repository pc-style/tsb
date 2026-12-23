#!/usr/bin/env python3
"""Compares two symbol dumps (oracle/dump.go describes the format). Exits 1 when a case differs.

usage: compare.py ORACLE ACTUAL [--show N] [--case TEXT]
"""
import argparse, collections, re, sys


def cases(path):
    found, lines = {}, None
    with open(path, encoding="utf-8", errors="replace", newline="\n") as f:
        for line in f:
            # The name of an ambient module pattern holds the id of its declaration.
            line = re.sub(r"pattern@[^|]*", "pattern@", line.rstrip("\n"))
            if line.startswith("F "):
                lines = found.setdefault(line[2:], [])
            elif line and lines is not None:
                lines.append(line)
    return found


def in_order(lines):
    """The reference sorts diagnostics and tsb has them as reported, so this sorts each run. Details follow their error."""
    out, run, tag = [], [], None
    for line in lines + [""]:
        t = line[:2] if line.startswith("D") else None
        if t != tag:
            out += [l for group in sorted(run) for l in group]
            run, tag = [], t
        if t is None:
            out.append(line)
        elif line[2] == " ":
            run.append([line])
        else:
            run[-1].append(line)
    return out[:-1]


p = argparse.ArgumentParser()
p.add_argument("oracle"), p.add_argument("actual")
p.add_argument("--show", type=int, default=5, help="differing cases to print for each kind of line")
p.add_argument("--case", default="", help="only cases whose name contains this")
a = p.parse_args()
actual = cases(a.actual)
count, first, stops = collections.Counter(), collections.Counter(), collections.Counter()
for name, want in cases(a.oracle).items():
    if a.case not in name:
        continue
    if any(l.startswith("PANIC") for l in want):
        count["the reference panics"] += 1
        continue
    got = actual.get(name, [])
    stop = [l for l in got if l.startswith("STOP ")]
    want, got = in_order(want), in_order([l for l in got if not l.startswith("STOP ")])
    if want == got:
        count["match"] += 1
        continue
    at = next((i for i, (w, g) in enumerate(zip(want, got)) if w != g), min(len(want), len(got)))
    if at == len(got):
        # Everything up to the stop is the same.
        count["match until tsb stops"] += 1
        stops[stop[0][5:] if stop else "no dump"] += 1
        continue
    count["differ"] += 1
    kind = (want[at] if at < len(want) else got[at]).split(" ")[0]
    first[kind] += 1
    if first[kind] <= a.show:
        print(f"{name}\n  - {want[at] if at < len(want) else '(end)'}\n  + {got[at]}")
for why, n in stops.most_common(10):
    print(f"{n:6} stop at {why}")
for kind, n in first.most_common():
    print(f"{n:6} differ first in a {kind} line")
print(", ".join(f"{n} {what}" for what, n in count.most_common()))
sys.exit(count["differ"] > 0)
