#!/usr/bin/env python3
"""Fetches the pinned benchmark projects and records what tsc 7.1.2 reports for them.

  python3 -I benchmarks/corpora.py list
  python3 -I benchmarks/corpora.py fetch [project ...]    checkouts and dependencies, in ~/ref/corpora
  python3 -I benchmarks/corpora.py expect [project ...]   writes benchmarks/expected/<project>.json

`expect` also records the types and instantiations with four checkers, unless tsc gives other numbers from run to run.
Projects marked heavy (more memory than a small machine has) are skipped unless named.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPORA = Path(os.environ.get("TSB_CORPORA", Path.home() / "ref/corpora"))
TSC = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
FLAGS = ["--noEmit", "--incremental", "false", "--composite", "false", "--pretty", "false"]
# JavaScript, declarations and maps for both. `allowImportingTsExtensions` can't be on when writing JavaScript.
BUILD_FLAGS = ["--noEmit", "false", "--emitDeclarationOnly", "false", "--sourceMap", "true", "--declaration", "true",
               "--declarationMap", "true", "--allowImportingTsExtensions", "false", *FLAGS[1:]]
MODES = {"single": ["--singleThreaded"], "parallel": ["--checkers", "4"]}
PARALLEL_RUNS = 6

CATALOG = json.loads((HERE / "corpora.json").read_text())
SOURCES, PROJECTS, SOLUTION = CATALOG["sources"], CATALOG["projects"], CATALOG["solution"]


def project_config(name):
    """The project's tsconfig, relative to CORPORA; every compiler runs there, so printed paths match."""
    project = PROJECTS[name]
    directory = Path(project["source"]) / project.get("path", ".")
    return directory / ("tsconfig.tsb.json" if "tsconfig" in project else project.get("config", "tsconfig.json"))


def select(names):
    unknown = [n for n in names if n not in PROJECTS]
    if unknown:
        sys.exit(f"unknown project: {', '.join(unknown)} (known: {', '.join(PROJECTS)})")
    return names or [n for n, p in PROJECTS.items() if not p.get("heavy")]


def run(*command):
    # Runs from a neutral directory: checkouts are other people's files, so commands get them as arguments.
    subprocess.run([str(c) for c in command], check=True, cwd="/")


def fetch_source(name):
    spec, target = SOURCES[name], CORPORA / name
    identity = json.dumps(spec, sort_keys=True) + CATALOG["before"]
    if "fixture" in spec:
        files = sorted((HERE / "fixtures" / spec["fixture"]).iterdir())
        identity += "".join(f.name + f.read_text() for f in files)
    stamp = CORPORA / ".stamps" / name
    digest = hashlib.sha256(identity.encode()).hexdigest()
    if stamp.exists() and stamp.read_text() == digest:
        return False
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    if "fixture" in spec:
        for file in files:
            shutil.copy(file, target / file.name)
    else:
        git = ["git", "-C", target]
        run(*git, "init", "-q")
        run(*git, "remote", "add", "origin", spec["git"])
        partial = []
        if "sparse" in spec:
            run(*git, "sparse-checkout", "set", *spec["sparse"])
            partial = ["--filter=blob:none"]
        run(*git, "fetch", "-q", "--depth", "1", *partial, "origin", spec["commit"])
        run(*git, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
    if "npm" in spec:
        # Installed beside the checkout and moved in, so the project's own workspace settings don't apply.
        staging = CORPORA / ".staging" / name
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        (staging / "package.json").write_text(json.dumps({"private": True, "dependencies": spec["npm"]}))
        run("npm", "install", "--prefix", staging, "--before", CATALOG["before"],
            "--ignore-scripts", "--no-audit", "--no-fund", "--silent")
        shutil.move(staging / "node_modules", target / "node_modules")
    for command in spec.get("install", []):
        run(*(part.replace("{dir}", str(target)) for part in command))
    for path, text in spec.get("write", {}).items():
        (target / path).write_text(text)
    stamp.parent.mkdir(exist_ok=True)
    stamp.write_text(digest)
    return True


def fetch(names):
    for source in dict.fromkeys(PROJECTS[n]["source"] for n in names):
        print(f"{source}: {'fetched' if fetch_source(source) else 'up to date'}", flush=True)
    for name in names:
        if "tsconfig" in PROJECTS[name]:
            (CORPORA / project_config(name)).write_text(json.dumps(PROJECTS[name]["tsconfig"], indent=2) + "\n")


LOCATED = re.compile(r"^(.+?)\((\d+),(\d+)\): error TS(\d+): (.*)$")
GLOBAL = re.compile(r"^error TS(\d+): (.*)$")


def parse_diagnostics(output):
    """Sorted (file, line, column, code, message) rows; a message keeps its indented continuation lines."""
    rows = []
    for line in output.splitlines():
        if match := LOCATED.match(line):
            rows.append([match[1], int(match[2]), int(match[3]), int(match[4]), match[5]])
        elif match := GLOBAL.match(line):
            rows.append(["", 0, 0, int(match[1]), match[2]])
        elif rows and line.startswith("  "):
            rows[-1][4] += "\n" + line
    return sorted(rows)


STATISTIC = re.compile(r"^([A-Z][A-Za-z /()-]*?):\s+([\d.]+)(s|K)?$")


def parse_statistics(output):
    """The --extendedDiagnostics table: seconds for times, bytes for memory, plain counts otherwise."""
    result = {}
    for line in output.splitlines():
        if match := STATISTIC.match(line):
            value = float(match[2])
            result[match[1]] = value if match[3] == "s" else int(value * (1024 if match[3] == "K" else 1))
    return result


def expect(names):
    (HERE / "expected").mkdir(exist_ok=True)
    version = subprocess.run([TSC, "--version"], capture_output=True, text=True, check=True).stdout.split()[-1]
    for name in names:
        config = str(project_config(name))
        record = {"project": name, "about": PROJECTS[name]["about"], "source": SOURCES[PROJECTS[name]["source"]].get("version"),
                  "tsc": version, "arguments": ["-p", config, *FLAGS]}
        seen, counts = {}, set()
        for mode in ["single"] + ["parallel"] * PARALLEL_RUNS:
            done = subprocess.run([TSC, "-p", config, *FLAGS, *MODES[mode], "--extendedDiagnostics"],
                                  cwd=CORPORA, capture_output=True, text=True)
            rows, stats = parse_diagnostics(done.stdout), parse_statistics(done.stdout)
            seen.setdefault(mode, []).append(rows)
            if mode == "parallel":
                counts.add((stats.get("Types"), stats.get("Instantiations")))
            else:
                codes = {}
                for row in rows:
                    codes[f"TS{row[3]}"] = codes.get(f"TS{row[3]}", 0) + 1
                record |= {"exit_code": done.returncode, "errors": len(rows),
                           "codes": dict(sorted(codes.items(), key=lambda item: -item[1])),
                           **{key.lower(): stats.get(key) for key in ("Files", "Lines", "Symbols", "Types", "Instantiations")}}
                if done.stderr:
                    record["stderr"] = done.stderr[:2000]
        record["same_with_4_checkers"] = all(rows == seen["single"][0] for rows in seen["parallel"])
        if len(counts) == 1:
            types, instantiations = counts.pop()
            record["with_4_checkers"] = {"types": types, "instantiations": instantiations}
        rows = ",\n  ".join(json.dumps(row, ensure_ascii=False) for row in seen["single"][0])
        text = json.dumps(record, indent=1, ensure_ascii=False).removesuffix("\n}")
        (HERE / "expected" / f"{name}.json").write_text(f'{text},\n "diagnostics": [{rows and f"\n  {rows}\n "}]\n}}\n')
        print(f"{name}: exit {record['exit_code']}, {record['errors']} errors, {record['files']} files, "
              f"{record['types']} types; with 4 checkers {'the same' if record['same_with_4_checkers'] else 'other'} errors, "
              f"{record['with_4_checkers']['types'] if 'with_4_checkers' in record else 'a different number of'} types", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["list", "fetch", "expect"])
    parser.add_argument("projects", nargs="*")
    options = parser.parse_args()
    if options.action == "list":
        for name, project in PROJECTS.items():
            print(f"{name:16} {CORPORA / project_config(name)}\n{'':16} {project['about']}{' (heavy)' if project.get('heavy') else ''}")
        return
    names = select(options.projects)
    {"fetch": fetch, "expect": expect}[options.action](names)


if __name__ == "__main__":
    main()
