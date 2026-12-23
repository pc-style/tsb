"""Compares tsb with tsc 7.1.2 on the types of the npm packages in packages.txt.

  python3 -I tests/differential/packages.py --install          downloads the packages into --folder, without running their scripts
  python3 -I tests/differential/packages.py [--filter mui] [--modes nodenext] [--checkers 4] [--again]
  python3 -I tests/differential/packages.py --projects ~/DefinitelyTyped/types     checks each folder there that has a tsconfig.json
  python3 -I tests/differential/packages.py --projects tests/differential/cases --again
                                                               small cases of the differences found so far that no baseline covers

For each package, a file that imports each of its entry points is checked with --strict --skipLibCheck false, once for each of
--modes. Output and exit codes must be equal, and so must the numbers of files, types and instantiations: a
different number points at a bug even when the errors agree. Checks that differ keep both outputs in --out.

tsc runs once for each check; its answers stay in --out until --again. Times are wall times of one run on one thread, so take
those of checks that run beside others (--jobs) as a hint only.
"""

import argparse
import concurrent.futures
import json
import os
import re
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSC = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
LIST = Path(__file__).with_name("packages.txt")
MODES = {"nodenext": ["--module", "nodenext"], "bundler": ["--module", "esnext", "--moduleResolution", "bundler"]}
# No "Symbols": tsb makes fewer on purpose, see "Known differences from tsc" in PROGRESS.md.
COUNTS = ("Files", "Lines", "Identifiers", "Types", "Instantiations")
TIMED_OUT = "timed out\n"


def threads(checkers):
    """Options for this many checkers. None leaves it to the compiler, which takes 4."""
    return [] if checkers is None else ["--singleThreaded"] if checkers == 1 else ["--checkers", str(checkers)]


def read_list():
    """The date that dependencies of dependencies are resolved at, and the packages with their versions."""
    lines = [line.split() for line in LIST.read_text().splitlines() if line and not line.startswith("#")]
    return lines[0][1], dict(lines[1:])


def install(folder):
    before, packages = read_list()
    folder.mkdir(parents=True, exist_ok=True)
    # All at once, npm needs 6 GB for the publishing dates that --before asks about.
    for end in range(60, len(packages) + 60, 60):
        some = dict(list(packages.items())[:end])
        (folder / "package.json").write_text(json.dumps({"private": True, "dependencies": some}, indent=1))
        subprocess.run(["npm", "install", "--ignore-scripts", "--legacy-peer-deps", "--omit=optional", "--no-audit", "--no-fund",
                        f"--before={before}"], cwd=folder, check=True)


def entry_points(folder, package):
    """What the package lets others import, apart from patterns and files that aren't code."""
    manifest = json.loads((folder / "node_modules" / package / "package.json").read_text())
    exports = manifest.get("exports")
    if not isinstance(exports, dict) or not any(key.startswith(".") for key in exports):
        return [package]
    names = [key for key, target in exports.items() if target and "*" not in key and not re.search(r"\.(json|s?css|wasm|svg)$", key)]
    return [package + name[1:] for name in names if name.startswith(".")] or [package]


def run(compiler, folder, arguments, timeout):
    command = [compiler, "--pretty", "false", "--extendedDiagnostics", *arguments]
    start = time.monotonic()
    try:
        done = subprocess.run(command, cwd=folder, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"text": TIMED_OUT, "counts": {}, "seconds": timeout}
    seconds = time.monotonic() - start
    # tsb has the library files inside.
    text = done.stdout.decode(errors="replace").replace(os.path.relpath(TSC.parent, folder) + "/", "bundled:///libs/")
    at = re.search(r"^Files:\s", text, re.M)
    errors, numbers = (text[:at.start()], text[at.start():]) if at else (text, "")
    if done.returncode not in (0, 1, 2):
        errors += done.stderr.decode(errors="replace")[:4000]
    counts = {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)$", numbers, re.M) if k in COUNTS}
    return {"text": f"{errors}exit {done.returncode}\n", "counts": counts, "seconds": seconds}


def differences(expected, actual):
    """What differs between two answers of `run`, as lines to print. The last one has the counts."""
    out = []
    left, right = expected["text"].splitlines(), actual["text"].splitlines()
    if left != right:
        missing, extra = [x for x in left if x not in set(right)], [x for x in right if x not in set(left)]
        out.append(f"{len(missing)} lines missing, {len(extra)} extra" if missing or extra else "same lines in another order")
        out += [f"  - {line[:220]}" for line in missing[:3]] + [f"  + {line[:220]}" for line in extra[:3]]
    counts = [f"{k} {expected['counts'].get(k)} -> {actual['counts'].get(k)}" for k in COUNTS
              if expected["counts"].get(k) != actual["counts"].get(k)]
    return out + ([", ".join(counts)] if counts else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path.home() / "pkgs", help="where the packages are")
    parser.add_argument("--projects", type=Path, help="check the projects in this folder, with their own options")
    parser.add_argument("--filter", default="", help="only packages or projects with a name that matches")
    parser.add_argument("--modes", default=",".join(MODES))
    parser.add_argument("--checkers", type=int, default=1)
    parser.add_argument("--again", action="store_true", help="run tsc again as well")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--tsb", type=Path, default=ROOT / "build/tsb")
    parser.add_argument("--out", type=Path, default=Path("/tmp/packages"))
    options = parser.parse_args()
    if options.install:
        return install(options.folder)
    resource.setrlimit(resource.RLIMIT_STACK, (resource.getrlimit(resource.RLIMIT_STACK)[1],) * 2)
    options.out.mkdir(parents=True, exist_ok=True)

    def check(name, mode, folder, arguments):
        key = name.replace("/", "+") + (f".{mode}" if mode else "") + (f".{options.checkers}" if options.checkers != 1 else "")
        arguments = ["--noEmit", *threads(options.checkers), *arguments]
        saved = options.out / f"{key}.tsc.json"
        if options.again or not saved.exists():
            saved.write_text(json.dumps(run(TSC, folder, arguments, options.timeout)))
        expected = json.loads(saved.read_text())
        actual = run(options.tsb.resolve(), folder, arguments, options.timeout)
        found = differences(expected, actual)
        for end, side in (("expected", expected), ("actual", actual)):
            path = options.out / f"{key}.{end}"
            path.write_text(side["text"] + json.dumps(side["counts"]) + "\n") if found else path.unlink(missing_ok=True)
        return f"{name} {mode}".strip(), expected, actual, found

    def check_package(package, mode):
        entries = entry_points(options.folder, package)
        file = f"check_{package.replace('/', '+')}.ts"
        text = "".join(f"import * as m{i} from {json.dumps(e)};\n" for i, e in enumerate(entries)) + \
               f"export default {{ {', '.join(f'm{i}' for i in range(len(entries)))} }};\n"
        # The check of the other mode can be reading the file now, so it mustn't be empty for a moment.
        new = options.folder / f"{file}.{mode}"
        new.write_text(text)
        new.replace(options.folder / file)
        flags = ["--strict", "--skipLibCheck", "false", "--target", "esnext", "--types", "node", *MODES[mode]]
        return check(package, mode, options.folder, [*flags, file])

    if options.projects:
        folders = [p.parent for p in sorted(options.projects.expanduser().glob("*/tsconfig.json"))]
        work = [(check, p.name, "", p, ["-p", "."]) for p in folders if re.search(options.filter, p.name)]
    else:
        work = [(check_package, p, m) for p in read_list()[1] if re.search(options.filter, p) for m in options.modes.split(",")]
    same = errors = unknown = 0
    slow = []
    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
        for name, expected, actual, found in pool.map(lambda w: w[0](*w[1:]), work):
            if expected["text"] == TIMED_OUT:
                unknown += 1
                print(f"{name}: not compared, tsc timed out", flush=True)
                continue
            errors += len(re.findall(r"error TS\d+", expected["text"]))
            if actual["seconds"] > 2 * expected["seconds"]:
                slow.append((actual["seconds"] / expected["seconds"], name, expected["seconds"], actual["seconds"]))
            if not found:
                same += 1
                continue
            print(name, *found, sep="\n    ", flush=True)
    print(f"{same} of {len(work)} checks are equal, {unknown} weren't compared. tsc reported {errors} errors.")
    for ratio, name, a, b in sorted(slow, reverse=True):
        print(f"slow: {name}: tsc {a:.2f} s, tsb {b:.2f} s, {ratio:.1f}x")
    sys.exit(1 if same < len(work) else 0)


if __name__ == "__main__":
    main()
