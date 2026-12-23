#!/usr/bin/env python3
"""Compares two binder dumps (tests/bind/oracle/main.go describes the format) and reports the match rate.

usage: compare.py ORACLE ACTUAL [--show N] [--file PATH] [--list]

Every file lands in exactly one class:
  match   the tree and everything the binder computed are the same
  tree    the parsers disagree on the tree, so the binder's result can't be judged
  crash   no dump for the file, or a cut-off one
  bind    the tree is the same and the binder's result is not
"""
import argparse, collections, sys

SECTIONS = {"C": "symbol count", "B": "node data", "G": "global exports", "P": "ambient module patterns", "S": "symbols",
            "L": "flow graph", "D": "diagnostics", "DR": "diagnostics", "DRR": "diagnostics", "R": "name resolution",
            "Q": "references"}


def files(path):
    name, lines = None, []
    with open(path, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        for line in f:
            if line.startswith("F "):
                if name is not None:
                    yield name, lines
                name, lines = line[2:-1], []
            else:
                lines.append(line)
    if name is not None:
        yield name, lines


def tree(lines):
    return [l for l in lines if l[0] in "HN"]


def bound(lines):
    return [l for l in lines if l[0] not in "HN"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("oracle"), p.add_argument("actual")
    p.add_argument("--show", type=int, default=5, help="differing files to print per class")
    p.add_argument("--file", help="only files whose path contains this")
    p.add_argument("--list", action="store_true", help="print every file that doesn't match, with its class")
    a = p.parse_args()
    rest, ahead = files(a.actual), {}

    def take(name):
        """The actual dump of `name`. Both dumps follow list.txt, so this rarely reads ahead."""
        while name not in ahead:
            entry = next(rest, None)
            if entry is None:
                return None
            ahead[entry[0]] = entry[1]
        return ahead.pop(name)

    count, first, shown = collections.Counter(), collections.Counter(), collections.Counter()
    suites = collections.defaultdict(collections.Counter)
    for name, want in files(a.oracle):
        if a.file and a.file not in name:
            continue
        got = take(name)
        if got is None or not got or got[-1] != "E\n":
            kind, w, g = "crash", [], got[-1:] if got else []
        elif want == got[:-1]:
            kind = "match"
        elif tree(want) != tree(got):
            kind, w, g = "tree", tree(want), tree(got)
        else:
            kind, w, g = "bind", bound(want), bound(got[:-1])
        count[kind] += 1
        suites[name.split("/")[0]][kind] += 1
        if kind == "match":
            continue
        at = next((i for i, (x, y) in enumerate(zip(w, g)) if x != y), min(len(w), len(g)))
        if kind == "bind":
            tag = (w[at] if at < len(w) else g[at]).split(" ", 1)[0]
            first[SECTIONS.get(tag, tag)] += 1
        if a.list:
            print(kind, name)
        elif shown[kind] < a.show:
            shown[kind] += 1
            print(f"--- {kind} {name}")
            for x in w[at:at + 3]:
                print("  want", x.rstrip("\n")[:300])
            for x in g[at:at + 3]:
                print("  got ", x.rstrip("\n")[:300])
    total = sum(count.values())
    judged = count["match"] + count["bind"]
    print(f"{total} files: " + ", ".join(f"{count[k]} {k}" for k in ("match", "bind", "tree", "crash")))
    print(f"match rate {100 * count['match'] / max(total, 1):.2f}% of all files, "
          f"{100 * count['match'] / max(judged, 1):.2f}% of the {judged} whose trees agree")
    if first:
        print("first difference in: " + ", ".join(f"{k} {n}" for k, n in first.most_common()))
    for s, c in sorted(suites.items()):
        print(f"  {s:12} " + ", ".join(f"{c[k]} {k}" for k in ("match", "bind", "tree", "crash") if c[k]))
    return 0 if count["match"] == total else 1


if __name__ == "__main__":
    sys.exit(main())
