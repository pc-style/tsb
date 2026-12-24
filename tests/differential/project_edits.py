"""Compares tsb with tsc 7.1.2 when a source file of a real project is edited between two builds with --incremental.

  python3 -I tests/differential/project_edits.py [PROJECT ...] [--count 100] [--seed 1] [--emit] [--jobs 6] [--only N] [--tsb PATH]

The projects are those of benchmarks/corpora.py that have no errors. Each edit starts from the same first build and changes one random
file: tokens anywhere, or a new statement that names other modules, globals or what the file has. Output, exit code, written files and
.tsbuildinfo must be equal. The answers to an edit that differs stay in --out. Every job works in a tree of hard links in ~/ref/.edits.

After an edit that leaves a file's declarations as they were, tsb only skims the declaration files that the file can't reach, when they
have 1 MB together, which is so in trpc and query-core. To test that on all projects, set LEFT_OUT_AT_LEAST in
src/incremental/unchanged.blood to 0 for a build.
"""

import argparse
import collections
import concurrent.futures
import os
import random
import re
import resource
import shutil
import subprocess
import sys
import threading
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "benchmarks")]
import corpora  # noqa: E402
from edits import plain  # noqa: E402
from mutate import mutate  # noqa: E402

PROJECTS = ["query-core", "trpc", "react-query", "hono", "zod", "typescript-5.9", "effect"]
EMIT = ["--noEmit", "false", "--emitDeclarationOnly", "false", "--sourceMap", "true", "--declaration", "true", "--declarationMap", "true",
        "--rewriteRelativeImportExtensions", "true", "--outDir", "zzout/js"]
FLAGS = ["--composite", "false", "--pretty", "false", "--incremental", "true", "--tsBuildInfoFile", "zzout/project.tsbuildinfo"]
EXPORT = re.compile(r"^\s*export\s+(?:declare\s+)?(?:abstract\s+)?(?:interface|type|class|const|function|enum)\s+([A-Za-z_$][\w$]*)", re.M)
GLOBAL = re.compile(r"^\s*(?:declare\s+)?(?:interface|type|class|var|const|function|namespace)\s+([A-Za-z_$][\w$]*)", re.M)
BODY = re.compile(r"(\)|=>|\belse|\btry)\s*(:[^{}=]*)?\{\s*$")
NOT_BODY = re.compile(r"^\s*(interface|type|class|namespace|declare)\b")


class Project:
    """A project before any edit, with the first build of each compiler."""

    def __init__(self, name, options):
        self.name, self.emit, self.compilers = name, options.emit, {"tsc": corpora.TSC, "tsb": options.tsb.resolve()}
        self.home = Path.home() / "ref/.edits" / f"{name}-{options.seed}{'-emit' if options.emit else ''}"
        shutil.rmtree(self.home, ignore_errors=True)
        self.source, self.config = corpora.PROJECTS[name]["source"], str(corpora.project_config(name))
        self.flags = [*(EMIT + corpora.PROJECTS[name].get("build", []) if options.emit else ["--noEmit"]), *FLAGS]
        self.trees, self.lock, self.local = 0, threading.Lock(), threading.local()
        tree = self.tree()
        listed = subprocess.run([corpora.TSC, "-p", self.config, "--listFilesOnly"], cwd=tree, capture_output=True, text=True, check=True)
        files = [os.path.relpath(f, tree) for f in listed.stdout.split("\n") if f.startswith(str(tree))]
        self.sources = [f for f in files if "/node_modules/" not in f and re.search(r"(?<!\.d)\.tsx?$", f)]
        self.exports, self.globals = [], ["Buffer", "NodeJS.Timeout", "process", "React.FC", "JSX.Element", "describe", "Blob", "globalThis"]
        for f in files:
            text = (tree / f).read_text(errors="replace")
            if found := EXPORT.findall(text):
                self.exports.append((f, found))
            if "/@types/" in f or not re.search(r"^(import|export)\b", text, re.M):
                self.globals += GLOBAL.findall(text)[:200]
        first = {side: self.build(side, tree, None, []) for side in self.compilers}
        if first["tsc"] != first["tsb"] or not first["tsc"]["output"].endswith("exit 0\n"):
            sys.exit(f"{name}: the first builds differ or have errors:\n{first['tsc']['output'][:500]}\n{first['tsb']['output'][:500]}")

    def tree(self):
        """The folder of this thread."""
        if not hasattr(self.local, "tree"):
            with self.lock:
                self.trees += 1
                self.local.tree = self.home / f"tree{self.trees}"
            self.local.tree.mkdir(parents=True)
            subprocess.run(["cp", "-al", corpora.CORPORA / self.source, self.local.tree / self.source], check=True)
        return self.local.tree

    def build(self, side, tree, start, more):
        """What a compiler says and writes, going on from the outputs in `start`. Without one it's the first build, which is kept."""
        out = tree / "zzout"
        shutil.rmtree(out, ignore_errors=True)
        if start:
            subprocess.run(["cp", "-a", start, out], check=True)
        done = subprocess.run([self.compilers[side], "-p", self.config, *self.flags, *more], cwd=tree, capture_output=True, timeout=600)
        text = plain(done.stdout.decode(errors="replace"))
        if done.returncode not in (0, 1, 2):
            text += done.stderr.decode(errors="replace")[:2000]
        files = {str(p.relative_to(out)): plain(p.read_text(errors="replace")) for p in sorted(out.rglob("*")) if p.is_file()}
        if not start:
            out.rename(self.home / side)
        return {"output": f"{text}exit {done.returncode}\n", **files}


def name_module(project, rng, here):
    """A way to name a file of the program from the file `here`, right or not, and something that it exports."""
    file, names = rng.choice(project.exports)
    if "/node_modules/" in file and rng.random() < 0.6:
        inside = file.rsplit("/node_modules/", 1)[1]
        package = "/".join(inside.split("/")[:2 if inside.startswith("@") else 1]).removeprefix("@types/")
        return package if rng.random() < 0.6 else re.sub(r"(\.d)?\.[cm]?tsx?$", "", inside), rng.choice(names)
    way = os.path.relpath(file, os.path.dirname(here))
    way = re.sub(r"(\.d)?\.([cm]?)tsx?$", rng.choice([r".\2js", ""]), way if way.startswith(".") else "./" + way)
    return way, rng.choice(names)


def edit(project, rng, here, text):
    """What was done, and the new text."""
    lines = text.split("\n")
    bodies = [i for i, line in enumerate(lines) if BODY.search(line) and not NOT_BODY.search(line)]
    names = sorted(set(re.findall(r"[A-Za-z_$][\w$]{2,}", text))) or ["zz"]
    kind = rng.random()
    if kind < 0.25 or kind < 0.88 and not bodies:
        return "tokens", mutate(text, rng, rng.choice([1, 1, 2]))
    if kind < 0.28:
        at = rng.randrange(len(lines))
        return f"without line {at + 1}", "\n".join(lines[:at] + lines[at + 1:])
    module, name = name_module(project, rng, here)
    a, b, known = rng.choice(names), rng.choice(names), rng.choice(project.globals)
    wrong = a[1:] if rng.random() < 0.5 else a[:-1] + rng.choice("abcxyz")
    if kind > 0.88:
        line = rng.choice([
            f'import {{ {name} as zz }} from "{module}";', f'export * from "{module}";', f'import type * as zz from "{module}";', f'import "{module}";',
            f'declare module "{module}" {{ interface {name} {{ zz: 1 }} }}', "declare global { interface Array<T> { zz: 1 } }",
            "declare global { var zz: number }", "const zz = 1;", "export const zz = 1;", f'function zz(): import("{module}").{name} {{ return 0 as any }}'])
        return line, f"{text}\n{line}\n"
    line = rng.choice([
        f'let zz: import("{module}").{name} = 0 as any; zz.zz;', f'let zz: import("{module}").{name} = {a} as any; const zy: never = zz;',
        f'let zz: typeof import("{module}"); zz = 1;', f'import("{module}").then(zz => {{ const zy: never = zz.{name}; }});',
        f'const zz = require("{module}"); zz.{name}.zz;', f'({a} satisfies import("{module}").{name});',
        f"let zz: {known} = 1;", f"const zz: never = {known};", f"let zz: {known}; zz!.zz;", f"const zz: never = {a};", f"{wrong};", f"{a}.{wrong};",
        f"let zz: typeof {a} = {b};", f"if (Math.random() > 2) return {a} as any;", f"if (Math.random() > 2) return {a};", "// zz",
        f'let zz: import("{rng.choice(["fs", "node:fs", "path", "vitest", "react", "zz-none"])}").Stats = 1;'])
    lines.insert(rng.choice(bodies) + 1, line)
    return line, "\n".join(lines)


def compare(project, number, options):
    """What differs after an edit, or nothing."""
    rng, tree = random.Random(f"{options.seed} {number}"), project.tree()
    here, more = rng.choice(project.sources), rng.choice([[], ["--singleThreaded"], ["--checkers", "2"]])
    text = (corpora.CORPORA / here).read_text(errors="surrogateescape")
    what, new = edit(project, rng, here, text)
    starts = {side: project.home / side for side in project.compilers}
    # A new file, because the other trees and the corpora have links to the old one.
    (tree / here).unlink()
    try:
        if not project.emit:
            # The last build has to know the declarations of the file. Without --declaration it only does after an edit.
            (tree / here).write_text(text + "\n// zz\n", errors="surrogateescape")
            for side in project.compilers:
                project.build(side, tree, starts[side], more)
                starts[side] = tree / f"start-{side}"
                shutil.rmtree(starts[side], ignore_errors=True)
                (tree / "zzout").rename(starts[side])
        (tree / here).write_text(new, errors="surrogateescape")
        actual = project.build("tsb", tree, starts["tsb"], more)
        # Some orders in .tsbuildinfo follow the random order of Go's maps, so any answer that tsc gives is right.
        for _ in range(4):
            expected = project.build("tsc", tree, starts["tsc"], more)
            if expected == actual:
                return number, expected["output"].endswith("exit 0\n"), None
    finally:
        (tree / here).unlink()
        os.link(corpora.CORPORA / here, tree / here)
    found = sorted(n for n in expected.keys() | actual.keys() if expected.get(n) != actual.get(n))
    kept = options.out / f"{project.name}-{options.seed}-{number}"
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir(parents=True)
    (kept / "edited").write_text(new, errors="surrogateescape")
    for side, answer in (("tsc", expected), ("tsb", actual)):
        for name in found:
            (kept / f"{side}+{name.replace('/', '+')}").write_text(answer.get(name, "not written"))
    return number, False, f"{here}: {what[:200]} {' '.join(more)}: {', '.join(found[:4])}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("projects", nargs="*", metavar="PROJECT", help=", ".join(PROJECTS))
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--emit", action="store_true", help="write JavaScript, declarations and maps as well")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--only", type=int, help="the number of one edit")
    parser.add_argument("--tsb", type=Path, default=ROOT / "build/tsb")
    parser.add_argument("--out", type=Path, default=Path("/tmp/tsb-project-edits"))
    options = parser.parse_args()
    if unknown := [n for n in options.projects if n not in PROJECTS]:
        parser.error(f"no project named {', '.join(unknown)}")
    resource.setrlimit(resource.RLIMIT_STACK, (resource.getrlimit(resource.RLIMIT_STACK)[1],) * 2)
    differ = 0
    for name in options.projects or PROJECTS:
        project, results = Project(name, options), collections.Counter()
        with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
            numbers = range(options.count) if options.only is None else [options.only]
            for number, is_clean, difference in pool.map(lambda n: compare(project, n, options), numbers):
                results["differ" if difference else "without errors" if is_clean else "with errors"] += 1
                if difference:
                    print(f"  {name} {number}: {difference}", flush=True)
        shutil.rmtree(project.home)
        differ += results["differ"]
        equal = results["without errors"] + results["with errors"]
        print(f"{name}: {equal} of {equal + results['differ']} equal, {results['with errors']} of them with errors", flush=True)
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
