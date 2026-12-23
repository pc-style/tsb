#!/usr/bin/env python3
"""Shows what the memory of a check holds when malloc's blocks take the most.

  blocks.py BINARY PROJECT [single|parallel] [N]     PROJECT is one of benchmarks/corpora.json, e.g. zod

Prints resident MB by kind of table, then the N functions that hold the most (30). Build tsb with `--release --symbols`: a large block
counts for the function that asked for it. When a function that grows a table is inlined, its caller counts, so GROUPS lists those too.
Blocks below 64 KiB have no stack here. Two runs differ by up to 10%, and with several checkers by which of them grew a table last.
"""
import bisect, collections, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmarks"))
import corpora

GROUPS = [
    ("PagedMap, DenseMap, PagedBytes", r"^(PagedMap|DenseMap|PagedBytes)\.add"),
    ("HandleMap, and what finds the rows of link tables", r"^(HandleIndex|HandleMap)\."),
    ("ListPool and KeyTable", r"^ListPool|^KeyTable|^free_slots"),
    ("U64Map", r"^std\.reindex|^U64Map|^Checker\.(remember_|recursive_type_related_to|reset_maybe_stack|get_plain_union|types_definitely_unrelated"
               r"|get_object_type_instantiation|get_signature_instantiation|get_conditional_type_with_arguments|instantiate_type_alias)"),
    ("rows of link tables", r"^(Dense|Paged)?Links\.add|^Checker\.(links_extra_mut|instantiate_symbol$)"),
    ("lazy members", r"^Checker\.(add_lazy|make_lazy)"),
    ("symbols and their tables", r"^Ast\.|^index_table"),
    ("types, signatures, mappers, inferences", r"^Checker\.(new_|add_structured|clone_|\w+_extra_mut|create_type_reference_ex|combine_type_mappers"
                                               r"|resolve_object_type_members|get_union_type_from_sorted_list|instantiate_signature_ex)"),
]


def main():
    binary, project = os.path.realpath(sys.argv[1]), sys.argv[2]
    mode = sys.argv[3] if len(sys.argv) > 3 else "parallel"
    top = int(sys.argv[4]) if len(sys.argv) > 4 else 30
    with tempfile.TemporaryDirectory() as folder:
        library, output = f"{folder}/blocks.so", f"{folder}/blocks.txt"
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", library, HERE / "blocks.c", "-ldl", "-lpthread"], check=True)
        flags = ["--noEmit", "--incremental", "false", "--composite", "false", "--pretty", "false", *corpora.MODES[mode]]
        # Exit codes 1 and 2 only say that the project has errors.
        done = subprocess.run([binary, "-p", str(corpora.project_config(project)), *flags], cwd=corpora.CORPORA,
                              env={**os.environ, "LD_PRELOAD": library, "BLOCKS_OUT": output}, stdout=subprocess.DEVNULL)
        if done.returncode not in (0, 1, 2): sys.exit(f"{binary} ended with {done.returncode}")
        report = Path(output).read_text().split("\n")

    symbols = []
    for line in subprocess.run(["nm", "-n", "--defined-only", binary], capture_output=True, text=True, check=True).stdout.split("\n"):
        w = line.split(None, 2)
        if len(w) == 3 and w[1] in "tTwW": symbols.append((int(w[0], 16), w[2]))
    starts = [a for a, _ in symbols]
    if not symbols: sys.exit(f"{binary} has no symbols; build it with --symbols")

    def name(address):
        """The function without what Blood adds to it, or None for the runtime and for libraries."""
        # A return address can be the first byte after the function.
        i = bisect.bisect_right(starts, address - 1) - 1
        if i < 0 or address > starts[-1] + 65536: return None
        n = re.sub(r"\$[0-9a-f]{32}$", "", symbols[i][1]).replace("blood$tsb_ts.", "").replace("blood$", "")
        return None if re.match(r"std\.rt\.|qfnthunk|_", n) else re.sub(r"_[0-9a-f]{30,}$", "", n)

    groups, functions = collections.Counter(), collections.Counter()
    resident = small = binaries = large = 0
    for line in report:
        w = line.split()
        if not w: continue
        if w[0] == "resident": resident = int(w[1])
        elif w[0] == "small": small = int(w[1])
        elif w[0] == "map" and w[1].startswith("/"): binaries += int(w[-1])
        elif w[0] == "block":
            stack = [n for n in (name(int(a, 16)) for a in w[3:]) if n]
            bytes_ = int(w[2])
            large += bytes_
            own = [n for n in stack if not n.startswith("std.")] or ["the runtime"]
            if not any(n.startswith("Checker.") for n in stack): group = "loading, and other threads"
            else: group = next((g for n in stack[:4] for g, p in GROUPS if re.search(p, n)), "other tables of the checkers")
            groups[group] += bytes_
            functions[f"{own[0]}  <  {own[1] if len(own) > 1 else ''}"] += bytes_
    groups["blocks below 64 KiB"] = small
    groups["the binary and libraries"] = binaries
    groups["holes in malloc's arenas, stacks"] = resident - large - small - binaries
    print(f"{project}, {mode}: {resident / 1e6:.0f} MB")
    for g, b in groups.most_common(): print(f"{b / 1e6:7.1f}  {g}")
    print()
    for f, b in functions.most_common(top): print(f"{b / 1e6:7.1f}  {f}")


main()
