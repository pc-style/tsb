#!/usr/bin/env python3
"""Rewrites a callgrind file so that inlined code counts for the function it was written in.

  inlined.py IN.cg BINARY OUT.cg

IN.cg is from count.sh with VALGRIND_OPTS=--dump-instr=yes, and BINARY is the program that was counted, with its symbols. Give
OUT.cg of both compilers to compare.py. Otherwise a function that gets inlined seems to become free, and its cost moves to the
parts of its callers. Each instruction, and each call, goes to the innermost function that compare.py knows from the reference:
a small accessor still counts for the function that uses it. Needs llvm-symbolizer (apt-get install llvm).
"""
import collections, re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare  # noqa: E402


def read(path):
    """(function, address) -> cost, and (function, address, callee) -> [calls, inclusive cost]."""
    names, own, calls = {}, collections.Counter(), {}
    function = callee = count = None
    address = 0

    def name(text):
        m = re.match(r"\((\d+)\)(?: (.*))?$", text.strip())
        if m[2]:
            names[m[1]] = m[2]
        return names[m[1]]

    for text in open(path, errors="replace"):
        if text[0] in "0123456789+-*":
            where, _, *cost = text.split()
            address = int(where, 16) if where.startswith("0x") else address if where == "*" else address + int(where)
            cost = int(cost[0]) if cost else 0
            if count is None:
                own[(function, address)] += cost
            else:
                entry = calls.setdefault((function, address, callee), [0, 0])
                entry[0] += count
                entry[1] += cost
                count = None
        elif text.startswith("fn="):
            function = name(text[3:])
        elif text.startswith("cfn="):
            callee = name(text[4:])
        elif text.startswith("calls="):
            count = int(text[6:].split()[0])
    return own, calls


def frames(binary, addresses):
    """The functions whose code is at each address, the innermost first."""
    asked = "".join(f"{a:#x}\n" for a in addresses)
    out = subprocess.run(["llvm-symbolizer", "-e", binary, "--functions=linkage", "--inlines", "--output-style=GNU", "-a"],
                         input=asked, capture_output=True, text=True, check=True).stdout.splitlines()
    result, stack, i = {}, None, 0
    while i < len(out):
        if re.fullmatch(r"0x[0-9a-f]+", out[i]):
            stack = result.setdefault(int(out[i], 16), [])
            i += 1
        else:
            name = out[i]
            # The debug information of tsrs has line tables only, and names an inlined function without its crate. The next line is
            # the place in the source.
            if "::" not in (plain := compare.without_generics(name)) and (m := re.search(r"/(tsrs_\w+)/src/(\w+)", out[i + 1])):
                name = f"{m[1]}::{m[2]}::{plain}"
            stack.append(name)
            i += 2
    return result


def main(source, binary, target):
    rust = "tsrs" in open(source, errors="replace").read(400)
    noise = r"'\d+$|\.llvm\.\d+|::h[0-9a-f]{16}|\[[0-9a-f]{16}\]" if rust else r"^blood\$(tsb_)?|\$[0-9a-f]{32}|_[0-9a-f]{40,}|'\d+$|\.llvm\.\d+"
    own, calls = read(source)
    stacks = frames(binary, sorted({a for _, a in own} | {a for _, a, _ in calls}))
    chosen, moved = {}, 0

    def writer(function, address):
        key = (function, address)
        if key not in chosen:
            stack = [re.sub(noise, "", f) for f in stacks.get(address, [])]
            # The last frame is the function itself, which callgrind names too.
            chosen[key] = next((f for f in stack[:-1] if (to := compare.owner(f, rust)) and to[0] == "checker"), function)
        return chosen[key]

    costs, edges = collections.Counter(), {}
    for (function, address), cost in own.items():
        to = writer(function, address)
        costs[to] += cost
        moved += cost if to != function else 0
    for (function, address, callee), (count, inclusive) in calls.items():
        entry = edges.setdefault((writer(function, address), callee), [0, 0])
        entry[0] += count
        entry[1] += inclusive
    by_function = collections.defaultdict(list)
    for (function, callee), entry in edges.items():
        by_function[function].append((callee, entry))
    with open(target, "w") as out:
        out.write("# callgrind format\n" + ("cmd: tsrs\n" if rust else "") + "positions: line\nevents: Ir\n\n")
        for function in costs.keys() | by_function.keys():
            out.write(f"fn={function}\n0 {costs[function]}\n")
            for callee, (count, inclusive) in by_function[function]:
                out.write(f"cfn={callee}\ncalls={count} 0\n0 {inclusive}\n")
    print(f"{sum(costs.values()) / 1e6:.0f} million instructions, {moved / 1e6:.0f} of them in inlined functions of the checker")


if __name__ == "__main__":
    main(*sys.argv[1:])
