#!/usr/bin/env python3
"""Compares the tsb command with tsc: standard output, exit status and written files.

usage: python3 tests/cli/compare.py [-v] [GROUP ...]
  baselines   the commands of each of the reference's tsc and tsbuild baselines, and the edits between them, on a file system in
              memory
  help        --help, --all, --version and no arguments, in terminals of several widths and kinds, beside tsc itself
  init        --init with random options, beside tsc itself
  config      --showConfig and errors in random config files, on disk, beside tsc itself
Build the programs first: blood build --dev -o /tmp/tsb-cli (or set TSB), and
blood build tests/cli --dev -o /tmp/cli-run (or set CLI_RUN) for the baselines."""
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
BASELINES = Path.home() / "ref/ts/tsc/testdata/baselines/reference"
TESTS = Path.home() / "ref/ts/tsc/internal/execute/tsctests"
ORACLE = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
TSB = os.environ.get("TSB", "/tmp/tsb-cli")
CLI_RUN = os.environ.get("CLI_RUN", "/tmp/cli-run")
STATUS = ["Success", "DiagnosticsPresent_OutputsSkipped", "DiagnosticsPresent_OutputsGenerated", "InvalidProject_OutputsSkipped",
          "ProjectReferenceCycle_OutputsSkipped", "NotImplemented"]
VERSION = "7.1.2"
READABLE = ".tsbuildinfo.readable.baseline.txt"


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


# ---- the reference's baselines


def test_environments():
    """The variables and terminal of the tests that set them, which the baselines don't show."""
    text = "".join((TESTS / name).read_text() for name in ("tsc_test.go", "tscbuild_test.go"))
    found = {}
    for name, env, tty in re.findall(r'colorTest\("([^"]+)", map\[string\]string\{(.*?)\}, (true|false)\)', text):
        found[name] = (dict(re.findall(r'"(\w+)": "(\w*)"', env)), tty == "true")
    for name, body in re.findall(r'subScenario:\s*"([^"]+)",(.*?)\n\t\t\}', text, re.S):
        if env := re.search(r"env: map\[string\]string\{(.*?)\}", body, re.S):
            found[name] = (dict(re.findall(r'"(\w+)":\s*"(\w*)"', env[1])), True)
    return {name.replace(" ", "-"): value for name, value in found.items()}


def file_entries(text):
    """`//// [path] *new*` and the text that follows, for each file. A blank line follows the last one."""
    text = text.removesuffix("\n")
    parts = re.split(r"^//// \[([^\]\n]+)\] ?(.*)(?:\n|\Z)", text, flags=re.M)
    return [(parts[i], parts[i + 1].strip(), parts[i + 2].removesuffix("\n")) for i in range(1, len(parts), 3)]


def without_symbol_ids(text):
    return re.sub("(\ufffd@[^@]+@)[0-9]+", r"\1<symbolId>", text)


def fake_version(output):
    def padded(found):
        return f"{'Version FakeTSVersion':<{len(found[0])}}"

    output = re.sub(r"\d\d:\d\d:\d\d [AP]M", "HH:MM:SS AM", output)
    output = without_symbol_ids(re.sub(rf"Version {re.escape(VERSION)} {{2,}}", padded, output))
    return output.replace(f"Version {VERSION}", "Version FakeTSVersion").replace(f"'{VERSION}'", "'FakeTSVersion'")


def reword_lookups(output, is_build):
    """`TracerForBaselining`: a trace's first line about a file reads as if nothing had looked for it before, and later ones don't.
    With --build all of them do, because the reference's projects look in any order."""
    seen = set()

    def reworded(found):
        file = found[1] or found[3]
        exists = found[2] == "exists according to earlier cached lookups" or bool(found[3])
        if file in seen and not is_build:
            return f"File '{file}' {'exists' if exists else 'does not exist'} according to earlier cached lookups."
        seen.add(file)
        return f"Found 'package.json' at '{file}'." if exists else f"File '{file}' does not exist."

    return re.sub(r"^(?:File '([^'\n]*)' ((?:exists|does not exist) according to earlier cached lookups|does not exist)"
                  r"|Found 'package\.json' at '([^'\n]*)')\.$", reworded, output, flags=re.M)


def real_version(name, text):
    """The reference's tests replace the version in the .tsbuildinfo files that they write."""
    return text.replace('"FakeTSVersion"', f'"{VERSION}"', 1) if name.endswith(".tsbuildinfo") else text


def input_files(entries):
    files = []
    for name, state, content in entries:
        target = re.match(r"-> (.*?) \*new\*", state)
        if name.endswith(READABLE):
            continue
        files.append({"name": name, "text": "" if target else real_version(name, content), "target": target[1] if target else "",
                      "is_deleted": state == "*deleted*", "is_touched": state in ("*mTime changed*", "*rewrite with same content*")})
    return files


def program_state(text):
    """Splits off what follows the output and the files: which files of an incremental program were checked."""
    found = re.search(r"^[^\n]*::\nSemanticDiagnostics::\n|^SemanticDiagnostics::\n", text, re.M)
    return (text[: found.start()], text[found.start() :].rstrip("\n")) if found else (text, "")


def baseline_step(text):
    edits, command, status, after = re.fullmatch(
        r"(?:(.*?)\n)??tsc ([^\n]*)\nExitStatus:: (\w+)\nOutput::\n(.*)", text, re.S).groups()
    # What a build from nothing would have done otherwise.
    after, program = program_state(re.split(r"\n\nDiff:: ", after)[0])
    output = re.split(r"^//// \[", after, maxsplit=1, flags=re.M)[0]
    entries = file_entries(after)
    want = {
        "status": status, "output": output.rstrip("\n"),
        "files": {name: content for name, state, content in entries if state in ("*new*", "*modified*") and not name.endswith(READABLE)},
        "new time": [name for name, state, _ in entries if state.startswith(("*rewrite", "*mTime")) and not name.endswith(READABLE)],
        "deleted": [name for name, state, _ in entries if state == "*deleted*" and not name.endswith(READABLE)],
        "program": program,
    }
    return file_entries(edits or ""), command.split(" ") if command else [], entries, want


def baseline_case(item):
    path, environments = item
    text = path.read_bytes().decode()
    if "\ntsc " not in text:
        return "skipped", "no command"
    first, *later = re.split(r"\n\nEdit \[\d+\]:: [^\n]*\n", text)
    cwd, sensitive, first = re.match(r"currentDirectory::(.*?)\nuseCaseSensitiveFileNames::(\w+)\nInput::\n(.*)", first, re.S).groups()
    steps = [baseline_step(step) for step in [first, *later]]
    env, is_tty = environments.get(path.stem, ({}, True))
    # The lib files are in the file system from the start, and shown once they've been read.
    libs = input_files(e for _, _, entries, _ in steps for e in entries if e[1] == "*Lib*")
    case = {
        "cwd": cwd, "case_sensitive": sensitive == "true", "files": libs + input_files(steps[0][0]),
        "steps": [{"edits": input_files(edits) if i else [], "args": args} for i, (edits, args, _, _) in enumerate(steps)],
        "env": [{"name": n, "value": v} for n, v in env.items()], "is_tty": is_tty, "width": int(env.get("TS_TEST_TERMINAL_WIDTH", 0)),
        "lib_path": os.path.dirname(libs[0]["name"]) if libs else "/home/src/tslibs/TS/Lib",
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        f.write(json.dumps(case))
        f.flush()
        ran = subprocess.run([CLI_RUN, f.name], capture_output=True, text=True)
    is_build = any(re.fullmatch("--?b(uild)?", arg) for arg in steps[0][1])
    files = {f["name"]: f["text"] for f in case["files"] if not f["target"]}
    wants, haves = [], []
    reason = None
    for step, line in zip(case["steps"], ran.stdout.splitlines()):
        got = json.loads(line)
        if reason := stopped_at("", got["status"]):
            break
        for f in step["edits"]:
            if f["is_deleted"]:
                files = {n: c for n, c in files.items() if n != f["name"] and not n.startswith(f["name"] + "/")}
            elif not f["is_touched"]:
                files[f["name"]] = f["text"]
        output, program = program_state(got["output"])
        changed = {n: without_symbol_ids(c.replace(f'"version":"{VERSION}"', '"version":"FakeTSVersion"', 1) if n.endswith(".tsbuildinfo") else c)
                   for n, c in got["files"].items() if files.get(n) != c}
        haves.append({
            "status": STATUS[got["status"]], "output": reword_lookups(fake_version(output), is_build).rstrip("\n"), "files": changed,
            "new time": sorted(n for n in got["written"] if n not in changed), "deleted": sorted(files.keys() - got["files"].keys()),
            "program": program,
        })
        wants.append(steps[len(wants)][3])
        files = got["files"]
    if ran.returncode:
        reason = stopped_at(ran.stderr, 0) or "crash: " + ran.stderr.strip()[-200:]
    # What was answered before it stopped counts when it's wrong.
    if reason and wants == haves:
        return "unanswered", reason
    return "compared", (wants, haves)


def baselines():
    environments = test_environments()
    paths = sorted(path for folder in ("tsc", "tsbuild") for path in (BASELINES / folder).rglob("*.js"))
    results, unanswered = [], collections.Counter()
    for path, (kind, value) in zip(paths, in_parallel(baseline_case, [(p, environments) for p in paths])):
        if kind == "compared":
            results.append((str(path.relative_to(BASELINES)), *value))
        else:
            unanswered[value] += 1
    return results, unanswered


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


GROUPS = {"baselines": baselines, "help": help, "init": init, "config": config}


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
                steps = zip(want, got) if isinstance(want, list) else [(want, got)]
                for i, (want, got) in enumerate(steps):
                    for key in want:
                        if want[key] != got[key]:
                            print(f"    {key} of command {i}\n      want {want[key]!r}\n      got  {got[key]!r}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
