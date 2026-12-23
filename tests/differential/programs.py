"""Compares tsb with tsc 7.1.2 on small programs that once made them differ.

  python3 -I tests/differential/programs.py [NAME ...] [--checkers 4]

programs.txt has the programs. `=== name options` starts one, and `--- file` starts a file of it. Below are the ones that are
too deep or too odd for a text file. Both compilers run in the same directory. Their output, exit codes and written files must be equal.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from packages import TSC, threads  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TSB = Path(os.environ.get("TSB", ROOT / "build/tsb"))
WORK = Path("/tmp/tsb-programs")
LIBS = re.compile(r"(?:bundled:///libs|[./\w]*/node_modules/@typescript/typescript-linux-x64/lib)/(?=lib\.)")


def deep(n):
    """Source nested `n` levels in every way that recursion can go. One file per way, so that worker threads get some."""
    return {
        "paren.ts": "export let x: string = " + "(" * n + "1" + ")" * n,
        "block.ts": "{" * n + "let q: 1 = 2;" + "}" * n + "export {};",
        "type.ts": "type X = " + "(" * n + "1" + ")" * n + "; export let q: X = 2;",
        "plus.ts": "export let x: string = " + "+".join(["1"] * n),
        "call.ts": "declare let f: any; export let x: 1 = f" + "()" * n + "; let z: 1 = 2;",
        "else.ts": "declare let a: any; if (a) ; " + "else if (a) ;" * n + "let q: 1 = 2; export {}",
        "keyof.ts": "type K = " + "keyof " * n + "1; export let q: K = 1;",
        "not.ts": "export let x: 1 = " + "!" * n + "1",
        "new.ts": "declare let A: any; export let x: 1 = " + "new " * n + "A; let q: 1 = 2;",
        "labels.ts": "".join(f"l{i}:" for i in range(n)) + ";export let q: 1 = 2;",
        "pattern.ts": "export let " + "[" * (n // 4) + "b" + "]" * (n // 4) + " = null as any; let q: 1 = 2;",
        "jsx.tsx": "export let x = " + "<a>" * (n // 4) + "</a>" * (n // 4) + "; let q: 1 = 2;",
    }


def programs():
    for part in re.split(r"^=== ", (Path(__file__).parent / "programs.txt").read_text(), flags=re.M)[1:]:
        head, body = part.split("\n", 1)
        name, *options = head.split()
        pieces = re.split(r"^--- (.*)\n", body, flags=re.M)
        yield name, dict(zip(pieces[1::2], pieces[2::2])), options
    nested = deep(20_000)
    yield "deep", nested, ["--noEmit", "--jsx", "preserve", *nested]
    # The spreads and the exports are flat in the source and deep in what is printed.
    emitted = {
        "call.ts": "declare var a: any; export const x = a" + ".b(1)" * 10_000 + ";",
        "spread.ts": "declare var a: any; export const x = { " + "...a, b: 1, " * 5_000 + "};",
        "namespace.ts": "export namespace N { export const " + ", ".join(f"a{i} = {i}" for i in range(20_000)) + "; }",
    }
    yield "deep_emit", emitted, ["--target", "es2015", "--module", "commonjs", "--sourceMap", "--outDir", "out", *emitted]
    yield "deep_config", {"tsconfig.json": '{"compilerOptions":' + '{"a":' * 20_000 + "1" + "}" * 20_001, "a.ts": ""}, ["--noEmit"]
    yield "out_dir_is_a_file", {"a.ts": "let x = 1;", "out": ""}, ["--outDir", "out/b/c", "a.ts"]


def run(compiler, folder, options):
    before = {p for p in folder.rglob("*")}
    done = subprocess.run([compiler, "--pretty", "false", *options], cwd=folder, capture_output=True, timeout=300)
    written = sorted((p for p in folder.rglob("*") if p not in before), reverse=True)
    files = {str(p.relative_to(folder)): p.read_bytes() for p in written if p.is_file()}
    for p in written:
        p.unlink() if p.is_file() else p.rmdir()
    said = LIBS.sub("", done.stdout.decode(errors="replace"))
    return [f"exit {done.returncode}", *said.splitlines(), *(f"{n}: {line!r}" for n in sorted(files) for line in files[n].split(b"\n"))]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="NAME")
    parser.add_argument("--checkers", type=int, help="default: what the compilers choose, 4")
    arguments = parser.parse_args()
    failed = 0
    for name, files, options in programs():
        if arguments.names and name not in arguments.names:
            continue
        folder = WORK / name
        shutil.rmtree(folder, ignore_errors=True)
        for path, text in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text)
        expected, actual = (run(compiler, folder, [*threads(arguments.checkers), *options]) for compiler in (TSC, TSB))
        if expected == actual:
            print(f"ok    {name}")
            continue
        failed += 1
        at = next(i for i, (a, b) in enumerate(zip(expected + [""], actual + [""])) if a != b)
        print(f"WRONG {name}, in {folder}\n  - {(expected + [''])[at][:300]}\n  + {(actual + [''])[at][:300]}")
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
