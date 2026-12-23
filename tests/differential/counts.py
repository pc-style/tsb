#!/usr/bin/env python3
"""Compares what tsb reports for the benchmark projects with what tsc reported: errors, types and instantiations, with one checker.

  python3 -I tests/differential/counts.py TSB [PROJECT ...]

A type that is missing or made twice shows up here long before it changes an error. tsc's side is in benchmarks/expected, and
`benchmarks/corpora.py fetch` gets the projects; one that isn't there is left out. Exits with 1 when something differs.
"""
import concurrent.futures
import json
import os
import resource
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
import corpora  # noqa: E402


def differences(tsb, name):
    expected = json.loads((corpora.HERE / "expected" / f"{name}.json").read_text())
    done = subprocess.run([tsb, *expected["arguments"], "--singleThreaded", "--extendedDiagnostics"],
                          cwd=corpora.CORPORA, capture_output=True, text=True, errors="replace")
    actual = {key.lower(): value for key, value in corpora.parse_statistics(done.stdout).items()} | {"exit_code": done.returncode}
    found = [f"{key} {actual.get(key)}, tsc {expected[key]}" for key in ("exit_code", "types", "instantiations")
             if actual.get(key) != expected[key]]
    if corpora.parse_diagnostics(done.stdout) != [list(row) for row in expected["diagnostics"]]:
        found.append("other errors")
    if done.stderr:
        found.append(done.stderr[:300])
    return found


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    tsb = str(Path(sys.argv[1]).resolve())
    resource.setrlimit(resource.RLIMIT_STACK, (resource.getrlimit(resource.RLIMIT_STACK)[1],) * 2)
    names = [name for name in corpora.select(sys.argv[2:]) if (corpora.CORPORA / corpora.project_config(name)).exists()]
    if not names:
        sys.exit("no project is here; run `python3 -I benchmarks/corpora.py fetch` first")
    # A project takes up to 1 GB.
    with concurrent.futures.ThreadPoolExecutor(max(1, min(4, os.cpu_count() // 4))) as pool:
        results = list(pool.map(lambda name: differences(tsb, name), names))
    for name, found in zip(names, results):
        if found:
            print(f"{name}: {'; '.join(found)}")
    print(f"{sum(not found for found in results)} of {len(names)} projects equal tsc's")
    sys.exit(any(results))


main()
