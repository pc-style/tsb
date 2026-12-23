#!/usr/bin/env python3
"""Finds functions that save registers for a path they rarely take.

  frames.py FILE BINARY [N]      the N functions that spend most on it (60 by default)

A function that may call another saves up to 15 instructions' worth of registers before it knows whether it will. When most calls return
without calling anything, move the rare path into a function of its own with `@inline(never)`, and mark what is left `@inline`.

Columns: million instructions spent on saving registers, calls, instructions of that in one call, the share of calls that call something
(an upper bound), the function, and what it calls most. FILE is a callgrind file with the addresses of instructions:
  VALGRIND_OPTS=--dump-instr=yes tools/profile/count.sh BINARY PROJECT FILE
"""
import collections, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import causes

FRAME = (["rbp", "rsp"], ["rsp", "rbp"])
def saves(i):
    args = [a.strip() for a in i.args]
    return i.op in ("push", "pop", "leave") or i.op in ("sub", "add", "lea") and args[:1] == ["rsp"] or i.op == "mov" and args in FRAME

def main(profile, binary, top=60):
    count, calls, syms, _, _ = causes.load(profile, binary)
    names, rows = dict(syms), []
    for start, ins in causes.functions(binary, {a for a, n in calls.items() if n > 20000 and a in names}, syms):
        frame, to = 0, collections.Counter()
        for i in ins:
            if saves(i): frame += count[i.addr]
            elif i.op == "call": to[names.get(i.target, "?")] += count[i.addr]
        share = sum(to.values()) / calls[start]
        if share < 0.35: rows.append((frame, calls[start], share, names[start], [n for n, v in to.most_common(3) if v]))
    rows.sort(key=lambda r: -r[0])
    print("%.0f million in %d functions" % (sum(r[0] for r in rows) / 1e6, len(rows)))
    for frame, n, share, name, to in rows[:int(top)]:
        print("%7.1f %9d %5.1f %4.0f%%  %s%s" % (frame / 1e6, n, frame / n, share * 100, name, "  calls " + ", ".join(to) if to else ""))

if __name__ == "__main__":
    if not 3 <= len(sys.argv) <= 4: sys.exit(__doc__)
    main(*sys.argv[1:])
