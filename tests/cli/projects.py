#!/usr/bin/env python3
"""Compares tsb with tsc on folders of several projects that refer to each other: output, exit status and every file.

usage: python3 tests/cli/projects.py [-v] [--seed N] [--count N] [--show N] [GROUP ...]
  references  tsc builds some of the projects, then each compiler compiles the one that refers to them
  build       each compiler builds the folder with --build, files change, and it builds again
  status      tsc builds the folder, files change, then each compiler says what is out of date, or cleans it
  watch       each compiler watches the folder, or its last project, while files change; what it says last and the files count
  fixed       the cases of FIXED, which once made the compilers differ
Every other case is a random folder. Both compilers get it at the same path, one after the other, so that absolute paths in the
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
import time
from pathlib import Path

ORACLE = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
TSB = os.environ.get("TSB", "/tmp/tsb-cli")
WORK = Path("/tmp/tsb-projects")
# Explanations show the path of a lib file from the current directory.
CLOCK = re.compile(r"\d\d:\d\d:\d\d [AP]M")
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
        if "node_modules" in name:  # Packages are older than every build. `same_times` leaves them out.
            os.utime(at / name, (10**9, 10**9))
    if links:
        (at / "node_modules").mkdir(parents=True)
        for link in links:
            (at / "node_modules" / link).symlink_to(f"../{link}")


def read_folder(at):
    return {str(f.relative_to(at)): f.read_bytes() for f in sorted(at.rglob("*")) if f.is_file() and "node_modules" not in f.parts}


def read_times(at):
    return {str(f.relative_to(at)): f.stat().st_mtime_ns for f in at.rglob("*") if f.is_file() and "node_modules" not in f.parts}


def same_times(at, all_times, step, is_first):
    if is_first:
        all_times.append(read_times(at))
        return
    for name, ns in all_times[step].items():
        if (at / name).is_file():
            os.utime(at / name, ns=(ns, ns))


def change(at, edits):
    """Applies ("write", file, text), ("append", file, text), ("replace", file, text), which is one event for --watch and not two,
    ("remove", file), ("touch", file) and ("age", file)."""
    time.sleep(0.02)
    for kind, name, *text in edits:
        for file in [at / name] if "*" not in name else sorted(at.glob(name)):
            # `tsc -w` can read a config file while it's empty, and then leaves outputs beside the sources. tsb waits, see `waits_for_saves`.
            if file.name == "tsconfig.json" and file.exists() and kind in ("write", "append"):
                kind, text = "replace", [text[0] if kind == "write" else file.read_text() + text[0]]
            if kind == "write":
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text[0])
            elif not file.exists():
                continue
            elif kind == "replace":
                new = at.parent / f"{at.name}.new"
                new.write_text(text[0])
                new.replace(file)
            elif kind == "append":
                file.write_text(file.read_text() + text[0])
            elif kind == "remove":
                file.unlink()
            else:
                os.utime(file, None if kind == "touch" else (10**9, 10**9))
    time.sleep(0.02)


def run(compiler, args, at):
    environment = {**os.environ, "NO_COLOR": "1"}
    p = subprocess.run([str(compiler), *args], cwd=at, capture_output=True, timeout=120, env=environment)
    return clean_output(p.stdout.decode(errors="replace")), p.returncode, p.stderr.decode(errors="replace")


def stopped_at(stderr, status):
    if found := re.search(r"^src/core/todo\.blood:\d+: (.+)$", stderr, re.M):
        return "todo " + found[1]
    return f"crash: {stderr.strip().splitlines()[0][:150]}" if stderr.strip() or status < 0 else None


def difference(expected, actual):
    return "\n".join(difflib.unified_diff(expected.splitlines(), actual.splitlines(), "tsc", "tsb", n=1, lineterm=""))


NEW_TIMES = "(files with a new time)"


def play(at, files, links, steps, compilers=(ORACLE, TSB), options=()):
    """Runs the steps with tsc, then from the same start with tsb. A step is the arguments of a compiler, of tsc in both runs
    for "tsc", or the changes to make to files, for "change". Files that are written together may get equal times or not, and
    status messages depend on it, so the second run sets the times that the first one had. Returns "same", or what stopped tsb, or the first
    difference, or "known" if there are only differences that we want."""
    seen, all_times, known = [], [], ""
    for compiler in compilers:
        is_first = not seen
        write_folder(at, files, links)
        results = []
        same_times(at, all_times, 0, is_first)
        for i, (who, args) in enumerate(steps):
            if who == "change":
                change(at, args)
                same_times(at, all_times, i + 1, is_first)
                continue
            before = read_times(at)
            output, status, stderr = run(ORACLE if who == "tsc" else compiler, [*args, *options], at)
            if "panic: " in stderr:
                return "stopped", "tsc crashes"
            if compiler == TSB and who != "tsc":
                if reason := stopped_at(stderr, status):
                    return "stopped", reason
            times = read_times(at)
            written = "".join(f"{name}\n" for name in sorted(times) if times[name] != before.get(name))
            results.append((args, output, status, {**read_folder(at), NEW_TIMES: written.encode()}))
            same_times(at, all_times, i + 1, is_first)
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
                if name == NEW_TIMES and rewrites_enum_users(tree, *texts):
                    known = f"{where}: {name}\n{difference(*texts)}"
                    continue
                return "files", f"{where}: {name}\n{difference(*texts)}"
    return ("known", known) if known else ("same", "")


def rewrites_enum_users(tree, names, own_names):
    """Whether tsb only wrote more JavaScript files than tsc, with a source that exports an enum around. tsb can't tell whether that was a
    `const enum` in the last build, whose old values would stand in other files, so it writes those again. See COMPATIBILITY.md."""
    names, own_names = set(names.split()), set(own_names.split())
    return names < own_names and all(re.search(r"\.[cm]?jsx?$", name) for name in own_names - names) and any(
        name.endswith((".ts", ".tsx")) and re.search(rb"^export (const )?enum ", text, re.M) for name, text in tree.items())


def does_tsc_vary(at, files, links, steps):
    """Whether tsc's threads race, so that it answers differently from the same start, while tsb answers as tsc does when both use
    one thread."""
    return play(at, files, links, steps, options=["--singleThreaded"])[0] == "same" and any(
        play(at, files, links, steps, (ORACLE, ORACLE))[0] not in ("same", "stopped") for _ in range(10))


def clean_output(text):
    return re.sub(r"(?:\.\./)*bundled:///libs", "bundled:///libs", LIB.sub("bundled:///libs", CLOCK.sub("HH:MM:SS AM", text)))


# How a build of --watch starts. When the config file is gone there is only the error.
CYCLE = re.compile(r"[^\n]*(?:Starting incremental compilation|Starting compilation in watch mode)\.\.\.\n|(?=^error TS5083: )", re.M)


def play_watch(at, files, links, steps):
    """Like `play`, for one command that goes on while the later steps change files. How many builds there are depends on when each
    change is noticed, so only the last one counts, once nothing more is printed for a while."""
    (_, args), *changes = steps
    seen = []
    for compiler in (ORACLE, TSB):
        write_folder(at, files, links)
        if "-b" not in args:
            run(ORACLE, ["-b", args[1]], at)
        log = at.parent / f"{at.name}.log"
        results = []
        with open(log, "wb") as out:
            process = subprocess.Popen([str(compiler), *args], cwd=at, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                       env={**os.environ, "NO_COLOR": "1"})
            for i in range(len(changes) + 1):
                if i:
                    change(at, changes[i - 1][1])
                size, since, started = -1, time.time(), time.time()
                while True:
                    time.sleep(0.05)
                    text = log.read_bytes().decode(errors="replace")
                    if process.poll() is not None or time.time() - started > 60:
                        break
                    if len(text) != size:
                        size, since = len(text), time.time()
                    elif time.time() - since > 1.5 and text.rstrip().endswith("Watching for file changes."):
                        break
                if process.poll() is not None:
                    return "stopped", "tsc crashes" if compiler == ORACLE else stopped_at(text, 0) or f"exit {process.returncode}"
                last = CYCLE.split(text)[-1]
                results.append((clean_output(last), read_folder(at)))
            process.terminate()
            process.wait()
        log.unlink()
        seen.append(results)
    for i, ((output, tree), (own_output, own_tree)) in enumerate(zip(*seen)):
        where = f"{' '.join(args)}, after {[c for c, *_ in changes][:i]} {changes[i - 1][1] if i else ''}"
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
    steps = [("tsc", ["-p", f"p{p}"]) for p in range(last) if r.random() < 0.8]
    args = ["-p", f"p{last}"]
    for option, chance in [("--listFiles", 0.2), ("--explainFiles", 0.5), ("--traceResolution", 0.4), ("--noEmit", 0.2),
                           ("--listEmittedFiles", 0.3), ("--preserveSymlinks", 0.1), ("--pretty", 0.1)]:
        if r.random() < chance:
            args.append(option)
    return files, links, [*steps, ("both", args)]


def random_edits(r, files, projects):
    edits = []
    for _ in range(r.choice([0, 1, 1, 2, 3])):
        project = r.choice(projects)["name"]
        source = r.choice([f for f in files if f.startswith(project + "/") and f.endswith((".ts", ".tsx"))])
        config = f"{project}/tsconfig.json"
        edits.append(r.choice([
            ("touch", source), ("touch", source), ("append", source, "// a comment\n"), ("append", source, "export const more = 1;\n"),
            ("remove", source), ("age", source), ("write", f"{project}/{r.choice(['', 'src/'])}added.ts", "export const added = 1;\n"),
            ("touch", config), ("append", config, " "), ("remove", config), ("write", config, files[config].replace("{", '{ "files": 1,', 1)),
            ("write", config, files[config].replace('"compilerOptions": {', '"compilerOptions": { "removeComments": true, ')),
            ("touch", f"{project}/package.json"), ("write", f"{project}/package.json", json.dumps({"name": "renamed"})),
            ("remove", f"{project}/**/*.tsbuildinfo"), ("age", f"{project}/**/*.tsbuildinfo"), ("touch", f"{project}/**/*.tsbuildinfo"),
            ("write", f"{project}/tsconfig.tsbuildinfo", "{ not json"), ("remove", f"{project}/**/*.d.ts"), ("age", f"{project}/**/*.js"),
            ("touch", f"{project}/**/*.d.ts"), ("remove", f"{project}/**/*.js"),
        ]))
    return edits


def build_arguments(r, files, projects):
    roots = ["."] if "tsconfig.json" in files and r.random() < 0.5 else [f"p{len(projects) - 1}"]
    if r.random() < 0.2:
        roots = r.sample([f"p{p}" for p in range(len(projects))], r.randint(1, len(projects)))
        roots = [root + r.choice(["", "/", "/tsconfig.json"]) for root in roots]
    if r.random() < 0.05:
        roots.insert(r.randint(0, len(roots)), r.choice(["nowhere", "p0/f0.ts", "p1/other.json"]))
    return ["-b", *([] if roots == ["."] and r.random() < 0.5 else roots)]


def without_composite(r, files, chance):
    for name in files:
        if name.endswith("/tsconfig.json") and r.random() < chance:
            config = json.loads(files[name])
            config["compilerOptions"].pop("composite", None)
            if r.random() < 0.5:
                config["compilerOptions"]["incremental"] = True
            if r.random() < 0.2:
                config["compilerOptions"]["tsBuildInfoFile"] = "./info/build.tsbuildinfo"
            files[name] = json.dumps(config, indent=2)


def build_case(r):
    files, links, projects = random_folder(r)
    without_composite(r, files, r.choice([0, 0, 0.2, 1]))
    steps = []
    for i in range(r.choice([1, 2, 3, 4])):
        if i and (edits := random_edits(r, files, projects)):
            steps.append(("change", edits))
        args = build_arguments(r, files, projects)
        for option, chance in [("--verbose", 0.6), ("--force", 0.1), ("--stopBuildOnErrors", 0.15), ("--listFiles", 0.05), ("--clean", 0.05),
                               ("--explainFiles", 0.05), ("--listEmittedFiles", 0.2), ("--pretty", 0.1), ("--noEmit", 0.07), ("--incremental", 0.05),
                               ("--noEmitOnError", 0.1), ("--noCheck", 0.05), ("--sourceMap", 0.05), ("--traceResolution", 0.05)]:
            if r.random() < chance:
                args.append(option)
        steps.append(("both", args))
    return files, links, steps


def status_case(r):
    files, links, projects = random_folder(r)
    without_composite(r, files, 0.25)
    steps = [("tsc", build_arguments(r, files, projects))] if r.random() < 0.95 else []
    for _ in range(r.choice([1, 1, 2])):
        if edits := random_edits(r, files, projects):
            steps.append(("change", edits))
        args = build_arguments(r, files, projects)
        args += r.choice([["--dry"], ["--dry", "--verbose"], ["--dry", "--verbose"], ["--clean"], ["--clean", "--dry"], ["--verbose"], ["--verbose"],
                          ["--clean", "--verbose"], ["--dry", "--force"], ["--dry", "--force", "--verbose"]])
        for option, chance in [("--stopBuildOnErrors", 0.15), ("--listFiles", 0.05), ("--listEmittedFiles", 0.1), ("--pretty", 0.1),
                               ("--noEmit", 0.05), ("--incremental", 0.05), ("--declaration", 0.05),
                               ("--noCheck", 0.05), ("--sourceMap", 0.05)]:
            if r.random() < chance:
                args.append(option)
        steps.append(("both", args))
    return files, links, steps


def watch_case(r):
    files, links, projects = random_folder(r)
    without_composite(r, files, r.choice([0, 0.2, 1]))
    args = [*build_arguments(r, files, projects), "-w"] if r.random() < 0.6 else ["-p", f"p{len(projects) - 1}", "-w"]
    for option, chance in [("--stopBuildOnErrors", 0.1 if "-b" in args else 0), ("--noEmit", 0.07), ("--incremental", 0.1), ("--noEmitOnError", 0 if "-b" in args else 0.1)]:
        if r.random() < chance:
            args.append(option)
    changes = [edits for _ in range(r.choice([3, 4, 5])) if (edits := random_edits(r, files, projects))]
    return files, links, [("both", args), *(("change", edits) for edits in changes)]


def with_options(**more):
    return json.dumps({"compilerOptions": {"target": "es2015", "module": "esnext", "moduleResolution": "bundler", "jsx": "preserve", **more}})


def referring(options):
    """A folder with the project `lib`, and `app` that refers to it."""
    return {"lib/tsconfig.json": with_options(composite=True), "lib/a.ts": "/** @internal */\nexport const a = 1;\nexport const b = 1;\n",
            "app/tsconfig.json": json.dumps({**json.loads(with_options(**options)), "references": [{"path": "../lib"}]}),
            "app/c.ts": 'import { b } from "../lib/a";\nexport const c = b;\n'}


# A content mapper that hands each file back as it is, and answers the request `argv[1]` wrongly.
MAPPER = """import json, sys
def send(message):
    text = json.dumps(message).encode()
    sys.stdout.buffer.write(b"Content-Length: %d\\r\\n\\r\\n" % len(text) + text)
    sys.stdout.buffer.flush()
while header := sys.stdin.buffer.readline():
    sys.stdin.buffer.readline()
    request = json.loads(sys.stdin.buffer.read(int(header.split(b":")[1])))
    method, text = request["method"], request["params"].get("content", "")
    answer = {"jsonrpc": "2.0", "id": request["id"], "result": {
        "initialize": {"positionEncoding": "utf-8", "diagnosticSource": "fake"},
        "transform": {"text": text, "extension": ".ts", "mappings": [[0, len(text), 0, len(text), 0]]}}.get(method, {})}
    if method == sys.argv[1]:
        if sys.argv[2] == "null first": send(None)
        elif sys.argv[2] == "array": answer = [answer]
        elif sys.argv[2] == "error": answer["error"] = {"code": 1, "message": "no"}
        else: del answer["result"]
    send(answer)
"""


def mapped(*wrong):
    """A folder with a content mapper that does `wrong`, and the steps for it."""
    mapper = {"name": "mapper", "version": "1.0.0", "typescript": {"contentMapper": {"exec": ["python3", "tool.py", *wrong], "extensions": [".vue"]}}}
    return ({"tsconfig.json": '{"compilerOptions": {"composite": true}, "contentMappers": [{"package": "mapper", "extensions": [".vue"]}]}',
             "node_modules/mapper/package.json": json.dumps(mapper), "node_modules/mapper/tool.py": MAPPER,
             "a.vue": "export let a: number = 1;", "b.ts": "import { a } from './a.vue'; export let b = a;"}, [],
            [("both", ["-b", "--runExternalCode", "--singleThreaded"])] * 2)


FAR = "export interface F { far: 1 }\nexport declare function far(): F;\n"
SMALL_LIB = "".join(f"interface {name} {{}}\n" for name in (
    "Array<T>", "Boolean", "CallableFunction", "Function", "IArguments", "NewableFunction", "Number", "Object", "RegExp", "String"))


def edited(old, new, *more, between=(), last=(), **far):
    """A folder with a build before and one after m.ts changes from `old` to `new`, and `more` does. After such an edit tsb goes on without
    the trees of what m.ts can't reach, here "far" with its files `far`, when those are long enough. When that turns out to be wrong
    it needs them after all."""
    far = {"index": FAR, "long": "export {};\n//" + "x" * 1_000_000, **far}
    return ({"tsconfig.json": json.dumps({"compilerOptions": {
                 "incremental": True, "strict": True, "skipLibCheck": True, "declaration": True, "rootDir": "src", "outDir": "out", "types": [],
                 "noLib": True, "module": "esnext", "moduleResolution": "bundler", "target": "es2020"}, "include": ["src"]}),
             "src/m.ts": old, "src/f.ts": 'import { far } from "far";\nexport const f = far();\n', "src/lib.d.ts": SMALL_LIB,
             "node_modules/near/index.d.ts": "export interface N { near: 1 }\nexport declare function make(): N;\n",
             **{f"node_modules/far/{name}.d.ts": text for name, text in far.items()},
             "src/g.ts": 'import "far/long";\n'}, [],
            [("both", ["-p", "."]), *between, ("change", [("write", "src/m.ts", new), *more]), ("both", ["-p", ".", *last]), ("both", ["-p", "."])])


def with_body(body, before=""):
    return f'import {{ make }} from "near";\n{before}export function m(): void {{\n    {body}\n}}\n'


# The files, the links and the steps of each case.
FIXED = [
    # b.ts is outside of rootDir, so its output isn't where --clean looks.
    ({"tsconfig.json": '{"compilerOptions": {"rootDir": "src/in", "outDir": "dist"}}', "src/in/a.ts": "let a = 1;", "src/b.ts": "let b = 1;"}, [],
     [("both", ["-b", "--verbose"]), ("both", ["-b", "--verbose"]), ("both", ["-b", "--clean", "--dry"]), ("both", ["-b", "--clean"])]),
    # A .tsbuildinfo that can't be written doesn't mean that nothing was, unless there is nothing else to write.
    *(({"tsconfig.json": '{"compilerOptions": {"incremental": true, "noEmit": %s}}' % no_emit, "a.ts": "let a = 1;", "tsconfig.tsbuildinfo/x": ""}, [],
       [("both", ["-p", "."]), ("both", ["-b"])]) for no_emit in ("true", "false")),
    # A backslash separates directories in the names of files too, so nothing is written to dist/../../b.js.
    ({"tsconfig.json": '{"compilerOptions": {"outDir": "dist"}}', "a.ts": "let a = 1;", "x\\..\\..\\b.ts": "let b = 1;"}, [],
     [("both", ["-p", "."]), ("both", ["-b", "--clean"])]),
    # --watch builds from the .tsbuildinfo that it wrote, not from what became of the file, so there is nothing new to write.
    ({"tsconfig.json": '{"compilerOptions": {"composite": true}}', "a.ts": "export let a = 1;", "package.json": "{}"}, [],
     [("both", ["-b", "-w"]), ("change", [("write", "tsconfig.tsbuildinfo", "{ not json")]), ("change", [("write", "package.json", '{"name": "x"}')])]),
    # a.d.ts names lib/deep/shape, and a package.json that comes later makes that lib/deep.
    ({"tsconfig.json": '{"compilerOptions": {"composite": true, "module": "esnext", "moduleResolution": "bundler"}, "files": ["a.ts"]}',
      "a.ts": 'import { make } from "lib";\nexport const s = make();\n', "lib/package.json": '{"name": "lib", "types": "index.d.ts"}',
      "lib/index.d.ts": 'import { Shape } from "./deep/shape";\nexport declare function make(): Shape;\n',
      "lib/deep/shape.d.ts": "export interface Shape { side: number }\n"}, ["lib"],
     [("both", ["-b", "--verbose"]), ("both", ["-b", "--verbose"]), ("change", [("write", "lib/deep/package.json", '{"types": "shape.d.ts"}')]),
      ("both", ["-b", "--verbose"]), ("both", ["-b", "--verbose"])]),
    # One thread loads first what was asked for last. So b.ts finds q's package.json, though d.ts is printed before it.
    ({"tsconfig.json": '{"compilerOptions": {"module": "esnext", "moduleResolution": "bundler", "noEmit": true}, "files": ["a.ts", "b.ts"]}',
      "a.ts": 'import "./d";', "d.ts": 'import "q";', "b.ts": 'import "q";',
      "node_modules/q/package.json": '{"name": "q", "types": "i.d.ts"}', "node_modules/q/i.d.ts": "export {};"}, [],
     [("both", ["-p", ".", "--traceResolution", "--singleThreaded"])]),
    # And f3.ts is the first to ask for the output of lib/v.ts, so it comes right after f0.ts among the importers.
    ({"lib/tsconfig.json": '{"compilerOptions": {"composite": true}}', "lib/v.ts": "export const v = 1;",
      "app/tsconfig.json": '{"compilerOptions": {"composite": true}, "references": [{"path": "../lib"}]}',
      **{f"app/f{i}.ts": f'import {{ v }} from "../lib/v";\nexport const u{i}: number = v;\n' for i in range(4)}}, [],
     [("tsc", ["-b", "lib"]), ("both", ["-p", "app", "--explainFiles", "--singleThreaded"])]),
    # These options add imports to files whose text stays the same, and take them away again.
    ({"tsconfig.json": with_options(), "a.tsx": "export const a = <div/>;\nexport async function f() { await 1; }\n", "b.ts": "export const b = 1;\n",
      "node_modules/tslib/package.json": '{"name": "tslib", "types": "i.d.ts"}', "node_modules/tslib/i.d.ts": "export {};"}, [],
     [("both", ["-p", ".", "-w"]), *(("change", [("write", "tsconfig.json", with_options(**more))]) for more in (
         {"importHelpers": True}, {"importHelpers": True, "jsx": "react-jsx"}, {"jsx": "react-jsx", "jsxImportSource": "b"}, {}))]),
    # The files that --watch writes don't make it build again, which would say nothing about them.
    ({"tsconfig.json": '{"compilerOptions": {"incremental": true, "listEmittedFiles": true}}', "a.ts": "export let a = 1;"}, [],
     [("both", ["-p", ".", "-w"]), ("change", [("replace", "a.ts", "export let a = 2;")])]),
    # The declarations of lib changed in a build of its own. Only tsb notices that, but what tsc sees comes first in the message.
    (referring({"declaration": True}), [], [("tsc", ["-b", "app"]), ("change", [("write", "lib/tsconfig.json", with_options(composite=True, stripInternal=True))]),
                                            ("tsc", ["-b", "lib"]), ("change", [("append", "app/tsconfig.json", "\n")]), ("both", ["-b", "app", "--verbose"])]),
    # The .tsbuildinfo of app says that the text of the declarations is still the same.
    (referring({"composite": True}), [], [("tsc", ["-b", "app"]), ("change", [("touch", "lib/a.d.ts")]), ("both", ["-b", "app", "--verbose"])]),
    # The type of B can't be written, which is found twice. The .tsbuildinfo says it once.
    ({"tsconfig.json": '{"compilerOptions": {"composite": true, "noEmitOnError": true}}', "b.ts": "import { A } from './a';\nexport const B = A;\n",
      "a.ts": "type T = { readonly A: unique symbol };\nexport const A: T = 0 as any;\n"}, [], [("both", ["-p", "."])]),
    # Printing b.ts would miss a global type. But its error from the first build is still there, so the second doesn't print it.
    ({"tsconfig.json": '{"compilerOptions": {"composite": true, "noEmitOnError": true, "target": "es2022", "module": "nodenext"}}', "c.ts": "export let c = 1;",
      "b.ts": 'import source a from "./a.wasm";\nconst b: AbstractModuleSource = a;\n'}, [],
     [("both", ["-p", "."]), ("change", [("write", "c.ts", "export let c = 2;")]), ("both", ["-p", "."])]),
    # b.ts keeps a.js from being written. When that error is gone, so is c.js, but .tsbuildinfo doesn't say that a.js needs it.
    ({"tsconfig.json": '{"compilerOptions": {"composite": true, "noEmitOnError": true, "allowJs": true, "checkJs": true, "outDir": "out"}, "exclude": ["out"]}',
      "a.js": 'exports.c = require("./c");\n', "b.ts": "export const b: number = '';\n", "c.js": "exports.x = 1;\n"}, [],
     [("both", ["-p", "."]), ("change", [("remove", "c.js")]), ("both", ["-p", "."]), ("change", [("write", "b.ts", "export const b = 1;\n")]), ("both", ["-p", "."]),
      ("change", [("write", "c.js", "exports.x = 1;\n")]), ("both", ["-p", "."])]),
    # Edits to a body after which the files that it can reach are enough, without and with an error. An ambient module, a global name for a
    # module and what a module adds to one of those files are among them.
    edited(with_body("make();"), with_body("make().near;")),
    edited(with_body("make();"), with_body("make().far;")),
    edited(with_body("make();"), with_body('let a: import("amb").A = "";'), index='/// <reference path="./amb.d.ts" />\n' + FAR,
           amb='declare module "amb" { export type A = 1; }\n'),
    edited(with_body("make();"), with_body("Far.far();"), index=FAR + "export as namespace Far;\n"),
    edited(with_body("make();"), with_body("make().added.x;"), index=FAR + 'declare module "near" { interface N { added: 1 } }\n'),
    # And edits that need more: the body names another module, also when that has its trees but not those of what is added to it,
    edited(with_body("make();"), with_body('let a: import("far").F = make();')),
    edited(with_body("make();"), with_body('(0 as any as import("far").F).added.x;'), index=FAR + "declare global { interface String { far: 1 } }\n",
           long='import "far";\ndeclare module "far" { interface F { added: 1 } }\n//' + "x" * 1_000_000),
    # its declarations change, which for the second is only clear from "near",
    edited(with_body("make();"), with_body("make();", "export const n = 1;\n")),
    edited(with_body("", "export function g() { const a: any = 1; return a; }\n"), with_body("", "export function g() { return make(); }\n")),
    edited(with_body("make();"), with_body("make();", 'export * from "far";\n')),
    edited(with_body("make();"), with_body("make();", "declare global { interface Array<T> { far: 1 } }\n")),
    edited("var a = 1;\n", "var a = '';\n"),
    # there are other files, or one changed that looks as old as before,
    edited(with_body("make();"), with_body('let a: typeof import("far/more");'), more="export {};\n"),
    edited(with_body("make();"), with_body("make().near;"), ("write", "src/new.ts", "export {};\n"), ("age", "src/new.ts")),
    edited(with_body("make();"), with_body("make().near;"), ("remove", "src/f.ts")),
    edited(with_body("make();"), with_body("make().near;"), ("write", "node_modules/far/index.d.ts", FAR.replace("1", "2")), ("age", "node_modules/far/index.d.ts")),
    # there are other options, or files that an earlier build didn't write, also when an error in syntax comes before all checks,
    edited(with_body("make();"), with_body("make().near;"), last=["--strict", "false"]),
    *(edited(with_body("make();"), with_body(body), between=[("change", [("append", "src/f.ts", "\n")]), ("both", ["-p", ".", "--noEmit"])])
      for body in ("make().near;", "let = ;")),
    # and one of the files that it needs then is too deep for any thread but the first.
    edited(with_body("make();"), with_body('let a: import("far").F = make();'), index=FAR + f"export type Deep = {'[' * 3000}{']' * 3000};\n"),
    # Tools that don't keep to the protocol. A build that couldn't start its tool isn't up to date.
    *(mapped(*wrong) for wrong in (("none", ""), ("initialize", "error"), ("transform", "array"), ("transform", "no result"), ("transform", "null first"))),
]


GROUPS = {"fixed": None, "watch": watch_case, "references": references_case, "build": build_case, "status": status_case}


def writes_again():
    """Says what is wrong with the build after one that couldn't write all output. tsc never writes the rest, so this is about
    tsb alone: see COMPATIBILITY.md."""
    for options in ({"incremental": True}, {"composite": True}):
        for args in (["-b"], ["-p", "."]):
            at = WORK / "again"
            write_folder(at, {"tsconfig.json": json.dumps({"compilerOptions": {"outDir": "out", **options}}), "a.ts": "export let a = 1;",
                              "out/a.js/x": "", "out/a.d.ts/x": ""}, [])
            first = run(TSB, args, at)
            shutil.rmtree(at / "out/a.js")
            shutil.rmtree(at / "out/a.d.ts")
            second = run(TSB, args, at)
            missing = [n for n in ("a.js", "a.d.ts")[:1 + ("composite" in options)] if not (at / "out" / n).is_file()]
            if first[1] != 2 or second[1] != 0 or missing:
                return f"{options} {args}: exit {first[1]}, then {second[1]}, without {missing}\n{second[0]}{second[2]}"
    return None


def misses_edits():
    """Says after which edits --watch ends with other errors than a fresh run has. tsc misses some of them, so this is about tsb alone."""
    at, log = WORK / "quick", WORK / "quick.log"
    long = "".join(f"export const o{i} = [{i}, {i + 1}].map(n => ({{ n, s: `${{n}}`, t: [n, 'k{i}'] as const }})).filter(o => o.n > {i}).map(o => o.t[1].length);\n"
                   for i in range(3000))

    def config(strict, **more):
        return json.dumps({"compilerOptions": {"noEmit": True, "types": [], "strict": strict}, **more})

    def replace(name, text):
        (at / "new.tmp").write_text(text)
        os.replace(at / "new.tmp", at / name)

    def save_during_build():
        # The new config makes it watch what is below the directory too, and the long file keeps it busy.
        replace("tsconfig.json", config(True))
        time.sleep(0.15)
        replace("b.ts", 'export const b: number = "x";\n')

    def write_config_often():
        for i in range(20):
            (at / "tsconfig.json").write_text(config(i == 19, include=["*"]))

    for edit, text, times in ((save_during_build, long, 2), (write_config_often, "", 10)):
        for _ in range(times):
            write_folder(at, {"tsconfig.json": config(False, include=["*"]), "a.ts": text, "b.ts": "export function f(x) { return x; }\n"}, [])
            with open(log, "wb") as out:
                process = subprocess.Popen([TSB, "-p", ".", "-w"], cwd=at, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                           env={**os.environ, "NO_COLOR": "1"})
                for step in (lambda: None, edit):
                    step()
                    size, since = -1, time.time()
                    while process.poll() is None and (time.time() - since < 1.5 or not output.rstrip().endswith("Watching for file changes.")):
                        time.sleep(0.05)
                        output = log.read_text(errors="replace")
                        if len(output) != size:
                            size, since = len(output), time.time()
                process.terminate()
                process.wait()
            last, fresh = ([line for line in t.splitlines() if "error TS" in line] for t in (CYCLE.split(output)[-1], run(TSB, ["-p", "."], at)[0]))
            if last != fresh:
                return f"{edit.__name__}: {last}, but a fresh run says {fresh}"
    return None


def held_up(at, args, then):
    """Runs tsb until it writes out/a.js, calls `then` with the process and lets it go on. The pipe in the place of a.js holds it up,
    since it has no room for all of the text."""
    pipe = at / "out/a.js"
    pipe.unlink(missing_ok=True)
    pipe.parent.mkdir(exist_ok=True)
    os.mkfifo(pipe)
    p = subprocess.Popen([TSB, *args], cwd=at, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    # Opening the other end waits for tsb, which goes on writing into the pipe when its name is gone.
    with open(pipe, "rb") as f:
        pipe.unlink()
        then(p)
        f.read()
    return p


def notices_edits():
    """Says where tsb keeps an old output after an edit during a build, or a build that is killed. tsc keeps it, so this is about
    tsb alone: see COMPATIBILITY.md."""
    at = WORK / "during"
    old, new = (f"export const a = {value};\n// {'x' * 100_000}\n" for value in (1, 2))

    def start(options):
        write_folder(at, {"tsconfig.json": json.dumps({"compilerOptions": {"outDir": "out", **options}}), "a.ts": old}, [])

    def edit(_=None):
        (at / "a.ts").write_text(new)

    def output():
        return (at / "out/a.js").read_text() if (at / "out/a.js").is_file() else "nothing"

    for args in (["-p", "."], ["-b"]):
        start({"incremental": True})
        run(TSB, args, at)
        edit()
        held_up(at, args, lambda p: p.kill()).communicate(timeout=60)
        (at / "a.ts").write_text(old)
        run(TSB, args, at)
        if output() != old:
            return f"{args}: killed and the edit taken back, then a.js has {output()[:20]}"
    for options in ({"incremental": True}, {}):
        start(options)
        held_up(at, ["-b"], edit).communicate(timeout=60)
        run(TSB, ["-b"], at)
        if output() != new:
            return f"-b {options}: edited during a build, then a.js has {output()[:20]}"
    for args in (["-w"], ["-b", "-w"]):
        start({})
        p = held_up(at, args, edit)
        end = time.time() + 20
        while output() != new and time.time() < end:
            time.sleep(0.05)
        p.kill()
        p.communicate()
        if output() != new:
            return f"{args}: edited during the first build, and a.js has {output()[:20]}"
    return None


def waits_for_saves():
    """Says where a build under --watch reads tsconfig.json while a program saves it, which puts outputs beside the sources."""
    at = WORK / "saves"
    for args in (["-w"], ["-b", "-w"]):
        write_folder(at, {"tsconfig.json": '{"compilerOptions": {"outDir": "out"}}', "a.ts": "export const a = 1;"}, [])
        with open(at.parent / "saves.log", "wb") as log:
            p = subprocess.Popen([str(TSB), *args], cwd=at, stdout=log)
        builds = lambda: (at.parent / "saves.log").read_bytes().count(b"Watching for file changes")
        end = time.time() + 20
        while not builds() and time.time() < end:
            time.sleep(0.05)
        # Programs like Node empty the file first.
        with open(at / "tsconfig.json", "w") as file:
            time.sleep(0.01)
            file.write('{"compilerOptions": {"outDir": "out", "removeComments": true}}')
        while builds() < 2 and time.time() < end:
            time.sleep(0.05)
        p.kill()
        p.wait()
        if (at / "a.js").is_file():
            return f"{args}: there is an a.js beside a.ts"
    return None


def updates_enums():
    """Says where the JavaScript of another file keeps the value of an enum that isn't constant any more, as it does with tsc."""
    at = WORK / "enums"
    write_folder(at, {"tsconfig.json": '{"compilerOptions": {"incremental": true, "declaration": true, "outDir": "out", "module": "esnext"}}',
                      "a.ts": "export const enum E { A = 1 }", "b.ts": "export { E } from './a';",
                      "c.ts": "import { E } from './b';\nexport const c = E.A;"}, [])
    run(TSB, ["-p", "."], at)
    (at / "a.ts").write_text("export enum E { A = 2 }")
    run(TSB, ["-p", "."], at)
    text = (at / "out/c.js").read_text()
    return None if "c = E.A;" in text else text


def main():
    parser = argparse.ArgumentParser(usage=__doc__.split("usage: ")[1].splitlines()[0])
    parser.add_argument("-v", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, default=300)
    parser.add_argument("--show", type=int, default=3)
    parser.add_argument("groups", nargs="*", default=list(GROUPS))
    o = parser.parse_args()
    for group in o.groups:
        count = len(FIXED) if group == "fixed" else o.count
        def one(seed):
            files, links, steps = FIXED[seed % len(FIXED)] if group == "fixed" else GROUPS[group](random.Random(f"{group} {seed}"))
            at, is_watch = WORK / f"{group}{seed}", "-w" in steps[0][1]
            kind, details = (play_watch if is_watch else play)(at, files, links, steps)
            if kind not in ("same", "known", "stopped") and not is_watch and does_tsc_vary(at, files, links, steps):
                kind = "varies"
            return seed, kind, details

        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            results = list(pool.map(one, range(o.seed, o.seed + count)))
        for check in (writes_again, misses_edits, notices_edits, waits_for_saves, updates_enums) if group == "fixed" else ():
            if wrong := check():
                print(f"{check.__name__}: {wrong}")
        kinds = collections.Counter(kind for _, kind, _ in results)
        compared = count - kinds["stopped"] - kinds["varies"] - kinds["known"]
        print(f"{group}: {kinds['same']} of {compared} the same, {kinds['stopped']} unanswered, {kinds['varies']} where tsc varies, "
              f"{kinds['known']} with known differences")
        for kind in ("status", "output", "files", "varies", "known"):
            if kinds[kind]:
                print(f"  {kind}: {kinds[kind]}, seeds {[s for s, k, _ in results if k == kind][:12]}")
        for reason, n in collections.Counter(d.splitlines()[0] for _, k, d in results if k == "stopped").most_common():
            print(f"  {n:4} {reason}")
        if o.v:
            for seed, kind, details in [x for x in results if x[1] not in ("same", "stopped", "varies", "known")][:o.show]:
                print(f"\n==== {group} {seed}: {kind}: {details}")


if __name__ == "__main__":
    main()
