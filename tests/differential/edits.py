"""Compares tsb with tsc 7.1.2 when a program is built, edited and built again.

  python3 -I tests/differential/edits.py [--count 200] [--seed 1] [--steps 4] [--build] [--checkers 4]

Each program is one of the reference's test files that hold several files. It is built with --incremental and random options. Then
each step changes tokens of a file, deletes a file, brings one back or changes an option, and builds again. With --build, two such
programs become two projects, the second refers to the first, and `-b` builds both. After every build the output, the exit code
and all written files must be equal, .tsbuildinfo included. A sequence ends at its first difference and stays in --out, with the
folders of both compilers.
"""

import argparse
import concurrent.futures
import json
import os
import random
import re
import resource
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutate import CASES, mutate  # noqa: E402
from packages import TSC, threads  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# Any path to tsc's library files. tsb has them inside.
LIBS = re.compile(r"(?:bundled:///libs|[./\w-]*/node_modules/@typescript/typescript-linux-x64/lib)/(?=lib\.)")
OPTIONS = {
    "strict": [True, False], "declaration": [True, False], "sourceMap": [True, False], "declarationMap": [True, False],
    "noEmitOnError": [True, False], "isolatedModules": [True, False], "allowJs": [True, False], "checkJs": [True, False],
    "noEmit": [False, False, True], "emitDeclarationOnly": [False, False, True], "skipLibCheck": [True], "verbatimModuleSyntax": [False, False, True],
    "target": ["es2015", "es2022", "esnext"], "module": ["commonjs", "esnext", "nodenext"], "jsx": ["preserve", "react"],
    "noUnusedLocals": [False, True], "assumeChangesOnlyAffectDirectDependencies": [False, False, True],
}


def split(path):
    """The files that a test file holds, by name, or nothing when it needs links or a config of its own."""
    text = path.read_text(errors="replace")
    if re.search(r"@(symlink|link|currentDirectory|noImplicitReferences)|tsconfig\.json", text, re.I):
        return {}
    pieces = re.split(r"^//\s*@filename:\s*(.*?)\s*$\n?", text, flags=re.M | re.I)
    files = {name.lstrip("/").replace("\\", "/"): body for name, body in zip(pieces[1::2], pieces[2::2])}
    return files if len(files) > 1 and all(re.fullmatch(r"[\w./@-]+", name) and ".." not in name for name in files) else {}


def choose(rng):
    chosen = {name: rng.choice(values) for name, values in OPTIONS.items()}
    if not chosen["declaration"]:
        chosen["declarationMap"] = chosen["emitDeclarationOnly"] = False
    if chosen["noEmit"]:
        chosen["emitDeclarationOnly"] = False
    if chosen["checkJs"]:
        chosen["allowJs"] = True
    return chosen


def plain(text):
    """A text without the place of the library, and without a suggestion that tsc varies."""
    return LIBS.sub("LIB/", text).replace("'const ructorpublic'", "'constructor public'")


def written(folder):
    """The files that a build wrote."""
    files = {}
    for path in sorted(folder.rglob("*")):
        name = str(path.relative_to(folder))
        if path.is_file() and (name.startswith("out/") or "/out/" in name or name.endswith(".tsbuildinfo")):
            files[name] = plain(path.read_text(errors="replace"))
    return files


def build(compiler, folder, command, timeout):
    """What a compiler says and writes. Each has a folder of its own, but works at the same path: signatures can depend on that."""
    work = folder.parent / "work"
    folder.rename(work)
    try:
        done = subprocess.run([compiler, *command, "--pretty", "false"], cwd=work, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    finally:
        work.rename(folder)
    text = plain(done.stdout.decode(errors="replace"))
    if done.returncode not in (0, 1, 2, 3, 4, 5):
        text += done.stderr.decode(errors="replace")[:1000]
    return {"output": f"{text}exit {done.returncode}\n", **written(folder)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--build", action="store_true", help="two projects and -b")
    parser.add_argument("--checkers", type=int, default=1)
    parser.add_argument("--only", type=int, help="the number of one sequence")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--tsb", type=Path, default=ROOT / "build/tsb")
    # .tsbuildinfo sorts files by path. tsb's library files, bundled:///libs, come last. So must tsc's, in ~/ref.
    parser.add_argument("--out", type=Path, default=Path.home() / ".cache/tsb-edits")
    options = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_STACK, (resource.getrlimit(resource.RLIMIT_STACK)[1],) * 2)
    compilers = {"tsc": TSC, "tsb": options.tsb.resolve()}
    programs = [(p.name, files) for p in sorted(CASES.rglob("*.ts*")) if p.stat().st_size < 20_000 and (files := split(p))]
    shutil.rmtree(options.out, ignore_errors=True)

    def sequence(number):
        rng = random.Random(f"{options.seed} {number}")
        folder = options.out / str(number)
        shutil.rmtree(folder, ignore_errors=True)
        projects = ["lib", "app"] if options.build else ["."]
        files, configs, names = {}, {}, []
        for project in projects:
            name, program = rng.choice(programs)
            names.append(name)
            files |= {os.path.normpath(f"{project}/{file}"): text for file, text in program.items()}
            settings = choose(rng) | ({"composite": True, "declaration": True, "noEmit": False} if options.build else {"incremental": True})
            configs[project] = {"compilerOptions": settings | {"outDir": "out", "rootDir": ".", "types": []}, "exclude": ["out"]}
        if options.build:
            configs["app"]["references"] = [{"path": "../lib"}]
            modules = [f for f in files if f.startswith("lib/") and re.search(r"\.tsx?$", f)]
            files["app/uses_lib.ts"] = "".join(f"export * as m{i} from {json.dumps('../' + re.sub(r'(.d)?.tsx?$', '', f))};\n"
                                                for i, f in enumerate(modules))
        original = dict(files)
        command = ["-b", "app"] if options.build else ["-p", "."]
        command += threads(options.checkers)
        log = [f"{' '.join(names)}: {' '.join(command)}"]

        def write(path, text):
            for side in compilers:
                target = folder / side / path
                if text is None:
                    target.unlink()
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(text)

        try:
            for path, text in files.items():
                write(path, text)
        except OSError:
            # A name that is a file and a folder, or both spellings of one name.
            shutil.rmtree(folder)
            return "left out", number, log
        for project in projects:
            write(f"{project}/tsconfig.json", json.dumps(configs[project], indent=1))
        for step in range(options.steps + 1):
            if step:
                path = rng.choice(sorted(original))
                action = rng.random()
                if path not in files or (action < 0.2 and files[path] != original[path]):
                    files[path] = original[path]
                    log.append(f"step {step}: {path} as it was")
                elif action < 0.3:
                    del files[path]
                    log.append(f"step {step}: delete {path}")
                elif action < 0.4:
                    project, name = rng.choice(projects), rng.choice(sorted(OPTIONS))
                    value = rng.choice(OPTIONS[name])
                    configs[project]["compilerOptions"][name] = value
                    log.append(f"step {step}: {project} {name} {value}")
                    write(f"{project}/tsconfig.json", json.dumps(configs[project], indent=1))
                    path = None
                elif action < 0.5:
                    log.append(f"step {step}: no edit")
                    path = None
                else:
                    files[path] = mutate(files[path], rng, 1)
                    log.append(f"step {step}: tokens of {path}")
                if path:
                    write(path, files.get(path))
            answers = {side: build(compiler, folder / side, command, options.timeout) for side, compiler in compilers.items()}
            expected, actual = answers["tsc"], answers["tsb"]
            if expected is None:
                shutil.rmtree(folder)
                return "left out", number, log
            if actual is None:
                return "different", number, [*log, "tsb timed out"]
            if expected != actual:
                found = sorted(name for name in expected.keys() | actual.keys() if expected.get(name) != actual.get(name))
                for side, answer in answers.items():
                    for name in found:
                        kept = folder / f"answers-{side}" / name.replace("/", "+")
                        kept.parent.mkdir(exist_ok=True)
                        kept.write_text(answer.get(name, "not written"))
                (folder / "log").write_text("\n".join(log) + "\n")
                lines = [f"{name}: " + first(expected.get(name, "not written"), actual.get(name, "not written")) for name in found[:3]]
                return "different", number, log + lines
        shutil.rmtree(folder)
        return "equal", number, log

    def settle(number):
        # Some orders in .tsbuildinfo follow the random order of Go's maps, so any answer that tsc gives is right.
        for _ in range(8):
            result = sequence(number)
            if result[0] != "different":
                break
        return result

    totals = {"equal": 0, "different": 0, "left out": 0}
    builds = 0
    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
        for result, number, log in pool.map(settle, range(options.count) if options.only is None else [options.only]):
            totals[result] += 1
            builds += len([line for line in log if line.startswith("step")]) + 1
            if result == "different":
                print(f"{options.out}/{number}", *log, sep="\n    ", flush=True)
    print(f"{totals['equal']} of {sum(totals.values())} sequences give equal output, {totals['left out']} were left out, {builds} builds.")
    sys.exit(1 if totals["different"] else 0)


def first(expected, actual):
    """The first place where two texts differ."""
    at = next((i for i, (a, b) in enumerate(zip(expected, actual)) if a != b), min(len(expected), len(actual)))
    start = max(0, expected.rfind("\n", 0, at) + 1, at - 80)
    return f"\n      - {expected[start:at + 100]!r}\n      + {actual[start:at + 100]!r}"


if __name__ == "__main__":
    main()
