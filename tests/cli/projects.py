#!/usr/bin/env python3
"""Compares tsb with tsc on folders of several projects that refer to each other: output, exit status and every file.

usage: python3 tests/cli/projects.py [-v] [--seed N] [--count N] [--show N] [GROUP ...]
  references  tsc builds some of the projects, then each compiler compiles the one that refers to them
Every case is a random folder. Both compilers get it at the same path, one after the other, so that absolute paths in the
output are equal. Build tsb first: blood build --dev -o /tmp/tsb-cli (or set TSB)."""
import argparse
import collections
import concurrent.futures
import difflib
import json
import os
import random
import re
import shutil
import subprocess
from pathlib import Path

ORACLE = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
TSB = os.environ.get("TSB", "/tmp/tsb-cli")
WORK = Path("/tmp/tsb-projects")
# Explanations show the path of a lib file from the current directory.
LIB = re.compile(r"(?:(?:\.\./)*\.\.)?" + re.escape(str(ORACLE.parent)))


# ---- random folders

DECLARATIONS = {
    "value": "export const {n} = {k};\n",
    "text": "export const {n}: string = 'v{k}';\n",
    "function": "export function {n}(x: number) {{ return {{ x, tag: '{n}' as const }}; }}\n",
    "interface": "export interface {n} {{ id: number; name?: string }}\n",
    "class": "export class {n} {{ constructor(public a: number) {{}} get double() {{ return this.a * 2; }} }}\n",
    "const_enum": "export const enum {n} {{ A = {k}, B }}\n",
    "enum": "export enum {n} {{ A = {k}, B }}\n",
}
USES = {
    "value": ["export const u{i}: number = {n};\n", "export const u{i}: string = {n};\n"],
    "text": ["export const u{i} = {n}.length;\n", "export const u{i}: number = {n};\n"],
    "function": ["export const u{i} = {n}(1).tag;\n", "export const u{i} = {n}('no');\n"],
    "interface": ["export const u{i}: {n} = {{ id: 1 }};\n", "export const u{i}: {n} = {{}};\n"],
    "class": ["export const u{i} = new {n}(1).double;\n", "export const u{i} = new {n}();\n"],
    "const_enum": ["export const u{i} = {n}.A;\n", "export const u{i}: {n}.A = {n}.B;\n"],
    "enum": ["export const u{i} = {n}.A;\n", "export const u{i}: string = {n}.B;\n"],
}
MODULES = [{}, {"module": "commonjs"}, {"module": "nodenext"}, {"module": "esnext", "moduleResolution": "bundler"},
           {"module": "preserve"}, {"module": "node18"}]


def random_folder(r):
    """The files of a folder with 2 to 5 projects, p0 first. A project only refers to earlier ones, except in a few cycles."""
    files, projects = {}, []
    shared = dict(r.choice(MODULES))
    count = r.randint(2, 5)
    for p in range(count):
        name = f"p{p}"
        options = dict(shared if r.random() < 0.8 else r.choice(MODULES), composite=True)
        if r.random() < 0.7:
            options["outDir"] = r.choice(["dist", "./out/js"])
        if r.random() < 0.2:
            options["declarationDir"] = "types"
        source = r.choice(["", "", "src/"])
        if source and r.random() < 0.5:
            options["rootDir"] = "src"
        for option, chance in [("isolatedModules", 0.15), ("verbatimModuleSyntax", 0.1), ("preserveConstEnums", 0.2),
                               ("declarationMap", 0.15), ("skipLibCheck", 0.3), ("allowJs", 0.15), ("strict", 0.3)]:
            if r.random() < chance:
                options[option] = True
        if r.random() < 0.06:
            options["noEmit"] = True
        if r.random() < 0.1:
            options.pop("composite")
        if r.random() < 0.05:
            options["rewriteRelativeImportExtensions"] = True
        references = [q for q in range(p) if r.random() < 0.6]
        if p == count - 1 and not references:
            references = [r.randrange(p)]
        exports = []
        for f in range(r.randint(1, 3)):
            text, stem = "", f"{source}f{f}"
            kinds = r.sample(list(DECLARATIONS), r.randint(1, 3))
            for q in references:
                for other_stem, other_exports in projects[q]["exports"]:
                    if r.random() < 0.55:
                        text += import_text(r, name, stem, projects[q], other_stem, other_exports, shared, options, len(text))
            for k, kind in enumerate(kinds):
                text += DECLARATIONS[kind].format(n=f"{kind}{p}{f}", k=k + p)
            if r.random() < 0.15:
                text += f"export default {{ from: '{name}' }};\n"
            files[f"{name}/{stem}{r.choice(['.ts', '.ts', '.ts', '.tsx'])}"] = text
            exports.append((stem, [(kind, f"{kind}{p}{f}") for kind in kinds]))
        config = {"compilerOptions": options, "references": [{"path": f"../p{q}"} for q in references]}
        if r.random() < 0.08:
            config["references"].insert(r.randint(0, len(references)), {"path": "../missing"})
        if r.random() < 0.06 and p + 1 < count:
            config["references"].append({"path": f"../p{p + 1}", "circular": True})
        if r.random() < 0.3 or source:
            config["include"] = [f"{source}**/*" if source else "*"]
        if r.random() < 0.05:
            config["files"], config["include"] = [], []
        files[f"{name}/package.json"] = json.dumps(
            {"name": name, "version": "1.0.0", **({"type": "module"} if r.random() < 0.3 else {})})
        files[f"{name}/tsconfig.json"] = json.dumps(config, indent=2)
        projects.append({"name": name, "exports": exports, "references": references})
    if r.random() < 0.5:
        files["tsconfig.json"] = json.dumps({"files": [], "references": [{"path": f"./p{p}"} for p in range(count)]})
    links = [f"p{p}" for p in range(count)] if r.random() < 0.4 else []
    return files, links, projects


def import_text(r, name, stem, project, other_stem, exports, shared, options, salt):
    kind, export = r.choice(exports)
    up = "../" * (stem.count("/") + 1)
    ending = ".js" if options.get("module") in ("nodenext", "node18") or r.random() < 0.2 else ""
    if options.get("rewriteRelativeImportExtensions") and r.random() < 0.7:
        ending = ".ts"
    path = f"{up}{project['name']}/{other_stem}{ending}"
    if r.random() < 0.15:
        path = f"{project['name']}/{other_stem}{ending}"
    use = r.choices(USES[kind], [6, 1])[0].format(n=f"{export}", i=f"{export}{salt}")
    form = r.random()
    if form < 0.75:
        return f"import {{ {export} }} from '{path}';\n" + use
    if form < 0.85:
        return f"import type {{ {export} }} from '{path}';\n" + use
    if form < 0.92:
        return f"export * from '{path}';\n"
    return f"import whole{salt} from '{path}';\nexport const d{salt} = whole{salt};\n"


# ---- running both


def write_folder(at, files, links):
    shutil.rmtree(at, ignore_errors=True)
    for name, text in files.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        (at / name).write_text(text)
    if links:
        (at / "node_modules").mkdir(parents=True)
        for link in links:
            (at / "node_modules" / link).symlink_to(f"../{link}")


def read_folder(at):
    return {str(f.relative_to(at)): f.read_bytes() for f in sorted(at.rglob("*")) if f.is_file() and "node_modules" not in f.parts}


def run(compiler, args, at):
    environment = {**os.environ, "NO_COLOR": "1"}
    p = subprocess.run([str(compiler), *args], cwd=at, capture_output=True, timeout=120, env=environment)
    text = p.stdout.decode(errors="replace")
    return re.sub(r"(?:\.\./)*bundled:///libs", "bundled:///libs", LIB.sub("bundled:///libs", text)), p.returncode, p.stderr.decode(errors="replace")


def stopped_at(stderr, status):
    if found := re.search(r"^src/core/todo\.blood:\d+: (.+)$", stderr, re.M):
        return "todo " + found[1]
    return f"crash: {stderr.strip().splitlines()[0][:150]}" if stderr.strip() or status < 0 else None


def difference(expected, actual):
    return "\n".join(difflib.unified_diff(expected.splitlines(), actual.splitlines(), "tsc", "tsb", n=1, lineterm=""))


def play(at, files, links, steps):
    """Runs the steps with tsc, then from the same start with tsb. Returns "same", or what stopped tsb, or the first difference."""
    seen = []
    for compiler in (ORACLE, TSB):
        write_folder(at, files, links)
        results = []
        for who, args in steps:
            output, status, stderr = run(ORACLE if who == "tsc" else compiler, args, at)
            if compiler == TSB and who != "tsc":
                if reason := stopped_at(stderr, status):
                    return "stopped", reason
            results.append((args, output, status, read_folder(at)))
        seen.append(results)
    for (args, output, status, tree), (_, own_output, own_status, own_tree) in zip(*seen):
        where = " ".join(args)
        if status != own_status:
            return "status", f"{where}: exit {status}, tsb {own_status}\n{difference(output, own_output)}"
        if output != own_output:
            return "output", f"{where}\n{difference(output, own_output)}"
        for name in sorted(tree.keys() | own_tree.keys()):
            if tree.get(name) != own_tree.get(name):
                texts = [t.get(name, b"(no such file)").decode(errors="replace") for t in (tree, own_tree)]
                return "files", f"{where}: {name}\n{difference(*texts)}"
    return "same", ""


# ---- groups


def references_case(r):
    files, links, projects = random_folder(r)
    last = len(projects) - 1
    config = json.loads(files[f"p{last}/tsconfig.json"])
    # tsb doesn't emit declarations yet, so the project that it compiles isn't composite.
    for option in ("composite", "declarationDir", "declarationMap"):
        config["compilerOptions"].pop(option, None)
    files[f"p{last}/tsconfig.json"] = json.dumps(config, indent=2)
    steps = [("tsc", ["-p", f"p{p}"]) for p in range(last) if r.random() < 0.8]
    args = ["-p", f"p{last}"]
    for option, chance in [("--listFiles", 0.2), ("--explainFiles", 0.5), ("--traceResolution", 0.4), ("--noEmit", 0.2),
                           ("--listEmittedFiles", 0.3), ("--preserveSymlinks", 0.1), ("--pretty", 0.1)]:
        if r.random() < chance:
            args.append(option)
    return files, links, [*steps, ("both", args)]


GROUPS = {"references": references_case}


def main():
    parser = argparse.ArgumentParser(usage=__doc__.split("usage: ")[1].splitlines()[0])
    parser.add_argument("-v", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, default=300)
    parser.add_argument("--show", type=int, default=3)
    parser.add_argument("groups", nargs="*", default=list(GROUPS))
    o = parser.parse_args()
    for group in o.groups:
        def one(seed):
            files, links, steps = GROUPS[group](random.Random(f"{group} {seed}"))
            return seed, *play(WORK / f"{group}{seed}", files, links, steps)

        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            results = list(pool.map(one, range(o.seed, o.seed + o.count)))
        kinds = collections.Counter(kind for _, kind, _ in results)
        compared = o.count - kinds["stopped"]
        print(f"{group}: {kinds['same']} of {compared} the same, {kinds['stopped']} unanswered")
        for kind in ("status", "output", "files"):
            if kinds[kind]:
                print(f"  {kind}: {kinds[kind]}, seeds {[s for s, k, _ in results if k == kind][:12]}")
        for reason, n in collections.Counter(d.splitlines()[0] for _, k, d in results if k == "stopped").most_common():
            print(f"  {n:4} {reason}")
        if o.v:
            for seed, kind, details in [x for x in results if x[1] not in ("same", "stopped")][:o.show]:
                print(f"\n==== {group} {seed}: {kind}: {details}")


if __name__ == "__main__":
    main()
