#!/usr/bin/env python3
"""Compares tsb with tsc 7.1.2 and tsrs on the same projects with the same options.

  python3 -I benchmarks/run.py [project ...] [--compilers tsc,tsrs,tsb] [--modes single,parallel]
                               [--runs 7] [--warmups 1] [--label NAME] [--tsb build/tsb]
  python3 -I benchmarks/run.py --render benchmarks/results/<file>.json     prints an earlier run's tables
  python3 -I benchmarks/run.py --publish benchmarks/results/<file>.json    puts them into BENCHMARKS.md

Every compiler first reports its diagnostics and statistics once, untimed. A speed ratio appears only when both
compilers loaded the same files and reported the same errors at the same positions. Timed runs are interleaved, and the
order rotates each round. Results go to benchmarks/results/ as JSON with every sample.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import corpora  # noqa: E402

TSRS = Path.home() / "ref/tsrs-npm"
TSRS_VERSION = "7.1.0"
COMPILERS = {
    "tsc": {"binary": corpora.TSC},
    "tsrs": {"binary": TSRS / "node_modules/@tsrs/linux-x64-gnu/tsrs", "single_env": {"RAYON_NUM_THREADS": "1"}},
    "tsrs-fast": {"binary": TSRS / "node_modules/@tsrs/linux-x64-gnu/tsrs", "flags": ["--fast"],
                  "single_env": {"RAYON_NUM_THREADS": "1"}},
    "tsb": {"binary": HERE.parent / "build/tsb", "single_env": {"BLOOD_THREADS": "1"}},
}
PHASES = ["Config time", "Parse time", "Bind time", "Check time", "Total time"]


def command(compiler, project, mode, extra=()):
    spec = COMPILERS[compiler]
    return [str(spec["binary"]), "-p", str(corpora.project_config(project)), *corpora.FLAGS, *corpora.MODES[mode],
            *spec.get("flags", []), *extra]


def environment(compiler, mode):
    # A short fixed list, so a compiler setting exported in the caller's shell can't change a run.
    kept = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in os.environ}
    return kept | (COMPILERS[compiler].get("single_env", {}) if mode == "single" else {})


def execute(arguments, env, timeout=600):
    """One run: wall, user and system seconds, peak RSS in bytes, exit code and output.

    /usr/bin/time sits between Python and the compiler because a child's peak RSS starts at its parent's size.
    """
    with tempfile.TemporaryDirectory(dir="/dev/shm") as scratch:
        rss, out, err = (Path(scratch) / name for name in ("rss", "out", "err"))
        with open(out, "wb") as stdout, open(err, "wb") as stderr:
            start = time.perf_counter()
            process = subprocess.Popen(["/usr/bin/time", "-q", "-f", "%M", "-o", rss, *arguments],
                                       cwd=corpora.CORPORA, env=env, stdout=stdout, stderr=stderr, start_new_session=True)
            killer = threading.Timer(timeout, os.killpg, (process.pid, signal.SIGKILL))
            killer.start()
            _, status, usage = os.wait4(process.pid, 0)
            wall = time.perf_counter() - start
            killer.cancel()
        process.returncode = os.waitstatus_to_exitcode(status)
        return {"wall": wall, "user": usage.ru_utime, "sys": usage.ru_stime,
                "rss": int(rss.read_text() or 0) * 1024 if rss.exists() else 0, "exit_code": process.returncode,
                "stdout": out.read_text(errors="replace"), "stderr": err.read_text(errors="replace")}


def preflight(compiler, project, mode):
    done = execute(command(compiler, project, mode, ["--extendedDiagnostics"]), environment(compiler, mode))
    return {"exit_code": done["exit_code"], "diagnostics": corpora.parse_diagnostics(done["stdout"]),
            "statistics": corpora.parse_statistics(done["stdout"]), "stderr": done["stderr"][-2000:]}


def compare(reference, candidate):
    """Why the candidate's work differs from the reference's; an empty list means the times are comparable."""
    reasons = []
    if candidate["exit_code"] != reference["exit_code"]:
        reasons.append(f"exit code {candidate['exit_code']}, expected {reference['exit_code']}")
    for name, minimum in (("Files", 1), ("Lines", 1), ("Types", MIN_TYPES)):
        expected, actual = reference["statistics"].get(name), candidate["statistics"].get(name)
        if actual is None:
            reasons.append(f"doesn't report {name}")
        elif actual < expected * minimum or (minimum == 1 and actual != expected):
            reasons.append(f"{name} {actual}, expected {expected}")
    places = [Counter(tuple(row[:4]) for row in side["diagnostics"]) for side in (reference, candidate)]
    missing, extra = (places[0] - places[1]).total(), (places[1] - places[0]).total()
    if missing or extra:
        reasons.append(f"{missing} errors missing, {extra} extra")
    return reasons


# A compiler that skips checks can match on a project without errors. One that creates far fewer types did less work.
MIN_TYPES = 0.8


def summarize(samples):
    result = {}
    for key in ("wall", "cpu", "rss"):
        values = [s["user"] + s["sys"] if key == "cpu" else s[key] for s in samples]
        result[key] = {"median": statistics.median(values), "min": min(values), "max": max(values)}
    return result


def measure(project, mode, compilers, options):
    checks = {c: preflight(c, project, mode) for c in compilers}
    reference = checks[compilers[0]]
    entry = {"project": project, "mode": mode, "compilers": {}}
    for compiler, check in checks.items():
        reasons = compare(reference, check) if compiler != compilers[0] else []
        worded = 0 if reasons else sum(a[4] != b[4] for a, b in zip(reference["diagnostics"], check["diagnostics"]))
        entry["compilers"][compiler] = {
            "command": command(compiler, project, mode), "exit_code": check["exit_code"],
            "errors": len(check["diagnostics"]), "statistics": check["statistics"],
            "not_comparable": reasons, "messages_worded_differently": worded, "samples": [], "phase_samples": []}
        if reasons and check["stderr"]:
            entry["compilers"][compiler]["stderr"] = check["stderr"]
    # A compiler that crashed has no time worth taking.
    running = [c for c in compilers if checks[c]["exit_code"] in (0, 1, 2)]
    for kind, rounds in (("samples", options.warmups + options.runs), ("phase_samples", options.phase_runs)):
        for turn in range(rounds):
            shift = turn % len(running)
            for compiler in running[shift:] + running[:shift]:
                extra = ["--extendedDiagnostics"] if kind == "phase_samples" else []
                done = execute(command(compiler, project, mode, extra), environment(compiler, mode))
                target = entry["compilers"][compiler]
                if done["exit_code"] != target["exit_code"]:
                    target["not_comparable"].append(f"exit code changed to {done['exit_code']} in a timed run")
                if kind == "phase_samples":
                    times = corpora.parse_statistics(done["stdout"])
                    target[kind].append({key: times[key] for key in PHASES if key in times})
                elif turn >= options.warmups:
                    target[kind].append({key: done[key] for key in ("wall", "user", "sys", "rss")})
    for compiler in running:
        target = entry["compilers"][compiler]
        target["summary"] = summarize(target["samples"])
        target["phases"] = {key: statistics.median(sample[key] for sample in target["phase_samples"] if key in sample)
                            for key in PHASES if any(key in sample for sample in target["phase_samples"])}
    return entry


def machine():
    cpu = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
               if line.startswith("model name"))
    memory = int(Path("/proc/meminfo").read_text().split()[1]) * 1024
    return {"cpu": cpu, "logical_cpus": os.cpu_count(), "memory": memory, "kernel": platform.release(),
            "virtual": "hypervisor" in Path("/proc/cpuinfo").read_text()}


def describe(compiler):
    binary = Path(COMPILERS[compiler]["binary"])
    version = subprocess.run([binary, "--version"], capture_output=True, text=True).stdout.strip()
    result = {"version": version, "path": str(binary), "bytes": binary.stat().st_size,
              "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
    if compiler == "tsb":
        git = ["git", "-C", str(HERE.parent)]
        result["commit"] = subprocess.run([*git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        result["modified"] = bool(subprocess.run([*git, "status", "--porcelain", "src"], capture_output=True, text=True).stdout)
    return result


def seconds(value):
    return f"{value * 1000:.0f} ms" if value < 1 else f"{value:.2f} s"


def mebibytes(value):
    return f"{value / 2**20:.0f} MiB" if value < 2**30 else f"{value / 2**30:.2f} GiB"


def spread(value):
    return f"±{(value['max'] - value['min']) / 2 / value['median'] * 100:.0f}%"


def render(result):
    """Two Markdown tables per mode, then the reasons for every row without a ratio."""
    lines, compilers = [], list(result["compilers"])
    reference, others = compilers[0], compilers[1:]
    for mode in dict.fromkeys(entry["mode"] for entry in result["results"]):
        entries = [e for e in result["results"] if e["mode"] == mode]
        name = {"single": "One thread (`--singleThreaded`)", "parallel": "Four checkers (`--checkers 4`)"}[mode]

        def table(title, columns, cell):
            rows = [f"| {e['project']} | " + " | ".join(cell(e, e["compilers"][c]) for c in columns) + " |" for e in entries]
            return [f"**{name}: {title}**", "", "| Project | " + " | ".join(columns) + " |",
                    "| --- |" + " ---: |" * len(columns), *rows, ""]

        def wall(entry, data):
            if "summary" not in data:
                return f"failed, exit {data['exit_code']}"
            value, base = data["summary"]["wall"], entry["compilers"][reference]
            text = f"{seconds(value['median'])} {spread(value)}"
            if data["not_comparable"]:
                return f"{text}, not comparable"
            return text if data is base else f"{text}, **{base['summary']['wall']['median'] / value['median']:.1f}x**"

        def resources(entry, data):
            if "summary" not in data:
                return "failed"
            return f"{seconds(data['summary']['cpu']['median'])}, {mebibytes(data['summary']['rss']['median'])}"

        lines += table("wall time", compilers, wall) + table("CPU time and peak memory", compilers, resources)
        notes = []
        for entry in entries:
            for compiler in others:
                data = entry["compilers"][compiler]
                if data["not_comparable"]:
                    notes.append(f"- {entry['project']}, {compiler}: not comparable ({'; '.join(data['not_comparable'])}).")
                elif data["messages_worded_differently"]:
                    notes.append(f"- {entry['project']}, {compiler}: same errors, {data['messages_worded_differently']} worded differently.")
        lines += notes + [""] if notes else []
    return "\n".join(lines).rstrip() + "\n"


def publish(path):
    """Replaces the tables in BENCHMARKS.md with those of one results file, so the two can't drift apart."""
    result, document = json.loads(path.read_text()), HERE.parent / "BENCHMARKS.md"
    begin, end = f"<!-- begin {result['label']} -->\n", f"<!-- end {result['label']} -->"
    before, _, rest = document.read_text().partition(begin)
    _, found, after = rest.partition(end)
    if not found:
        sys.exit(f"BENCHMARKS.md has no {begin.strip()} section")
    document.write_text(before + begin + f"\nFrom `{path.resolve().relative_to(HERE.parent)}`.\n\n" + render(result) + "\n" + end + after)


def install_tsrs():
    if not COMPILERS["tsrs"]["binary"].exists():
        TSRS.mkdir(parents=True, exist_ok=True)
        subprocess.run(["npm", "install", "--prefix", TSRS, "--ignore-scripts", "--no-audit", "--no-fund", "--silent",
                        f"tsrs@{TSRS_VERSION}"], check=True, cwd="/")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("projects", nargs="*", help="default: every project that isn't marked heavy")
    parser.add_argument("--compilers", default="tsc,tsrs,tsb", help=f"any of {', '.join(COMPILERS)}; tsc comes first")
    parser.add_argument("--modes", default="single,parallel")
    parser.add_argument("--runs", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--phase-runs", type=int, default=3)
    parser.add_argument("--label", default="run")
    parser.add_argument("--tsb", type=Path, help="the tsb binary, default build/tsb")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--render", type=Path, metavar="FILE")
    parser.add_argument("--publish", type=Path, metavar="FILE")
    options = parser.parse_args()
    if options.publish:
        publish(options.publish)
        return
    if options.render:
        print(render(json.loads(options.render.read_text())), end="")
        return
    if options.tsb:
        COMPILERS["tsb"]["binary"] = options.tsb.resolve()
    compilers = ["tsc"] + [c for c in options.compilers.split(",") if c != "tsc"]
    install_tsrs()
    projects = corpora.select(options.projects)
    started = datetime.datetime.now(datetime.timezone.utc)
    result = {"started": started.isoformat(timespec="seconds"), "label": options.label, "machine": machine(),
              "settings": {"runs": options.runs, "warmups": options.warmups, "phase_runs": options.phase_runs,
                           "minimum_types_share": MIN_TYPES},
              "load_before": os.getloadavg(), "compilers": {c: describe(c) for c in compilers}, "results": []}
    for project in projects:
        for mode in options.modes.split(","):
            entry = measure(project, mode, compilers, options)
            result["results"].append(entry)
            cells = [f"{c} {seconds(d['summary']['wall']['median']) if 'summary' in d else 'failed'}"
                     f"{' (not comparable)' if d['not_comparable'] else ''}" for c, d in entry["compilers"].items()]
            print(f"{project}, {mode}: {', '.join(cells)}", file=sys.stderr, flush=True)
    result["load_after"] = os.getloadavg()
    print(render(result), end="")
    if not options.no_save:
        path = HERE / "results" / f"{started:%Y%m%dT%H%MZ}-{options.label}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(result, indent=1) + "\n")
        print(f"\nSaved {path.relative_to(HERE.parent)}", file=sys.stderr)


if __name__ == "__main__":
    main()
