#!/usr/bin/env python3
"""callers.py CALLGRIND_FILE NAME... : who calls a function, how often, and the inclusive instructions of those calls."""
import re, sys
names, by = {}, {}
clean = lambda s: re.sub(r"^blood\$(tsb_)?|\$[0-9a-f]{32}|_[0-9a-f]{40,}|'\d+$|\.llvm\.\d+", "", s)
def name(s):
    m = re.match(r"\((\d+)\)(?: (.*))?$", s.strip())
    if not m: return s.strip()
    if m[2]: names[m[1]] = m[2]
    return names[m[1]]
cur = callee = None; n = None
for line in open(sys.argv[1], errors="replace"):
    if line.startswith("fn="): cur = clean(name(line[3:]))
    elif line.startswith("cfn="): callee = clean(name(line[4:]))
    elif line.startswith("calls="): n = int(line[6:].split()[0])
    elif n is not None:
        e = by.setdefault(callee, {}).setdefault(cur, [0, 0]); e[0] += n; e[1] += int(line.split()[-1]); n = None
for want in sys.argv[2:]:
    for callee in [c for c in by if c == want or c.endswith("." + want)]:
        rows = sorted(by[callee].items(), key=lambda x: -x[1][0]); print(f"== {callee}: {sum(v[0] for _, v in rows)} calls")
        for f, (k, i) in rows[:14]: print("%10d calls %8.1fM incl  %s" % (k, i / 1e6, f[:90]))
