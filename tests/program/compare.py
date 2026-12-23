#!/usr/bin/env python3
"""Compares what tsb and tsc say about which files a program has, on the conformance corpus or on projects.

usage: tests/program/compare.py [--mode list|trace|explain] [--tsb PATH] [--all] [--diff N] [FILTER...]
       tests/program/compare.py --projects DIR...

Each test case is written to a directory of its own and both compilers run there with --listFilesOnly, which loads the
files and reports syntax, option and loading errors but checks no types. Standard output and the exit code must be equal,
except for where the lib files are. Without --all only cases with several files run. A case is the first configuration of
its test; one with a tsconfig.json runs with -p. Answers of tsc are kept in /tmp/tsb-program; delete that when the options below change.
"""
import argparse, collections, concurrent.futures, difflib, hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

HOME = Path.home()
CASES = HOME / "ref/ts/tsc/testdata/tests/cases"
ORACLE = HOME / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
WORK = Path("/tmp/tsb-program")
OPTION = re.compile(r"^//\s*@(\w+)\s*:\s*([^\r\n]*)", re.M)
MODES = {"list": [], "trace": ["--traceResolution"], "explain": ["--explainFiles"]}

LISTS = {"lib", "types", "typeroots", "customconditions", "modulesuffixes", "rootdirs"}
SINGLE = {
    "allowarbitraryextensions", "allowimportingtsextensions", "allowjs", "allowsyntheticdefaultimports", "alwaysstrict",
    "baseurl", "checkjs", "composite", "declaration", "declarationdir", "declarationmap", "deduplicatepackages",
    "downleveliteration", "emitdeclarationonly", "emitdecoratormetadata", "erasablesyntaxonly", "esmoduleinterop",
    "exactoptionalpropertytypes", "experimentaldecorators", "forceconsistentcasinginfilenames", "importhelpers",
    "incremental", "inlinesourcemap", "inlinesources", "isolateddeclarations", "isolatedmodules", "jsx", "jsxfactory",
    "jsxfragmentfactory", "jsximportsource", "libreplacement", "maproot", "maxnodemodulejsdepth", "module",
    "moduledetection", "moduleresolution", "noemit", "noemitonerror", "noimplicitany", "nolib", "noresolve", "outdir",
    "outfile", "preserveconstenums", "preservesymlinks", "reactnamespace", "resolvejsonmodule",
    "resolvepackagejsonexports", "resolvepackagejsonimports", "rootdir", "sourcemap", "sourceroot", "strict",
    "strictnullchecks", "strictpropertyinitialization", "target", "tsbuildinfofile", "verbatimmodulesyntax",
}


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig", "surrogateescape")


def read_case(path):
    """The files, links and command line options of a test."""
    text = decode(path.read_bytes())
    options, files, links, name, start = {}, [], [], None, 0
    for m in OPTION.finditer(text):
        key, value = m[1].lower(), m[2].strip()
        if key == "filename":
            if name is not None:
                files.append((name, text[start:m.start()]))
            name, start = value, min(m.end() + 1, len(text))
        elif key in ("link", "symlink"):
            links.append(value if key == "link" else f"{value} -> {name}")
        elif key in LISTS:
            options[key] = value
        elif key in SINGLE:
            options[key] = value.split(",")[0].strip()
    files.append((name or path.name, text[start:]))
    return files, links, {k: v for k, v in options.items() if v and v != "*"}


def inside(root, name):
    return root / os.path.normpath("/" + name.replace("\\", "/")).lstrip("/")


def write_case(root, files, links):
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    names = []
    for name, text in files:
        at = inside(root, name)
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_bytes(text.encode("utf-8", "surrogateescape"))
        names.append(str(at.relative_to(root)))
    for link in links:
        if "->" not in link:
            continue
        target, at = (inside(root, x.strip()) for x in link.split("->"))
        at.parent.mkdir(parents=True, exist_ok=True)
        if not at.exists():
            at.symlink_to(target)
    is_source = lambda n: re.search(r"\.([cm]?[tj]s|[tj]sx)$", n) and "node_modules/" not in n
    last = files[-1][1]
    if re.search(r"require\(|reference\spath", last) and is_source(names[-1]):
        return [names[-1]]
    return list(dict.fromkeys(n for n in names if is_source(n)))


def run(binary, args, cwd):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(HOME), "PWD": str(cwd)}
    try:
        p = subprocess.run([binary, *args], cwd=cwd, env=env, capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "timeout"
    out = re.sub(r"[^\s'\"]*typescript-linux-x64/lib/(?=lib\.)", "bundled:///libs/", p.stdout.decode("utf-8", "replace"))
    if p.returncode > 100 or p.returncode < 0:
        out += p.stderr.decode("utf-8", "replace")
    return f"{out}exit {p.returncode}\n"


def cached_oracle(args, cwd, key):
    at = WORK / "oracle" / hashlib.sha1(key.encode()).hexdigest()
    if at.exists():
        return at.read_text()
    out = run(ORACLE, args, cwd)
    at.parent.mkdir(parents=True, exist_ok=True)
    at.write_text(out)
    return out


def compare_case(path, o):
    files, links, options = read_case(path)
    # The path is in the output, so it must be the same in every run.
    root = WORK / "cases" / hashlib.sha1(str(path).encode()).hexdigest()[:12]
    names = write_case(root, files, links)
    args = ["--listFilesOnly", "--pretty", "false", *MODES[o.mode]]
    for k, v in options.items():
        args += [f"--{k}", v]
    configs = [n for n, _ in files if n.lower().endswith("tsconfig.json") and "node_modules/" not in n]
    args += ["-p", str(inside(root, configs[0]).relative_to(root))] if configs else ["--ignoreConfig", *names]
    want = cached_oracle(args, root, f"{path} {args}")
    got = run(o.tsb, args, root)
    shutil.rmtree(root, ignore_errors=True)
    return str(path.relative_to(CASES)), args, want, got


def compare_project(path, o):
    args = ["-p", ".", "--listFilesOnly", "--pretty", "false", *MODES[o.mode]]
    return str(path), args, run(ORACLE, args, path), run(o.tsb, args, path)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=MODES, default="list")
    p.add_argument("--tsb", default="/tmp/tsb")
    p.add_argument("--all", action="store_true")
    p.add_argument("--diff", type=int, default=0, help="show the difference of the first N failures")
    p.add_argument("--projects", nargs="+", type=Path)
    p.add_argument("filters", nargs="*")
    o = p.parse_args()
    if o.projects:
        todo, job = o.projects, compare_project
    else:
        todo = []
        for f in sorted(CASES.rglob("*.ts*")):
            if o.filters and not any(x in str(f) for x in o.filters):
                continue
            if o.all or o.filters or re.search(rb"^//\s*@filename", f.read_bytes(), re.I | re.M):
                todo.append(f)
        job = compare_case
    same, failed = 0, []
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        for name, args, want, got in pool.map(lambda x: job(x, o), todo):
            if want == got:
                same += 1
            else:
                failed.append({"case": name, "args": args, "want": want, "got": got})
    kinds = collections.defaultdict(list)
    for i, f in enumerate(failed):
        lines = list(difflib.unified_diff(f["want"].splitlines(), f["got"].splitlines(), "tsc", "tsb", lineterm="", n=1))
        trap = re.search(r".*\bdbg\b.*|blood trap.*", f["got"])
        if i < o.diff:
            print(f"---- {f['case']}\n     {' '.join(f['args'])}")
            print(trap[0] if trap else "\n".join(lines[:40]))
        first = next((x for x in lines[2:] if x[0] in "-+" and not x[1:].startswith("exit")), "only the exit code")
        code = re.search(r"TS\d+", first)
        kinds[trap[0][:120] if trap else first[0] + code[0] if code else re.sub(r"/tmp/\S*/", "", first)[:100]].append(f["case"])
    for kind, cases in sorted(kinds.items(), key=lambda x: -len(x[1])):
        print(f"{len(cases):5}  {kind}   e.g. {cases[0]}")
    (WORK / f"failed-{o.mode}.json").write_text(json.dumps(failed))
    print(f"{o.mode}: {same} of {len(todo)} equal; the others are in {WORK}/failed-{o.mode}.json")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
