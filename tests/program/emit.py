#!/usr/bin/env python3
"""Compiles small projects with tsb and tsc and compares everything: each written file, the output and the exit code.

usage: tests/program/emit.py [--tsb PATH] [--keep] [-v] [FILTER...]

Each project runs with each set of options in a directory of its own. tsc crashes on a few programs, so for those node runs what
tsb wrote, and the output must be the right one. FILTER picks runs whose name contains it."""
import argparse, concurrent.futures, difflib, os, re, shutil, stat, subprocess, tempfile
from pathlib import Path

ORACLE = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"

APP = {
    "src/index.ts": """import { add, type Pair } from "./lib/add";
import * as shapes from "./lib/shape";
import data from "./data.json";

/** Adds the sides. */
export const s: shapes.Shape = { kind: "sq", n: add(1, 2) };
enum Level { Low, High = 5 }
export class Box<T> {
    constructor(private value: T, readonly level: Level = Level.High) {}
    get(): T { return this.value; } // trailing
}
export function pair(p: Pair): string { return `${p[0]}-${p[1]}: ${data.x}`; }
console.log(new Box(s).get(), shapes.area(s), "ąę\U0001f600", pair([1, 2]));
""",
    "src/lib/add.ts": "export type Pair = [number, number];\nexport function add(a: number, b: number): number {\n    return a + b;\n}\n",
    "src/lib/shape.ts": 'import type { Pair } from "./add";\nexport interface Shape { kind: string; n: number }\n'
                        "export const area = (s: Shape): number => s.n * s.n;\nexport const origin: Pair = [0, 0]\n",
    "src/data.json": '{ "x": 1, "list": [1, 2] }\n',
}
SCRIPTS = {"src/a.ts": "var a: number = 1;\r\nnamespace N { export const b = a; }\r\n", "src/sub/b.ts": "/// <reference path=\"../a.ts\" />\nlet c = N.b + a\n"}
JAVASCRIPT = {"src/m.mts": "export const m = 1;\n", "src/c.cts": "export const c = 2;\n", "src/j.js": "// kept\nexport const j = 3;\n",
              "src/v.tsx": 'declare namespace JSX { interface IntrinsicElements { p: {} } interface Element {} }\ndeclare const React: any;\nexport const v = <p>{1}</p>;\n'}
BROKEN = {"src/index.ts": 'export const a: number = "x";\n', "src/ok.ts": "export const b = 1;\n"}
SYNTAX = {"src/index.ts": "export const a = ;\n", "src/ok.ts": "export const b = 1;\n"}
ODD = {"src/bom.ts": "\ufeffexport const a = 1", "src/empty.ts": "", "src/comment.ts": "// only a comment", "src/bang.ts": "#!/usr/bin/env node\nlet x = 1\n\n\n",
       "src/directive.ts": '"use strict";\n/* a */ export {} /* b */\n', "src/template.ts": "export const t = `a\n${1}\n`", "src/m p/ü.ts": "export const u = 1;\n"}
UNUSED = {
    "src/index.ts": 'import { Kind, make, unused } from "./kinds";\nimport { Only } from "./types";\nimport * as all from "./types";\n'
                    'import def, { type T } from "./def";\nimport "./effect";\nlet k: Kind = make();\nlet o: Only = { a: Flags.B };\n'
                    "declare const enum Flags { A, B = 4 }\nexport { Only, k, o };\nexport default def;\n",
    "src/kinds.ts": "export class Kind { a = 1 }\nexport function make(): Kind { return new Kind(); }\nexport const unused = 1;\n",
    "src/types.ts": "export interface Only { a: number }\n",
    "src/def.ts": "const enum E { A = 1, B = A << 2 }\nexport type T = E;\nexport default E.B;\n",
    "src/effect.ts": "globalThis.x = 1;\ndeclare global { var x: number }\n",
}
PROJECT = {**APP, "tsconfig.json": """{
    // a comment
    "compilerOptions": { "outDir": "dist", "rootDir": "src", "sourceMap": true, "module": "MODULE", "moduleResolution": "bundler",
        "esModuleInterop": true, "resolveJsonModule": true, "types": [], "strict": true },
    "include": ["src"]
}
"""}
BASE = ["--outDir", "out", "--rootDir", "src", "--types", ""]
COMMONJS = ["--module", "commonjs", "--esModuleInterop", "--resolveJsonModule"]
ESNEXT = ["--module", "esnext", "--moduleResolution", "bundler", "--resolveJsonModule"]

RUNS = {
    "app commonjs": (APP, [*BASE, *COMMONJS]),
    "app commonjs maps": (APP, [*BASE, *COMMONJS, "--sourceMap", "--listEmittedFiles"]),
    "app esnext": (APP, [*BASE, *ESNEXT]),
    "app esnext maps": (APP, [*BASE, *ESNEXT, "--sourceMap", "--listEmittedFiles", "--listFiles"]),
    "app es2015 maps": (APP, [*BASE, *COMMONJS, "--target", "es2015", "--sourceMap"]),
    "app inline maps": (APP, [*BASE, *ESNEXT, "--inlineSourceMap", "--inlineSources"]),
    "app map sources": (APP, [*BASE, *ESNEXT, "--sourceMap", "--inlineSources"]),
    "app source root": (APP, [*BASE, *COMMONJS, "--sourceMap", "--sourceRoot", "https://example.com/src"]),
    "app map root relative": (APP, [*BASE, *COMMONJS, "--sourceMap", "--mapRoot", "../maps"]),
    "app map root absolute": (APP, [*BASE, *COMMONJS, "--sourceMap", "--mapRoot", "/maps/"]),
    "app map root url": (APP, [*BASE, *COMMONJS, "--sourceMap", "--mapRoot", "https://example.com/m p"]),
    "app both roots": (APP, [*BASE, *COMMONJS, "--sourceMap", "--mapRoot", "maps", "--sourceRoot", "/s/"]),
    "app bom crlf": (APP, [*BASE, *COMMONJS, "--emitBOM", "--newLine", "crlf", "--sourceMap"]),
    "app no comments": (APP, [*BASE, *ESNEXT, "--removeComments", "--sourceMap"]),
    "app in place": (APP, ["--types", "", *COMMONJS, "--listEmittedFiles"]),
    "app no root": (APP, ["--types", "", "--outDir", "out", *ESNEXT, "--listEmittedFiles", "--sourceMap"]),
    "app no emit": (APP, [*BASE, *COMMONJS, "--noEmit", "--listEmittedFiles"]),
    "app list only": (APP, [*BASE, *COMMONJS, "--listFilesOnly", "--listEmittedFiles"]),
    "app verbatim": (APP, [*BASE, *ESNEXT, "--verbatimModuleSyntax", "--listEmittedFiles"]),
    "app isolated": (APP, [*BASE, *COMMONJS, "--isolatedModules", "--sourceMap"]),
    "odd sources": (ODD, [*BASE, *COMMONJS, "--sourceMap", "--listEmittedFiles"]),
    "odd sources bom": (ODD, [*BASE, *ESNEXT, "--emitBOM"]),
    "unused imports commonjs": (UNUSED, [*BASE, *COMMONJS, "--sourceMap"]),
    "unused imports esnext": (UNUSED, [*BASE, *ESNEXT]),
    "project commonjs": ({**PROJECT, "tsconfig.json": PROJECT["tsconfig.json"].replace("MODULE", "commonjs")}, ["-p", ".", "--listEmittedFiles"]),
    "project esnext": ({**PROJECT, "tsconfig.json": PROJECT["tsconfig.json"].replace("MODULE", "esnext")}, []),
    "scripts": (SCRIPTS, [*BASE, "--sourceMap", "--listEmittedFiles"]),
    "scripts lf": (SCRIPTS, [*BASE, "--newLine", "lf"]),
    "extensions": (JAVASCRIPT, [*BASE, "--allowJs", "--module", "nodenext", "--jsx", "react", "--listEmittedFiles", "--sourceMap"]),
    "extensions preserve": (JAVASCRIPT, [*BASE, "--allowJs", "--module", "nodenext", "--jsx", "preserve", "--listEmittedFiles"]),
    "extensions no js": (JAVASCRIPT, [*BASE, "--allowJs", "--noEmitForJsFiles", "--module", "nodenext", "--jsx", "react-jsx", "--listEmittedFiles"]),
    "blocked": (JAVASCRIPT, ["--types", "", "--allowJs", "--module", "nodenext", "--jsx", "react", "--listEmittedFiles"]),
    "blocked twice": ({"src/a.ts": "export {}\n", "src/a.tsx": "export {}\n"}, [*BASE, "--jsx", "react", "--listEmittedFiles"]),
    "type error": (BROKEN, [*BASE, *COMMONJS, "--listEmittedFiles"]),
    "type error pretty": (BROKEN, [*BASE, *COMMONJS, "--pretty"]),
    "type error stops": (BROKEN, [*BASE, *COMMONJS, "--noEmitOnError", "--listEmittedFiles"]),
    "type error no emit": (BROKEN, [*BASE, *COMMONJS, "--noEmit"]),
    "syntax error": (SYNTAX, [*BASE, *COMMONJS, "--listEmittedFiles"]),
    "syntax error stops": (SYNTAX, [*BASE, *COMMONJS, "--noEmitOnError", "--listEmittedFiles"]),
    "option error": (BROKEN, [*BASE, *COMMONJS, "--sourceRoot", "x", "--listEmittedFiles"]),
    "no error stops": (APP, [*BASE, *COMMONJS, "--noEmitOnError", "--listEmittedFiles"]),
    "directory in the way": ({**SCRIPTS, "out/a.js/x": ""}, [*BASE, "--listEmittedFiles"]),
    "read only": ({**SCRIPTS, "out/sub/b.js": "old"}, [*BASE, "--listEmittedFiles", "--sourceMap"]),
}

# Files, options, and what the program prints.
TSC_CRASHES = {
    "crash static accessor": ({"src/index.ts": "function dec(value: unknown, context: ClassDecoratorContext) {}\n"
                               "@dec class P { static accessor x = 4; static accessor y = this.x + 1; static #z = 1; static z() { return P.#z; } }\n"
                               "P.x += 2;\nconsole.log(P.x, P.y, P.z());\n"},
                              [*BASE, "--target", "esnext", "--useDefineForClassFields", "false"], b"6 5 1\n"),
    "crash static block": ({"src/index.ts": "class C { static x: number; static { this.x = 1; } static y = this.x + 1; }\nconsole.log(C.y);\n"},
                           [*BASE, "--target", "es2022", "--strict", "false"], b"2\n"),
    "crash yield in a method name": ({"src/index.ts": "interface T { [k: string]: () => Generator<number> }\n"
                                      "function* g(): Generator<number, T, string> { let x: T = { *[yield 0]() { yield 1; } }; return x; }\n"
                                      "const i = g();\ni.next();\nconsole.log(Object.keys(i.next(\"m\").value));\n"},
                                     [*BASE, "--target", "es2015", "--strict", "false"], b"[ 'm' ]\n"),
}


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def compile_with(compiler, name, files, options):
    # Both compilers work at the same path, since source maps and messages can have it.
    root = WORK / re.sub(r"\W+", "-", name)
    shutil.rmtree(root, ignore_errors=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(text.encode())
    if name == "read only":
        (root / "out/sub/b.js").chmod(stat.S_IRUSR)
    sources = [p for p in files if p.startswith("src/") and not p.endswith(".json")]
    command = options if "tsconfig.json" in files else ["--ignoreConfig", *options, *sources]
    ran = subprocess.run([compiler, *command], cwd=root, capture_output=True, timeout=120)
    # tsc has its lib files on disk, and tsb in its executable.
    ran.stdout = ran.stdout.replace(str(ORACLE.parent).encode() + b"/lib.", b"bundled:///libs/lib.")
    return snapshot(root), ran


def compare(name):
    files, options = RUNS[name]
    want_files, want = compile_with(ORACLE, name, files, options)
    got_files, got = compile_with(ARGS.tsb, name, files, options)
    problems = []
    if b"todo.blood" in got.stderr or b"trap" in got.stderr:
        problems.append("stopped: " + got.stderr.decode(errors="replace").strip().split("\n")[0])
    if want.returncode != got.returncode:
        problems.append(f"exit {got.returncode}, not {want.returncode}")
    pairs = [("output", want.stdout, got.stdout)]
    pairs += [(path, want_files.get(path), got_files.get(path)) for path in sorted(want_files | got_files)]
    for path, a, b in pairs:
        if a == b:
            continue
        if a is None or b is None:
            problems.append(f"{path}: {'not expected' if a is None else 'missing'}")
            continue
        lines = [x.decode(errors="replace").splitlines(keepends=True) for x in (a, b)]
        diff = list(difflib.unified_diff(*lines, "tsc", "tsb", n=1))
        problems.append(f"{path}: differs" + ("\n" + "".join("      " + repr(x)[1:-1] + "\n" for x in diff[2:14]) if ARGS.verbose else ""))
    return name, problems, len(want_files) - len(files)


def run_in_node(name):
    files, options, want = TSC_CRASHES[name]
    written, got = compile_with(ARGS.tsb, name, files, options)
    if got.returncode != 0 or "out/index.js" not in written:
        return name, [f"exit {got.returncode}: " + (got.stdout + got.stderr).decode(errors="replace").strip().split("\n")[0]], 0
    ran = subprocess.run(["node", "--input-type=module", "-"], input=written["out/index.js"], capture_output=True, timeout=60)
    return name, [] if ran.stdout == want else [f"node printed {ran.stdout + ran.stderr}, not {want}"], 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tsb", default="/tmp/tsb-dev")
    parser.add_argument("--keep", action="store_true", help="keep what tsb wrote")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("filters", nargs="*")
    ARGS = parser.parse_args()
    WORK = Path(tempfile.mkdtemp(prefix="tsb-emit-"))
    names = [n for n in [*RUNS, *TSC_CRASHES] if not ARGS.filters or any(f in n for f in ARGS.filters)]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda n: run_in_node(n) if n in TSC_CRASHES else compare(n), names))
    for name, problems, _ in results:
        if problems:
            print(f"{name}\n    " + "\n    ".join(problems))
    print(f"{sum(not p for _, p, _ in results)} of {len(results)} right; tsc wrote {sum(n for _, _, n in results)} files")
    if ARGS.keep:
        print(WORK)
    else:
        shutil.rmtree(WORK, ignore_errors=True)
