#!/usr/bin/env python3
"""Times one compiler stage at a time against the reference's own code for it, on one thread.

  python3 -I benchmarks/micro.py [stage ...] [--sets code,declarations,tsx] [--processes 5] [--rounds 10] [--label NAME]

Both programs read the same files into memory first, then repeat the stage. Each process gives its best round, which
leaves out page faults and garbage collection of the first ones; the table shows the median over the processes, which
run alternately. No ratio is printed unless both sides produced the same results (count and checksum).

Needs the corpora (corpora.py fetch) and Go in ~/ref/go, which tools/parse_oracle/build.sh installs.
"""
import argparse
import datetime
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import corpora  # noqa: E402
import run  # noqa: E402

BUILD = Path.home() / "ref/bench"
REFERENCE = Path.home() / "ref/ts/tsc"
STAGES = ["lex", "parse"]
SETS = {
    "code": [(corpora.CORPORA / "typescript-5.9/src/compiler", "*.ts")],
    "declarations": [(REFERENCE / "internal/bundled/libs", "*.d.ts"),
                     (corpora.CORPORA / "types-node/node_modules/@types/node", "*.d.ts"),
                     (corpora.CORPORA / "types-react/node_modules/@types/react", "*.d.ts")],
    "tsx": [(corpora.CORPORA / "query/packages", "*.tsx"), (corpora.CORPORA / "trpc", "*.tsx")],
}


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    go = Path.home() / "ref/go/bin/go"
    if not go.exists():
        sys.exit("micro.py: no Go in ~/ref/go; tools/parse_oracle/build.sh installs it")
    # The overlay places the program inside the reference's module, whose packages are internal.
    overlay = BUILD / "overlay.json"
    overlay.write_text(json.dumps({"Replace": {str(REFERENCE / "cmd/stages/main.go"): str(HERE / "micro/reference/main.go")}}))
    subprocess.run([go, "build", "-overlay", overlay, "-o", BUILD / "stages-reference", "./cmd/stages"], cwd=REFERENCE,
                   env=os.environ | {"GOTOOLCHAIN": "local"}, check=True)
    subprocess.run(["blood", "build", "--release", "stages.main", "-o", BUILD / "stages-tsb"], cwd=HERE.parent, check=True)
    return {"reference": BUILD / "stages-reference", "tsb": BUILD / "stages-tsb"}


def write_list(name):
    paths = sorted(str(p) for root, pattern in SETS[name] for p in root.rglob(pattern)
                   if "node_modules" not in p.relative_to(root).parts)
    if not paths:
        sys.exit(f"micro.py: no files for {name}; run corpora.py fetch")
    target = BUILD / f"{name}.list"
    target.write_text("\n".join(paths) + "\n")
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stages", nargs="*", default=STAGES)
    parser.add_argument("--sets", default=",".join(SETS))
    parser.add_argument("--processes", type=int, default=5)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--label", default="micro")
    options = parser.parse_args()
    programs = build()
    entries = []
    print("| Stage | Files | tsb | reference | tsb faster by | tsb allocations |\n|---|---|---:|---:|---:|---:|")
    for stage in options.stages:
        for name in options.sets.split(","):
            files = write_list(name)
            samples = {side: [] for side in programs}
            for turn in range(options.processes):
                for side in list(programs)[:: 1 if turn % 2 else -1]:
                    done = subprocess.run([programs[side], stage, files, str(options.rounds)], stdout=subprocess.PIPE,
                                          check=True, env={"PATH": os.environ["PATH"], "GOMAXPROCS": "1"})
                    samples[side].append(json.loads(done.stdout))
            entry = {"stage": stage, "set": name, "samples": samples}
            entries.append(entry)
            first = {side: s[0] for side, s in samples.items()}
            speed = {side: statistics.median(r["bytes"] / min(r["rounds_ns"]) * 1e3 for r in s) for side, s in samples.items()}
            same = all(first["tsb"][k] == first["reference"][k] for k in ("files", "bytes", "count", "checksum"))
            entry["megabytes_per_second"], entry["same_results"] = speed, same
            ratio = f"{speed['tsb'] / speed['reference']:.2f}x" if same else "not comparable"
            print(f"| {stage} | {name}: {first['tsb']['files']}, {first['tsb']['bytes'] / 1e6:.1f} MB | {speed['tsb']:.0f} MB/s "
                  f"| {speed['reference']:.0f} MB/s | {ratio} | {first['tsb']['allocs']} |", flush=True)
    report = {"label": options.label, "options": vars(options), "machine": run.machine(), "entries": entries}
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = HERE / "results" / f"{stamp}-{options.label}.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report, indent=1) + "\n")
    print(target.relative_to(HERE.parent), file=sys.stderr)


if __name__ == "__main__":
    main()
