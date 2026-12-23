#!/usr/bin/env python3
"""Compares the tsb command with tsc: standard output, exit status and written files. `tsb-test --kind tsc,tsbuild` compares it with
the reference's baselines of whole command lines.

usage: python3 tests/cli/compare.py [-v] [GROUP ...]
  help        --help, --all, --version and no arguments, in terminals of several widths and kinds, beside tsc itself
  init        --init with random options, beside tsc itself
  config      --showConfig and errors in random config files, on disk, beside tsc itself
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
            written = {name: text for name, text in sorted(after.items()) if files.get(name) != text}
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


GROUPS = {"help": help, "init": init, "config": config}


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
