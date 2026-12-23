#!/usr/bin/env python3
"""Compares the tsb command with tsc: standard output, exit status and written files. `tsb-test --kind tsc,tsbuild` compares it with
the reference's baselines of whole command lines.

usage: python3 tests/cli/compare.py [-v] [GROUP ...]
  help        --help, --all, --version and no arguments, in terminals of several widths and kinds, beside tsc itself
  init        --init with random options, beside tsc itself
  config      --showConfig and errors in random config files, on disk, beside tsc itself
  locale      --locale with many language tags, and what each of the 13 translations changes, beside tsc itself
  trace       the files of --generateTrace, without the times, beside tsc itself
Build tsb first: blood build --dev -o /tmp/tsb-cli (or set TSB)."""
import collections
import concurrent.futures
import fcntl
import importlib.util
import json
import os
import pty
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORACLE = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
TSB = os.environ.get("TSB", "/tmp/tsb-cli")


def in_parallel(function, items):
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        return list(pool.map(function, items))


def stopped_at(stderr, status):
    """Why tsb gave no answer: the piece that isn't ported, or None when it did answer."""
    if found := re.search(r"^src/core/todo\.blood:\d+: (.+)$", stderr, re.M):
        return "todo " + found[1]
    if status == 5:
        return "no type check or emit"
    return None


# ---- beside tsc


def run(program, args, cwd, env, width):
    """Runs in a terminal `width` characters wide, or with a pipe when that's None."""
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "PWD": str(cwd), **env}
    if width is None:
        ran = subprocess.run([program, *args], cwd=cwd, env=env, capture_output=True, stdin=subprocess.DEVNULL)
        return ran.returncode, ran.stdout.decode("utf-8", "replace"), ran.stderr.decode("utf-8", "replace")
    ours, theirs = pty.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack("HHHH", 24, width, 0, 0))
    process = subprocess.Popen([program, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=theirs, stderr=subprocess.PIPE)
    os.close(theirs)
    chunks = []
    while True:
        try:
            chunk = os.read(ours, 65536)
        except OSError:
            break
        if not chunk:
            break
        chunks.append(chunk)
    os.close(ours)
    stderr = process.stderr.read().decode("utf-8", "replace")
    return process.wait(), b"".join(chunks).decode("utf-8", "replace"), stderr


def comparable(name, text):
    """Leaves out of a trace what depends on time, and on where each program keeps the library and binds files."""
    if not name.startswith("trace/"):
        return text
    text = re.sub(r"bundled:///libs/|/[^\"]*?/typescript-linux-x64/lib/", "LIB/", text, flags=re.I)
    if name != "trace/trace.json":
        # A unique symbol's name has a number, which differs in every run of tsc.
        return re.sub(r"(__@\w+@)\d+", r"\1N", text)
    events = [e for e in json.loads(text) if e["ph"] in "BEI" and not e["name"].startswith("bind")]
    # An incremental build notes that the main thread writes output once for each file in tsc, and once for all in tsb.
    whole = {(e["ph"], e["cat"], e["name"]) for e in events if "args" not in e}
    return [sorted(whole), sorted(json.dumps([e["ph"], e["cat"], e["name"], e["args"]]) for e in events if "args" in e)]


def live_case(case):
    """Each program gets the same files at the same path, because output names it."""
    args, files, env, width = case
    results = []
    with tempfile.TemporaryDirectory(prefix="tsb-cli-") as scratch:
        root = Path(scratch) / "project"
        for program in (ORACLE, TSB):
            shutil.rmtree(root, ignore_errors=True)
            root.mkdir()
            for name, text in files.items():
                at = Path(os.path.normpath(root / name))
                at.parent.mkdir(parents=True, exist_ok=True)
                at.write_text(text)
            status, output, stderr = run(program, args, root, env, width)
            after = {str(p.relative_to(root)): p.read_bytes().decode("utf-8", "replace") for p in root.rglob("*") if p.is_file()}
            written = {name: comparable(name, text) for name, text in sorted(after.items()) if files.get(name) != text}
            results.append(({"status": status, "output": output, "files": written}, stderr))
    name = json.dumps({"args": args, "env": env, "width": width, "files": files})
    return name, results[0], results[1]


def beside_tsc(cases):
    results, unanswered = [], collections.Counter()
    for name, (want, tsc_stderr), (got, stderr) in in_parallel(live_case, cases):
        if want["status"] < 0 or "panic:" in tsc_stderr:
            unanswered["tsc crashes"] += 1
        elif reason := stopped_at(stderr, got["status"]):
            unanswered[reason] += 1
        else:
            results.append((name, want, got))
    return results, unanswered


def help():
    environments = [
        {}, {"TERM": "xterm-256color"}, {"COLORTERM": "truecolor"}, {"TERM": "dumb"}, {"NO_COLOR": "1"}, {"NO_COLOR": ""},
        {"FORCE_COLOR": "1"}, {"FORCE_COLOR": "0"}, {"FORCE_COLOR": "", "NO_COLOR": "1"}, {"OS": "Windows_NT"},
        {"OS": "Windows_NT", "WT_SESSION": "x"}, {"OS": "windows", "TERM_PROGRAM": "vscode"},
    ]
    commands = [[], ["--help"], ["-h"], ["-?"], ["--all"], ["--help", "--all"], ["-b", "--help"], ["--version"], ["-v"], ["-b", "-h", "x"]]
    widths = [None, 1, 40, 59, 60, 79, 80, 81, 100, 119, 120, 121, 200]
    return beside_tsc([(args, {}, env, width) for args in commands for env in environments for width in widths])


def init():
    pick = random.Random(5).choice
    names = re.findall(r'CommandLineOption \{ name: "(\w+)"', (ROOT / "src/config/declarations_generated.blood").read_text())
    values = ["true", "false", "null", "es5", "ES2022", "commonjs", "nodenext", "dom,es6", "a,b", "./x/../y", "1", "react-jsx", "lf", ""]
    cases = []
    for _ in range(800):
        args = ["--init"]
        for _ in range(pick(range(5))):
            args.append("--" + pick(names))
            args += [pick(values) for _ in range(pick([0, 1, 1]))]
        files = {"tsconfig.json": "{}"} if pick(range(12)) == 0 else {}
        cases.append((args, files, {}, pick([None, None, 60, 100])))
    return beside_tsc(cases)


def config():
    spec = importlib.util.spec_from_file_location("config_compare", ROOT / "tests/config/compare.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.against_oracle = lambda cases: cases
    pick = random.Random(3).choice
    cases = []
    for case in module.configs()[:1500]:
        # Outside the project there's only what the test itself writes.
        files = {os.path.relpath(f["name"], "/project"): f["text"] for f in case["files"]}
        place = pick([[], ["-p", "."], ["-p", "tsconfig.json"], ["-p", "dir"], ["-p", "missing"], ["a.ts"], ["a.ts", "--ignoreConfig"]])
        cases.append((["--showConfig", *place, *case["args"], *pick([[], [], ["--pretty"], ["--quiet"]])], files, {}, pick([None, None, 80])))
    return beside_tsc(cases)


def locale():
    source = (ROOT / "src/config/locale.blood").read_text()
    tables = (ROOT / "src/config/locale_generated.blood").read_text()
    subtags = {name: words.split() for name, words in re.findall(r'priv const (\w+): str = "([^"]*)"', tables)}
    matched = [word for words in re.findall(r'languages: "([^"]*)"', source) for word in words.split()]
    special = [word for words in re.findall(r'^    \("[^"]*", "([^"]*)"', source, re.M) for word in words.split()]
    pick = random.Random(7).choice
    # Mathematical notation counts as a language's own script when no region follows, and `und-DE` as German: not ported.
    scripts = [s for s in subtags["LOCALE_SCRIPTS"] if s != "zmth"]
    tags = [*(t for t in subtags["LANGUAGES_2"] if t != "und"), *re.search(r'GRANDFATHERED_LOCALES: str = "([^"]*)"', source)[1].split()]
    for language in dict.fromkeys(matched):
        tags += [language, language.upper(), f"{language}-x-de", f"{language}-1901", f"{language}-u-co-pinyin", f"zh-{language}"]
        for pool in (special, subtags["LOCALE_REGIONS"], ["CN", "TW", "HK", "IR"]):
            tags += [f"{language}-{pick(pool)}" for _ in range(6)]
        for script in ["latn", "cyrl", "hans", "Hant", "arab", *(pick(scripts) for _ in range(4))]:
            tags += [f"{language}-{script}", f"{language}_{script}_{pick(subtags['LOCALE_REGIONS'])}"]
    cases = [(["--locale", tag, "--unknown"], {}, {}, None) for tag in dict.fromkeys(tags)]

    files = {
        "a.ts": 'import { b } from "./b";\nconst x: string = 1;\nlet y: { p: { q: number } } = { p: { q: "é" } };\nmissing(b);\n',
        "b.ts": 'export const b = "字";\nb();\n', "tsconfig.json": '{ "compilerOptions": { "strict": true, "noEmit": true } }',
    }
    commands = [
        ["--version"], ["--help"], ["--all"], ["-b", "--help"], ["--explainFiles", "--noLib"], ["--traceResolution"], ["--pretty"],
        ["--pretty", "a.ts", "--ignoreConfig"], ["a.ts"], ["-p", "missing"], ["--watch", "--listFilesOnly"], ["--showConfig"],
    ]
    for tag in ["cs", "de", "es", "fr", "it", "ja", "ko", "pl", "pt-br", "ru", "tr", "zh-cn", "zh-tw", "nl", "en"]:
        cases += [([*command, "--locale", tag], files, {}, width) for command in commands for width in (None, 60, 140)]
        cases += [(["--init", "--locale", tag], {}, {}, None)]
    return beside_tsc(cases)


def trace():
    files = {
        "a.ts": """import { Box, Tree } from "./b";
type Unwrap<T> = T extends Box<infer U> ? U : T;
type Mapped<T> = { readonly [K in keyof T]?: T[K] };
interface Variance<out T, in U> { get(): T; set(u: U): void }
export const x: Unwrap<Box<string>> = "a";
export const m: Mapped<{ a: 1; b: [number, string] }> = { a: 1 };
export function f<T extends object>(t: Tree<T>, c: Variance<string, number>) { const all = []; all.push(t); return all; }
const { p, ...rest } = { p: 1, q: "é", r: 10n };
export { rest };
let box: Box<string | number> = { value: "s" } as Box<string>;
export default class K<T> { static s = Symbol(); #q = 1; m(this: K<T>): `a${string}` { return "ab"; } }
""",
        "b.ts": "export interface Box<T> { value: T }\nexport interface Tree<T> { left?: Tree<T>; right?: Tree<T>; v: Box<T> }\n",
        "js.js": "/** @param {string} a */\nexport function j(a) { return a.length }\n",
        "tsconfig.json": '{ "compilerOptions": { "strict": true, "target": "es2022", "module": "esnext", "outDir": "out", "allowJs": true } }',
    }
    options = [
        [], ["--declaration", "--sourceMap"], ["--noEmit"], ["--skipLibCheck"], ["--incremental"], ["--checkJs"],
        ["--checkers", "2"], ["--noEmitOnError", "--noUnusedLocals"], ["--generateTrace", "a.ts"], ["--strict", "false"],
    ]
    cases = [(["--generateTrace", "trace", "--singleThreaded", *o], files, {}, None) for o in options]
    return beside_tsc([*cases, (["--generateTrace", "trace", "--checkers", "2"], files, {}, None)])


GROUPS = {"help": help, "init": init, "config": config, "locale": locale, "trace": trace}


def main():
    verbose = "-v" in sys.argv
    chosen = [a for a in sys.argv[1:] if a != "-v"] or list(GROUPS)
    failed = False
    for group in chosen:
        results, unanswered = GROUPS[group]()
        bad = [r for r in results if r[1] != r[2]]
        failed |= bool(bad)
        print(f"{group}: {len(results) - len(bad)} of {len(results)} match, {sum(unanswered.values())} without an answer")
        for reason, count in unanswered.most_common():
            print(f"  {count} x {reason}")
        for name, want, got in sorted(bad, key=lambda r: len(r[0]))[:20]:
            print(f"  differs: {name[:700]}")
            if verbose:
                for key in want:
                    if want[key] != got[key]:
                        print(f"    {key}\n      want {want[key]!r}\n      got  {got[key]!r}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
