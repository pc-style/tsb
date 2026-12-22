#!/usr/bin/env python3
"""Compares the diagnostic writer with the reference compiler on small projects.

usage: python3 tests/diag/oracle.py RENDER [-k TEXT] [-v]
RENDER is the program built from tests/diag. Each case below is a set of files, a command line, and the diagnostics
tsc finds in them written out by hand. tsc runs with --pretty and without, and both outputs must match byte for byte. The
JSON output has no counterpart, so it's checked against the plain one: the same places, codes and messages.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ap = argparse.ArgumentParser()
ap.add_argument("render")
ap.add_argument("-k", default="")
ap.add_argument("-v", action="store_true")
opts = ap.parse_args()
TSC = os.path.expanduser("~/ref/tsc/node_modules/.bin/tsc")


def at(file, needle, nth=0, to=None):
    """A range found by its text; `to` ends it after a later piece of text, an empty
    needle is the end of the file and None its start."""
    return {"file": file, "needle": needle, "nth": nth, "to": to}


def d(where, code, *args, chain=(), related=()):
    return {"where": where, "code": code, "args": list(args), "chain": list(chain), "related": list(related)}


def c(code, *args, chain=()):
    return d(None, code, *args, chain=chain)


BAD_STRING = "const {0}: string = 1;\n"
BODY = "    a;\n"
ASSIGN = lambda file, name, to="string", nth=0, frm="number": d(at(file, name, nth), 2322, frm, to)

GLOBALS = ["Array", "Boolean", "CallableFunction", "Function", "IArguments", "NewableFunction", "Number", "Object", "RegExp", "String"]

CASES = {
    "one error": ({"a.ts": "const x: string = 1;\n"}, ["a.ts"], [ASSIGN("a.ts", "x")]),
    "two errors in one file": (
        {"a.ts": "const x: string = 1;\n\nlet y: string = 2;"},
        ["a.ts"],
        [ASSIGN("a.ts", "x"), ASSIGN("a.ts", "y")],
    ),
    "tabs, wide characters and pairs": (
        {"a.ts": "{\t\tconst s = '日本 \U0001f600 é'; const w: number = '\U0001f600'; w\t;\t  　\n}\n/* \U0001f600 */ missing\U0001d4d0;\n"},
        ["a.ts"],
        [ASSIGN("a.ts", "w", "number", frm="string"), d(at("a.ts", "missing\U0001d4d0"), 2304, "missing\U0001d4d0")],
    ),
    "carriage returns, a separator and a byte order mark": (
        {"a.ts": "﻿const x: string = 1;\r\nconst y: string = 2;\rconst z: string = 3;\u2028const w: string = 4;\u2029"},
        ["a.ts"],
        [ASSIGN("a.ts", "x"), ASSIGN("a.ts", "y"), ASSIGN("a.ts", "z"), ASSIGN("a.ts", "w")],
    ),
    **{
        f"a call over {n + 2} lines": (
            {"a.ts": "\n" * before + "declare const f: { a: number };\n(f\n" + "  /* x */ \n" * n + ")();\n"},
            ["a.ts"],
            [d(at("a.ts", "(f", 0, ")"), 2349, chain=[c(2757, "{ a: number; }")])],
        )
        for n, before in [(0, 0), (1, 0), (2, 6), (3, 5), (4, 94), (9, 994)]
    },
    "the end of the file": ({"a.ts": "function f() {\n  f();\n"}, ["a.ts"],
        [d(at("a.ts", ""), 1005, "}", related=[d(at("a.ts", "{"), 1007, "{", "}")])]),
    "the end of a file without a line break": ({"a.ts": "f(1, 2"}, ["a.ts"], [d(at("a.ts", ""), 1005, ")")]),
    "a nested chain": (
        {"a.ts": "declare let a: { p: { q: { r: string } } };\ndeclare let b: { p: { q: { r: number } } };\na = b;\n"},
        ["a.ts"],
        [d(at("a.ts", "a", 3), 2322, "{ p: { q: { r: number; }; }; }", "{ p: { q: { r: string; }; }; }",
            chain=[c(2200, "p.q.r", chain=[c(2322, "number", "string")])])],
    ),
    "related information in another file": (
        {"lib/point.ts": "export interface Point {\n\tx: number;\n\ty: number;\n}\n",
         "a.ts": "import { Point } from './lib/point';\nexport const p: Point = { x: 1 };\n"},
        ["a.ts"],
        [d(at("a.ts", "p", 3), 2741, "y", "{ x: number; }", "Point", related=[d(at("lib/point.ts", "y"), 2728, "y")])],
    ),
    "duplicates point at each other": (
        {"a.ts": "let one = 1;\n", "b.ts": "\n\nlet one = 2;\n"},
        ["a.ts", "b.ts"],
        [d(at("a.ts", "one"), 2451, "one", related=[d(at("b.ts", "one"), 6203, "one")]),
         d(at("b.ts", "one"), 2451, "one", related=[d(at("a.ts", "one"), 6203, "one")])],
    ),
    "a table of files": (
        {"a.ts": "\n\n" + "".join(BAD_STRING.format(f"a{i:02}") for i in range(12)), "sub/b.ts": BAD_STRING.format("b"), "sub/C.ts": BAD_STRING.format("C")},
        ["a.ts", "sub/b.ts", "sub/C.ts"],
        [ASSIGN("a.ts", f"a{i:02}") for i in range(12)] + [ASSIGN("sub/b.ts", "b"), ASSIGN("sub/C.ts", "C")],
    ),
    "no file": ({"a.ts": "\n"}, ["a.ts", "--noLib", "--lib", "es5", "--types", ""],
        [d(None, 5053, "lib", "noLib")] + [d("nowhere", 2318, n) for n in GLOBALS]),
    "one error without a file": ({"a.ts": "\n"}, ["missing.ts"],
        [d(None, 6053, "missing.ts", chain=[c(1430, chain=[c(1427)])])]),
    "an error without a file among others": (
        {"tsconfig.json": '{ "compilerOptions": { "strct": true }, "include": ["none"] }'}, [],
        [d(None, 18003, "ROOT/tsconfig.json", '["none"]', "[]"), d(at("tsconfig.json", '"strct"'), 5025, "strct", "strict")],
    ),
    "a config file outside the current directory": (
        {"proj/tsconfig.json": '{\n  "compilerOptions": { "strct": true, "types": [] },\n  "files": ["src/a.ts"]\n}\n',
         "proj/src/a.ts": BAD_STRING.format("x"), "elsewhere/deep/x.txt": ""},
        ["-p", "../../proj"],
        [d(at("proj/tsconfig.json", '"strct"'), 5025, "strct", "strict"), ASSIGN("proj/src/a.ts", "x")],
        "elsewhere/deep",
    ),
    "a binary file": ({"a.ts": "let x;\n\ufffd"}, ["a.ts"], [d(at("a.ts", None), 1490), d(at("a.ts", "\ufffd"), 1128)]),
}


# ROOT in an argument stands for the project's directory.
def offsets(files, where):
    if where is None or where == "nowhere":
        return {"file": -1 if where is None else -2, "pos": 0, "end": 0}
    text = files[where["file"]].lstrip("﻿")
    if where["needle"] is None:
        i = j = 0
    elif where["needle"] == "":
        i = j = len(text)
    else:
        i = -1
        for _ in range(where["nth"] + 1):
            i = text.index(where["needle"], i + 1)
        j = text.index(where["to"], i) + len(where["to"]) if where["to"] else i + len(where["needle"])
    return {"file": list(files).index(where["file"]), "pos": len(text[:i].encode()), "end": len(text[:j].encode())}


def described(files, x, root):
    return {**offsets(files, x["where"]), "code": x["code"], "category": "error" if x["where"] else "", "args": [a.replace("ROOT", root) for a in x["args"]],
        "chain": [described(files, y, root) for y in x["chain"]], "related": [described(files, y, root) for y in x["related"]]}


def as_plain(report):
    """The plain output that a JSON report describes."""
    def flat(m, level):
        return "".join("\n" + "  " * level + x["message"] + flat(x, level + 1) for x in m["chain"])

    out = ""
    for x in report["diagnostics"]:
        if x["file"] is not None:
            assert (x["end"]["line"], x["end"]["column"]) >= (x["start"]["line"], x["start"]["column"])
            out += f"{x['file']}({x['start']['line']},{x['start']['column']}): "
        out += f"{x['category']} TS{x['code']}: {x['message']}{flat(x, 1)}\n"
    assert report["errorCount"] == len(report["diagnostics"])
    return out


failed = ran = 0
for name, case in CASES.items():
    if opts.k not in name:
        continue
    files, args, diagnostics, cwd = (*case, "")[:4]
    root = os.path.realpath(tempfile.mkdtemp(prefix="tsb-diag-"))
    for path, text in files.items():
        os.makedirs(os.path.dirname(f"{root}/{path}"), exist_ok=True)
        with open(f"{root}/{path}", "w", encoding="utf-8", newline="") as f:
            f.write(text)
    for mode in ["plain", "pretty", "json"]:
        want = subprocess.run([TSC, *args, "--noEmit", "--pretty", str(mode == "pretty").lower()],
            cwd=f"{root}/{cwd}", capture_output=True).stdout
        with open(f"{root}/case.jsonl", "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "cwd": f"{root}/{cwd}".rstrip("/"), "inputs": 0,
                "files": [{"name": f"{root}/{p}", "text": t.lstrip("﻿")} for p, t in files.items()],
                "diagnostics": [described(files, x, root) for x in diagnostics]}, f)
        subprocess.run([opts.render, f"{root}/case.jsonl", f"{root}/out.bin"], check=True)
        got = open(f"{root}/out.bin", "rb").read().split(b"\n", 1)[1]
        if mode == "json":
            got = as_plain(json.loads(got)).encode()
        ran += 1
        if got != want:
            failed += 1
            print(f"--- {name} ({mode}): tsc\n{want.decode(errors='replace')}\n--- {name} ({mode}): tsb\n{got.decode(errors='replace')}")
            if opts.v:
                print(repr(want), repr(got), sep="\n")
    shutil.rmtree(root)
print(f"{ran - failed} of {ran} outputs equal")
sys.exit(1 if failed else 0)
