#!/usr/bin/env python3
"""calls.py CALLGRIND_FILE [N]: self instructions, calls and instructions per call of the top functions."""
import re, sys
names, self_, calls = {}, {}, {}
def name(s):
    m = re.match(r"\((\d+)\)(?: (.*))?$", s.strip())
    if not m: return s.strip()
    if m[2]: names[m[1]] = m[2]
    return names[m[1]]
cur = callee = None; skip = False
for line in open(sys.argv[1], errors="replace"):
    if line.startswith("fn="): cur = name(line[3:])
    elif line.startswith("cfn="): callee = name(line[4:])
    elif line.startswith("calls="):
        calls[callee] = calls.get(callee, 0) + int(line[6:].split()[0])
        skip = True
    elif line[:1].isdigit() or line[:1] in "+-*":
        if skip: skip = False; continue
        p = line.split()
        if len(p) > 1 and cur: self_[cur] = self_.get(cur, 0) + int(p[1])
clean = lambda s: re.sub(r"^blood\$(tsb_)?|\$[0-9a-f]{32}|_[0-9a-f]{40,}|'\d+$", "", s)
m, k = {}, {}
for f, v in self_.items(): m[clean(f)] = m.get(clean(f), 0) + v
for f, v in calls.items(): k[clean(f)] = k.get(clean(f), 0) + v
t = sum(m.values()); print("total %.0fM" % (t / 1e6))
for f, v in sorted(m.items(), key=lambda x: -x[1])[:int(sys.argv[2]) if len(sys.argv) > 2 else 60]:
    print("%6.2f%% %8.1fM %12d calls %8.0f each  %s" % (100 * v / t, v / 1e6, k.get(f, 0), v / max(1, k.get(f, 0)), f[:80]))
