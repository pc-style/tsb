#!/usr/bin/env python3
"""Compares where tsb and tsrs, the Rust port of the same checker, spend the instructions of one check.

  compare.py parts TSB TSRS [TSRS_WITHOUT_SHORTCUTS]     a table of the parts of a check, in millions, that adds up
  compare.py functions TSB TSRS PART                     the functions of one part, such as "relations", in millions
  compare.py calls TSB TSRS [N]                          the N functions that tsb calls more often, by the reference's names
  compare.py callers TSB TSRS NAME...                    who calls a function in each compiler

The arguments are callgrind files from count.sh. For `parts` and `functions`, pass them through inlined.py first: otherwise a function
that gets inlined seems to be free, and the parts of its callers seem to cost more. `calls` and `callers` need builds that inline
nothing. research/tsrs-gap.md has the commands for every build. TSRS is the folder of tsrs's source, for lines that the compiler
inlined; by default ~/ref/tsrs-src/tsrs.
"""
import bisect, collections, glob, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GO = Path.home() / "ref/ts/tsc/internal/checker"
NOT_CHECKER = {"types", "stringer_generated", "links", "tracer", "clearablemap"}

# A part of the checker by the start of the tsb file that has the function, then by the Go file.
PARTS = [
    ("relater", "relations"), ("inference|infer_types", "inference"), ("instantiate|map_types", "instantiation"),
    ("typenodes_conditional", "conditional types"), ("members|structured", "member resolution"), ("unions", "unions, intersections"),
    ("access", "indexed and property access"), ("flow", "control flow"), ("contextual", "contextual types"), ("calls", "calls, overloads"),
    ("expressions|jsx", "expressions"), ("statements|grammar|evaluator|language", "statements, declarations"),
    ("typenodes", "type nodes, declared types"), ("symbols|resolve_name|exports|utilities$", "symbols, names"), ("signatures", "signatures"),
    ("display|nodebuilder|errors|emit|services", "printing, errors, services"),
]
GO_PARTS = {"relater": "relations", "inference": "inference", "mapper": "instantiation", "flow": "control flow", "jsx": "expressions",
            "grammarchecks": "statements, declarations"}
# Functions that only the ports have, or whose file says little about them.
NAMED = {
    "member resolution": "get_property_at get_member_hashed get_member get_inherited_layout_member get_slots signatures_of_structured_type "
                         "new_mapped_type_member structured_member structured_property_at structured_properties structured_members "
                         "lazy_slots set_structured_type_members",
    "instantiation": "map_type_with map_other escape_mapper map_type_ex map_type_parameter map_type_parameters "
                     "contains_type_parameter_reference find_active_mapper push_active_mapper pop_active_mapper "
                     "get_conditional_type_key is_non_deferred_type_reference",
    "relations": "maybe_stack_has maybe_stack_push intersection_has_matching_recursion_identity is_deeply_nested_on_stack",
    "unions, intersections": "merge_ascending_runs add_type",
    "sorting, comparing": "compare_types_same_flags",
}
NAMED = {name: part for part, names in NAMED.items() for name in names.split()}
# Helpers whose names say nothing about the part they work for.
GENERAL = {"add", "clear", "contains", "for_each_type", "get", "hash", "len", "map", "merge", "name", "reserve", "set", "union_types", "write_alias",
           "write_byte", "write_generic_type_references", "write_type", "write_types", "write_uint32", "write_uint64"}
PATTERNS = [(r"compare_(symbols|nodes|types|type_|object_types)|sort_symbols", "sorting, comparing"),
            (r"new_(object|intersection|conditional|union)|get_type_instantiation_key|is_type_reference_with", "instantiation")]


def snake(name):
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name).lower()


def reference_functions():
    found = {}
    for path in sorted(GO.glob("*.go")):
        if path.stem.endswith("_test") or path.stem in NOT_CHECKER:
            continue
        for m in re.finditer(r"^func (?:\((\w+) \*?(\w+)(?:\[[^\]]*\])?\) )?(\w+)", path.read_text(), re.M):
            if not (path.stem == "mapper" and m[2]):
                found.setdefault(snake(m[3]), path.stem)
    return found


REFERENCE = reference_functions()
FILES = {m[1]: Path(path).stem for path in sorted(glob.glob(f"{ROOT}/src/check/*.blood"), reverse=True)
         for m in re.finditer(r"^\s*(?:pub |priv )?fn (?:\w+\.)?(\w+)", Path(path).read_text(), re.M)}
known = {}


def reference_name(name):
    """The reference's name for a function of a port, without the endings a port adds when it splits one; or None."""
    if name in GENERAL:
        return None
    if name not in known:
        short = name
        while short not in REFERENCE and short not in NAMED and "_" in short:
            short = short.rsplit("_", 1)[0]
        known[name] = short if (short in REFERENCE or short in NAMED) and (short == name or "_" in short) else None
    return known[name]


def part_of(name):
    if name in NAMED:
        return NAMED[name]
    for pattern, part in PATTERNS:
        if re.match(pattern, name):
            return part
    for pattern, part in PARTS:
        if re.match(pattern, FILES.get(name, "")):
            return part
    return GO_PARTS.get(REFERENCE.get(name)) or "other checker functions"


def without_generics(name):
    while (shorter := re.sub(r"<[^<>]*>", "", name)) != name:
        name = shorter
    return name


def owner(symbol, rust):
    """What a function belongs to: ("checker", reference name) or (part,). None passes its cost on to its callers."""
    if rust:
        if "tsrs_checker::" in symbol:
            names = re.findall(r"::(\w+)", re.sub(r"::\{closure[^}]*\}|<[^<>]*>", "", symbol))
            name = reference_name(names[-1]) if names else None
            return ("checker", name) if name else None
        if "tsrs_binder::nameresolver::" in symbol:  # Methods of the checker in tsb.
            return ("checker", "resolve_name")
        if re.search(r"tsrs_(parser|scanner)::", symbol):
            return ("parse",)
        return ("bind",) if re.search(r"tsrs_binder::(binder|bind)", symbol) else None
    if m := re.match(r"ts\.(?:Checker|Relater|Inference\w*|Flow\w*)\.(\w+)", symbol):
        name = reference_name(m[1])
        return ("checker", name) if name else None
    # The parser leaves the parents of a file's nodes to `adopt_from`.
    if re.match(r"ts\.(Parser|Scanner|JsDoc\w*)\.|ts\.Ast\.adopt_from\b", symbol):
        return ("parse",)
    return ("bind",) if symbol.startswith("ts.Binder.") else None


def read(path):
    """Instructions by function, [calls, inclusive instructions] by (caller, callee), instructions by (function, file, line)."""
    rust = "tsrs" in open(path, errors="replace").read(400)
    noise = r"'\d+$|\.llvm\.\d+|::h[0-9a-f]{16}|\[[0-9a-f]{16}\]" if rust else r"^blood\$(tsb_)?|\$[0-9a-f]{32}|_[0-9a-f]{40,}|'\d+$|\.llvm\.\d+"
    names, files, own, calls, lines = {}, {}, collections.Counter(), {}, collections.Counter()

    def name(text, table):
        m = re.match(r"\((\d+)\)(?: (.*))?$", text.strip())
        if not m:
            return text.strip()
        if m[2]:
            table[m[1]] = m[2]
        return table.get(m[1], "?")

    function = callee = file = count = None
    line = 0
    for text in open(path, errors="replace"):
        if text[0] in "0123456789+-*":
            where, *cost = text.split()
            line = line if where == "*" else line + int(where) if where[0] in "+-" else int(where)
            cost = int(cost[0]) if cost else 0
            if count is None:
                own[function] += cost
                lines[(function, file, line)] += cost
            else:
                entry = calls.setdefault((function, callee), [0, 0])
                entry[0] += count
                entry[1] += cost
                count = None
        elif text.startswith("fn="):
            function = re.sub(noise, "", name(text[3:], names))
        elif text.startswith("cfn="):
            callee = re.sub(noise, "", name(text[4:], names))
        elif text.startswith("calls="):
            count = int(text[6:].split()[0])
        elif text[:3] in ("fl=", "fi=", "fe="):
            file = name(text[3:], files)
        elif text[:4] in ("cfi=", "cfl="):
            name(text[4:], files)
    return rust, own, calls, lines


def costs(path):
    """Instructions by owner. A helper's cost goes to its callers, in proportion to what their calls of it cost."""
    rust, own, calls, lines = read(path)
    callers = collections.defaultdict(list)
    for (a, b), (_, inclusive) in calls.items():
        if a != b:
            callers[b].append((a, inclusive))
    result, waiting = collections.Counter(), dict(own)
    for _ in range(400):
        passed = collections.Counter()
        for symbol, cost in waiting.items():
            total = sum(i for _, i in callers[symbol])
            if to := owner(symbol, rust):
                result[to] += cost
            elif not total:
                result[("startup, files, output",)] += cost
            else:
                for a, inclusive in callers[symbol]:
                    passed[a] += cost * inclusive / total
        waiting = passed
        if sum(waiting.values()) < 1e5:
            break
    result[("startup, files, output",)] += sum(waiting.values())
    if rust:  # Code that was inlined goes back to the function whose source it is.
        for (symbol, file, line), cost in lines.items():
            to = owner(symbol, rust)
            if file and "tsrs_checker" in file and to and to[0] == "checker" and (name := reference_name(function_at(file, line) or "")):
                result[to] -= cost
                result[("checker", name)] += cost
    return result


sources = {}


def function_at(file, line):
    if file not in sources:
        path = re.sub(r"^.*?/crates/", os.environ.get("TSRS", str(Path.home() / "ref/tsrs-src/tsrs")) + "/crates/", file)
        head = r"\s*(?:pub(?:\([^)]*\))? )?(?:const )?(?:unsafe )?(?:extern \"C\" )?fn (\w+)"
        text = open(path, errors="replace").readlines() if os.path.exists(path) else []
        sources[file] = [(i, m[1]) for i, row in enumerate(text, 1) if (m := re.match(head, row))]
    at = bisect.bisect_right(sources[file], (line, "~")) - 1
    return sources[file][at][1] if at >= 0 else None


def by_part(path):
    result = collections.Counter()
    for to, cost in costs(path).items():
        result[part_of(to[1]) if to[0] == "checker" else to[0]] += cost / 1e6
    return result


def parts(paths):
    tables = [by_part(p) for p in paths]
    a, b = tables[:2]
    plain = tables[2] if len(tables) > 2 else b
    print("| part | tsb | tsrs | gap | skipped | price | price ratio |\n|---|---:|---:|---:|---:|---:|---:|")
    rows = [(k, a[k], b[k], plain[k]) for k in sorted(set(a) | set(b), key=lambda k: b[k] - a[k])]
    for k, x, y, z in rows + [("total", *(sum(t.values()) for t in (a, b, plain)))]:
        print(f"| {k} | {x:.0f} | {y:.0f} | {x - y:.0f} | {z - y:.0f} | {x - z:.0f} | {x / max(z, 1):.2f} |")


def functions(paths, part):
    """The functions of one part, by the reference's names, with their share of the helpers they call."""
    tables = [{to[1]: cost / 1e6 for to, cost in costs(p).items() if to[0] == "checker" and part_of(to[1]) == part} for p in paths]
    ours, theirs = tables
    print("| function | tsb | tsrs | gap |\n|---|---:|---:|---:|")
    for k in sorted(set(ours) | set(theirs), key=lambda k: theirs.get(k, 0) - ours.get(k, 0)):
        if max(x := ours.get(k, 0), y := theirs.get(k, 0)) >= 1:
            print(f"| `{k}` | {x:.0f} | {y:.0f} | {x - y:.0f} |")


def called(path):
    """[(caller, callee, calls)] with the plain names of functions."""
    rust, _, calls, _ = read(path)

    def short(symbol):
        if not rust:
            return symbol.rsplit(".", 1)[-1] if symbol.startswith("ts.") else ""
        tail = without_generics(symbol).split("::")
        return "" if "tsrs_checker" not in symbol else tail[-1] if "closure" not in tail[-1] else f"a closure in {tail[-2]}"

    return [(short(a), short(b), n) for (a, b), (n, _) in calls.items()]


def compare_calls(paths, limit):
    ours, theirs = collections.Counter(), collections.Counter()
    for counts, path in ((ours, paths[0]), (theirs, paths[1])):
        for _, callee, n in called(path):
            counts[callee] += n
    names = [k for k in ours if k in REFERENCE and k not in GENERAL and ours[k] > 2000]
    print("| function | tsb | tsrs | part |\n|---|---:|---:|---|")
    for k in sorted(names, key=lambda k: theirs[k] - ours[k])[:limit]:
        print(f"| `{k}` | {ours[k]:,} | {theirs[k]:,} | {part_of(k)} |")


def compare_callers(paths, wanted):
    tables = [called(p) for p in paths]
    for name in wanted:
        ours, theirs = (collections.Counter() for _ in range(2))
        for counts, table in zip((ours, theirs), tables):
            for caller, callee, n in table:
                if callee == name:
                    counts[caller] += n
        print(f"{name}: tsb {sum(ours.values()):,}, tsrs {sum(theirs.values()):,}")
        for k in sorted(set(ours) | set(theirs), key=lambda k: -abs(ours[k] - theirs[k]))[:8]:
            print(f"{ours[k]:12,} {theirs[k]:12,}  {k}")


def main():
    command, *rest = sys.argv[1:] or [""]
    if command == "parts" and len(rest) in (2, 3):
        parts(rest)
    elif command == "functions" and len(rest) == 3:
        functions(rest[:2], rest[2])
    elif command == "calls" and len(rest) in (2, 3):
        compare_calls(rest[:2], int(rest[2]) if len(rest) > 2 else 60)
    elif command == "callers" and len(rest) > 2:
        compare_callers(rest[:2], rest[2:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
