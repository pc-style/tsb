#!/usr/bin/env python3
"""Repairs the two ownership errors that ported checker code hits most, in place, until `blood check` stops reporting them:

  live_view               c.f(c.g(x))         where f reads c and g changes it
  aliased_call_arguments  c.f(x, c.any_type)  once f can change c, which it can as soon as its stub is ported

Both get a local on the line before. Lines where that would change what runs (after `&&`, in a closure, ...) are printed for
you to fix by hand.  usage: tools/port/hoist.py [path regex, default src/check/]
"""
import json
import re
import subprocess
import sys

pattern = sys.argv[1] if len(sys.argv) > 1 else "src/check/"
AT = re.compile(r"at (src/\S+?\.blood):(\d+):(\d+)")
FIELD = re.compile(r"(?<=[(,\[ ])c\.(\w+)\b(?![(.\[]| =)")
UNSAFE = re.compile(r"&&|\|\||=>|\{ ")


def call_end(line, i):
    depth, quoted = 0, False
    for k in range(i, len(line)):
        ch = line[k]
        if ch == '"':
            quoted = not quoted
        if quoted:
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return k
    return -1


def local_name(lines, at, name):
    near = "\n".join(lines[max(0, at - 60):at + 60])
    name = {"type": "ty", "match": "matched"}.get(name, name)
    out, k = name, 2
    while re.search(rf"\blet {out}\b|\b{out}:|\b{out} in\b", near):
        out, k = f"{name}{k}", k + 1
    return out


def hoist(lines, at, start, end, name):
    """Moves lines[at][start:end] to a local on the line before."""
    line = lines[at]
    if UNSAFE.search(line[:start]) or re.match(r"\s*(\} else if|while|\|\||&&|pub fn|fn)", line) or not re.match(r"\s*(let|return|if|for|match|c\.|[\w.]+ [|&]?=|[\w.]+\()", line):
        return False
    name = local_name(lines, at, name)
    lines[at] = line[:start] + name + line[end:]
    lines.insert(at, f"{re.match(r'\s*', line)[0]}let {name} = {line[start:end]}")
    return True


def repair(lines, at, col, kind):
    line = lines[at]
    if kind == "live_view":
        calls = [m for m in re.finditer(r"\bc\.\w+\(", line)]
        m = next((m for m in calls if m.start() < col <= m.end()), None) or next((m for m in calls if m.start() >= col - 2), None)
        end = call_end(line, m.end() - 1) if m else -1
        return end >= 0 and hoist(lines, at, m.start(), end + 1, re.sub(r"^(get|resolve|check)_", "", m[0][2:-1]))
    m = next((m for m in FIELD.finditer(line) if m.start() >= col - 1), None)
    return bool(m) and hoist(lines, at, m.start(), m.end(), m[1])


for _ in range(20):
    out = subprocess.run(["blood", "--json", "check"], capture_output=True, text=True).stdout
    jobs, by_hand, fixed = set(), [], 0
    for d in json.loads(out).get("diagnostics", []):
        text = d if isinstance(d, str) else json.dumps(d)
        kind = next((k for k in ("live_view", "aliased_call_arguments") if k in text), None)
        m = AT.search(text)
        if kind and m and re.search(pattern, m[1]):
            jobs.add((m[1], int(m[2]), int(m[3]), kind))
    for path, row, col, kind in sorted(jobs, reverse=True):
        lines = open(path).read().split("\n")
        if repair(lines, row - 1, col, kind):
            fixed += 1
            open(path, "w").write("\n".join(lines))
        else:
            by_hand.append(f"{path}:{row}:{col} {kind}: {lines[row - 1].strip()[:140]}")
    if not fixed:
        break
print("\n".join(by_hand) or "none left")
