#!/usr/bin/env python3
"""Compares tsb with tsc 7.1.2 and tsrs on the same projects with the same options.

  benchmarks/all.sh                                                         everything BENCHMARKS.md shows
  python3 -I benchmarks/run.py [project ...] [--scenario check] [--compilers tsc,tsrs,tsb] [--modes single,parallel]
                               [--runs 7] [--warmups 1] [--tsb build/tsb] [--build TEXT] [--no-save]
  python3 -I benchmarks/run.py --publish benchmarks/results/<file>.json    puts its tables into BENCHMARKS.md; later files
                                                                           of the same programs add projects

Scenarios:
  check        reports errors and writes nothing
  build        also writes JavaScript, declarations and maps for both
  incremental  --noEmit --incremental: a first run, one without edits, and one after each of two kinds of edit
  solution     the same four steps with -b on the TypeScript 5.9 solution, 13 projects

A speed ratio appears only when both compilers did the same work: the same errors at the same positions and, where files
are written, the same bytes in every file of every run. Timed runs are interleaved, and the order rotates each round.
Results go to benchmarks/results/ as JSON with every sample.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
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
# The project whose source tools/release.sh records its profile on. `--plain` times it with the README's plain build of tsb too,
# which has no profile, so that readers see what tools/release.sh adds there.
PROFILED = "typescript-5.9"
PLAIN = "tsb-plain"
PHASES = ["Config time", "Parse time", "Bind time", "Check time", "Emit time", "Total time"]
SCENARIOS = {"check": None, "build": ["zod", "trpc", "hono", "query-core", "typescript-5.9"],
             "incremental": ["zod", "trpc", "hono", "query-core", "typescript-5.9"], "solution": ["typescript-5.9"]}
# In memory, so that a disk doesn't decide the times. One name for every compiler, because source maps hold paths.
OUTPUT = Path("/dev/shm/tsb-output")


def output_of(scenario):
    return corpora.CORPORA / corpora.SOLUTION["output"] if scenario == "solution" else OUTPUT


def command(compiler, project, mode, scenario, extra=()):
    spec = COMPILERS[compiler]
    shared = [*corpora.MODES[mode], *spec.get("flags", []), *extra]
    if scenario == "solution":
        return [str(spec["binary"]), "-b", corpora.SOLUTION["config"], "--pretty", "false", *shared]
    flags = corpora.FLAGS
    if scenario == "build":
        flags = [*corpora.BUILD_FLAGS, *corpora.PROJECTS[project].get("build", []), "--outDir", str(OUTPUT)]
    if scenario == "incremental":
        flags = ["--noEmit", "--composite", "false", "--pretty", "false", "--incremental", "true",
                 "--tsBuildInfoFile", str(OUTPUT / "project.tsbuildinfo")]
    return [str(spec["binary"]), "-p", str(corpora.project_config(project)), *flags, *shared]


def hash_files(directory):
    """A hash per file. tsrs adds its own version to build info files; that one field is left out."""
    return {str(p.relative_to(directory)): hashlib.sha256(re.sub(rb'"tsrsVersion":"[^"]*",', b"", p.read_bytes())
                                                          if p.suffix == ".tsbuildinfo" else p.read_bytes()).hexdigest()
            for p in directory.rglob("*") if p.is_file()}


def clear(directory):
    shutil.rmtree(directory, ignore_errors=True)


def take_output():
    files = hash_files(OUTPUT)
    clear(OUTPUT)
    return files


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


def preflight(compiler, project, mode, scenario):
    done = execute(command(compiler, project, mode, scenario, ["--extendedDiagnostics"]), environment(compiler, mode))
    return {"output": take_output(), "exit_code": done["exit_code"], "diagnostics": corpora.parse_diagnostics(done["stdout"]),
            "statistics": corpora.parse_statistics(done["stdout"]), "stderr": done["stderr"][-2000:]}


def compare(reference, candidate, exact):
    """Why the candidate's work differs from the reference's; an empty list means the times are comparable. `exact` asks for equal
    types and instantiations, instead of nearly as many types."""
    reasons = []
    for name in ("Files", "Lines", "Types") + (("Instantiations",) if exact else ()):
        expected, actual = reference["statistics"].get(name), candidate["statistics"].get(name)
        if actual is None:
            reasons.append(f"doesn't report {name}")
        elif actual != expected and (exact or name != "Types" or actual < expected * MIN_TYPES):
            reasons.append(f"{name} {actual}, expected {expected}")
    return reasons + compare_results(reference, candidate)


def compare_results(reference, candidate):
    reasons = []
    if candidate["exit_code"] != reference["exit_code"]:
        reasons.append(f"exit code {candidate['exit_code']}, expected {reference['exit_code']}")
    places = [Counter(tuple(row[:4]) for row in side["diagnostics"]) for side in (reference, candidate)]
    missing, extra = (places[0] - places[1]).total(), (places[1] - places[0]).total()
    if missing or extra:
        reasons.append(f"{missing} errors missing, {extra} extra")
    return reasons + compare_files(reference["output"], candidate["output"])


def compare_files(expected, actual):
    if expected == actual:
        return []
    missing, extra = len(expected.keys() - actual.keys()), len(actual.keys() - expected.keys())
    different = sum(expected[name] != actual[name] for name in expected.keys() & actual.keys())
    return [f"files written: {missing} missing, {extra} extra, {different} different"]


# A compiler that skips checks can match on a project without errors. One that creates far fewer types did less work. tsb has to
# create exactly as many as tsc. tsrs leaves a few out nearly everywhere, and an equal count would drop the rows that it wins.
MIN_TYPES = 0.8


def summarize(samples):
    result = {}
    for key in ("wall", "cpu", "rss"):
        values = [s["user"] + s["sys"] if key == "cpu" else s[key] for s in samples]
        result[key] = {"median": statistics.median(values), "min": min(values), "max": max(values)}
    return result


def measure(project, mode, compilers, options):
    runs = min(options.runs, corpora.PROJECTS[project].get("runs", options.runs))
    take_output()
    checks = {c: preflight(c, project, mode, options.scenario) for c in compilers}
    reference = checks[compilers[0]]
    entry = {"project": project, "mode": mode, "files_written": len(reference["output"]), "compilers": {}}
    for compiler, check in checks.items():
        reasons = compare(reference, check, compiler in ("tsb", PLAIN)) if compiler != compilers[0] else []
        worded = 0 if reasons else sum(a[4] != b[4] for a, b in zip(reference["diagnostics"], check["diagnostics"]))
        entry["compilers"][compiler] = {
            "command": command(compiler, project, mode, options.scenario), "exit_code": check["exit_code"],
            "errors": len(check["diagnostics"]), "statistics": check["statistics"],
            "not_comparable": reasons, "messages_worded_differently": worded, "samples": [], "phase_samples": []}
        if reasons and check["stderr"]:
            entry["compilers"][compiler]["stderr"] = check["stderr"]
    # A compiler that crashed has no time worth taking.
    running = [c for c in compilers if checks[c]["exit_code"] in (0, 1, 2)]
    for kind, rounds in (("samples", options.warmups + runs), ("phase_samples", options.phase_runs)):
        for turn in range(rounds):
            shift = turn % len(running)
            for compiler in running[shift:] + running[:shift]:
                extra = ["--extendedDiagnostics"] if kind == "phase_samples" else []
                done = execute(command(compiler, project, mode, options.scenario, extra), environment(compiler, mode))
                target = entry["compilers"][compiler]
                if options.scenario == "build" and take_output() != checks[compiler]["output"]:
                    target["not_comparable"].append("wrote other files in a timed run")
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


# The edited file ends with these two lines from the start. Changing the first number leaves the file's declarations as
# they were; changing the second one changes them, for every file that imports this one.
EDIT = b"\nexport function tsbBenchmarkEdit(): number { return %d; }\nexport type TsbBenchmarkEdit = %d;\n"
STEPS = ["first run", "no edit", "edited body", "edited export"]


def measure_rebuilds(project, mode, compilers, options):
    """The four steps, each repeated. Every compiler continues from its own output, moved into place before it runs."""
    solution = options.scenario == "solution"
    name = corpora.SOLUTION["name"] if solution else project
    output = output_of(options.scenario)
    kept = {c: output.with_name(f"{output.name}.{c}") for c in compilers}
    source = corpora.CORPORA / (corpora.SOLUTION if solution else corpora.PROJECTS[project])["edit"]
    original, numbers, entries = source.read_bytes(), {"edited body": 0, "edited export": 0}, []
    try:
        clear(output)
        source.write_bytes(original + EDIT % tuple(numbers.values()))
        for step in STEPS:
            entry = {"project": name, "mode": mode, "step": step, "compilers": {
                c: {"command": command(c, project, mode, options.scenario), "not_comparable": [], "samples": []} for c in compilers}}
            entries.append(entry)
            for turn in range(options.warmups + options.runs):
                if step in numbers:
                    numbers[step] += 1
                    source.write_bytes(original + EDIT % tuple(numbers.values()))
                results = {}
                for compiler in compilers[turn % len(compilers):] + compilers[:turn % len(compilers)]:
                    if step == STEPS[0]:
                        clear(kept[compiler])
                    else:
                        kept[compiler].rename(output)
                    done = execute(entry["compilers"][compiler]["command"], environment(compiler, mode))
                    output.mkdir(exist_ok=True)  # a compiler that crashed may have written nothing
                    results[compiler] = {"exit_code": done["exit_code"], "output": hash_files(output),
                                         "diagnostics": corpora.parse_diagnostics(done["stdout"])}
                    output.rename(kept[compiler])
                    if turn >= options.warmups:
                        entry["compilers"][compiler]["samples"].append({key: done[key] for key in ("wall", "user", "sys", "rss")})
                for compiler in compilers[1:]:
                    reasons = entry["compilers"][compiler]["not_comparable"]
                    reasons += [r for r in compare_results(results[compilers[0]], results[compiler]) if r not in reasons]
            entry |= {"files_written": len(results[compilers[0]]["output"]), "errors": len(results[compilers[0]]["diagnostics"])}
            for data in entry["compilers"].values():
                data["summary"] = summarize(data["samples"])
    finally:
        source.write_bytes(original)
        for directory in (output, *kept.values()):
            clear(directory)
    return entries


def measure_startup(compilers, runs):
    """Seconds that `--version` takes: loading the program and nothing else."""
    samples = {c: [] for c in compilers}
    for turn in range(runs + 1):
        for compiler in compilers[turn % len(compilers):] + compilers[:turn % len(compilers)]:
            done = execute([str(COMPILERS[compiler]["binary"]), "--version"], environment(compiler, "single"))
            if turn:
                samples[compiler].append({key: done[key] for key in ("wall", "user", "sys", "rss")})
    return {c: {"samples": rows, "summary": summarize(rows)} for c, rows in samples.items()}


def machine():
    cpu = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
               if line.startswith("model name"))
    memory = int(Path("/proc/meminfo").read_text().split()[1]) * 1024
    return {"cpu": cpu, "logical_cpus": os.cpu_count(), "memory": memory, "kernel": platform.release(),
            "virtual": "hypervisor" in Path("/proc/cpuinfo").read_text()}


def describe(compiler, build):
    binary = Path(COMPILERS[compiler]["binary"])
    version = subprocess.run([binary, "--version"], capture_output=True, text=True).stdout.strip()
    result = {"version": version, "path": str(binary), "bytes": binary.stat().st_size,
              "library_bytes": sum(p.stat().st_size for p in binary.parent.glob("lib*.d.ts")),
              "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
    if compiler in ("tsb", PLAIN):
        result["build"] = "the plain build of README.md" if compiler == PLAIN else build
        git = ["git", "-C", str(HERE.parent)]
        result["commit"] = subprocess.run([*git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        result["modified"] = bool(subprocess.run([*git, "status", "--porcelain", "src"], capture_output=True, text=True).stdout)
    return result


def seconds(value):
    return f"{value * 1000:.0f} ms" if value < 1 else f"{value:.2f} s"


def mebibytes(value):
    return f"{value / 2**20:.0f} MiB" if value < 2**30 else f"{value / 2**30:.2f} GiB"


def half_range(value):
    return (value["max"] - value["min"]) / 2 / value["median"]


def spread(value):
    return f"±{half_range(value) * 100:.0f}%"


def judge(entries, reference, key="wall"):
    """Which projects tsb is ahead and behind on, in words, so that no table has to be searched for a loss. A lead of at most 5%, or
    one that is no larger than the ± of either side, is level."""
    lines = []
    ahead, level, behind = ("faster on" if key == "wall" else "less on"), "level on", ("slower on" if key == "wall" else "more on")
    for other in (c for c in entries[0]["compilers"] if c not in ("tsb", PLAIN)):
        groups = {ahead: [], level: [], behind: []}
        for entry in entries:
            base, tsb = entry["compilers"][reference], entry["compilers"].get("tsb", {})
            theirs = entry["compilers"].get(other, {})
            if any("summary" not in d or d["not_comparable"] for d in (base, tsb, theirs)):
                continue
            ratio = theirs["summary"][key]["median"] / tsb["summary"][key]["median"]
            margin = 1 + max(0.05, *(half_range(d["summary"][key]) for d in (tsb, theirs)))
            group = ahead if ratio > margin else behind if ratio < 1 / margin else level
            groups[group].append((ratio, label(entry)))
        words = []
        for name, rows in groups.items():
            if rows and name == level:
                words.append(f"{name} {', '.join(row[1] for row in rows)}")
            elif rows:
                low, high = (f(ratio if name == ahead else 1 / ratio for ratio, _ in rows) for f in (min, max))
                which = f"all {len(rows)}" if len(rows) == len(entries) else ", ".join(row[1] for row in rows)
                words.append(f"**{name}** {which} ({f'{low:.2f}x' if len(rows) == 1 else f'{low:.2f}x to {high:.2f}x'})")
        lines.append(f"- {'tsb' if key == 'wall' else 'Peak memory of tsb'} against {other}: {'; '.join(words) or 'nothing comparable'}.")
    if key != "wall":
        return lines
    gains = []
    for entry in entries:
        sides = [entry["compilers"].get(c, {}) for c in (PLAIN, "tsb")]
        if all("summary" in d and not d["not_comparable"] for d in sides):
            plain, profiled = (d["summary"]["wall"]["median"] for d in sides)
            gains.append(f"{plain / profiled:.2f}x on {label(entry)}")
    return lines + ([f"- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: {', '.join(gains)}."] if gains else [])


def label(entry):
    return f"{entry['project']} ({entry['step']})" if "step" in entry else entry["project"]


def render(result):
    """Markdown for BENCHMARKS.md, by section."""
    compilers, scenario = [c for c in result["compilers"] if c != PLAIN], result["scenario"]
    reference, computer, settings = compilers[0], result["machine"], result["settings"]
    names = {"single": "one thread (`--singleThreaded`)", "parallel": "four checkers (`--checkers 4`)"}
    tsb = result["compilers"].get("tsb", {})
    intro = [f"**{computer['logical_cpus']} logical CPUs**, {computer['cpu']}, {computer['memory'] / 2**30:.0f} GiB. tsb at "
             f"`{tsb.get('commit')}`, {result['started'][:16].replace('T', ' ')} UTC, medians of {settings['runs']} runs. "
             f"Build: {tsb.get('build', 'not recorded')}.", ""]

    def fewer(entry):
        runs = len(entry["compilers"][reference]["samples"])
        return "" if runs in (0, settings["runs"]) else f" ({runs} runs)"

    def table(title, entries, cell):
        rows = []
        for e in entries:
            rows.append(f"| {label(e)}{fewer(e)} | " + " | ".join(
                cell(e, e["compilers"][c]) if c in e["compilers"] else "not run" for c in compilers) + " |")
            if PLAIN in e["compilers"]:
                rows.append(f"| {label(e)}, plain build | " + " | ".join(
                    cell(e, e["compilers"][PLAIN]) if c == "tsb" else "" for c in compilers) + " |")
        return [f"{title[0].upper()}{title[1:]}:", "", "| | " + " | ".join(compilers) + " |",
                "| --- |" + " ---: |" * len(compilers), *rows, ""]

    def wall(entry, data):
        if "summary" not in data:
            return f"failed, exit {data['exit_code']}"
        value, base = data["summary"]["wall"], entry["compilers"][reference]
        text = f"{seconds(value['median'])} {spread(value)}"
        if data["not_comparable"] or base["not_comparable"]:
            return f"{text}, not comparable"
        return text if data is base else f"{text}, **{base['summary']['wall']['median'] / value['median']:.2f}x**"

    def phases(_, data):
        if "phases" not in data:
            return "failed"
        # tsb binds a file while it parses it, and so does tsrs with several threads.
        sums = [("Parse time", "Bind time"), ("Check time",)] + ([("Emit time",)] if scenario == "build" else [])
        return " + ".join(f"{sum(data['phases'].get(key, 0) for key in keys) * 1000:.0f}" for keys in sums)

    def both_modes(key, show):
        def cell(entry, _data, compiler):
            pair = {e["mode"]: e["compilers"].get(compiler, {}) for e in result["results"] if label(e) == label(entry)}
            return " / ".join(show(d["summary"][key]["median"]) if "summary" in (d := pair.get(mode, {})) else "-" for mode in names)
        return lambda entry, data: cell(entry, data, next(c for c, d in entry["compilers"].items() if d is data))

    main, notes = list(intro), []
    if "startup" in result:
        rows = [("`--version`", lambda c: f"{result['startup'][c]['summary']['wall']['median'] * 1000:.1f} ms"),
                ("Program", lambda c: f"{result['compilers'][c]['bytes'] / 1e6:.1f} MB"),
                ("Library files beside it", lambda c: f"{result['compilers'][c]['library_bytes'] / 1e6:.1f} MB")]
        main += ["Startup and size:", "", "| | " + " | ".join(compilers) + " |", "| --- |" + " ---: |" * len(compilers),
                 *(f"| {name} | " + " | ".join(cell(c) for c in compilers) + " |" for name, cell in rows), ""]
    for mode in dict.fromkeys(e["mode"] for e in result["results"]):
        entries = [e for e in result["results"] if e["mode"] == mode]
        main += table(f"wall time, {names[mode]}", entries, wall)
        if tsb:
            main += [*judge(entries, reference), *(judge(entries, reference, "rss") if scenario != "check" else []), ""]
        if scenario in ("check", "build"):
            main += table(f"milliseconds for parse and bind + check{' + emit' if scenario == 'build' else ''}, {names[mode]}", entries, phases)
        for entry in entries:
            for compiler, data in list(entry["compilers"].items())[1:]:
                if data["not_comparable"]:
                    notes.append(f"- {label(entry)}, {mode}, {compiler}: not comparable ({'; '.join(data['not_comparable'])}).")
                elif data.get("messages_worded_differently"):
                    notes.append(f"- {label(entry)}, {mode}, {compiler}: same errors, {data['messages_worded_differently']} worded differently.")
    sections = {scenario: main + notes + [""]}
    if scenario == "check":
        entries = list({label(e): e for e in reversed(result["results"])}.values())[::-1]
        verdicts = [line for mode in names if tsb and (rows := [e for e in result["results"] if e["mode"] == mode])
                    for line in (f"With {names[mode]}:", "", *judge(rows, reference, "rss"), "")]
        sections["memory"] = [*intro, *table("peak memory, one thread / four checkers", entries, both_modes("rss", mebibytes)), *verdicts,
                              *table("CPU time, one thread / four checkers", entries, both_modes("cpu", seconds))]
    return {name: "\n".join(lines).rstrip() + "\n" for name, lines in sections.items()}


def publish(paths):
    """Replaces the tables in BENCHMARKS.md with those of results files, so the two can't drift apart."""
    (result, *more), document = [json.loads(p.read_text()) for p in paths], HERE.parent / "BENCHMARKS.md"
    for other in more:
        if any(result["compilers"][c]["sha256"] != d["sha256"] for c, d in other["compilers"].items()):
            sys.exit("these results come from different programs")
        result["results"] += other["results"]
    text = document.read_text()
    for section, tables in render(result).items():
        slot = f"{section}, {'small' if result['machine']['logical_cpus'] < 8 else 'large'} machine"
        begin, end = f"<!-- begin {slot} -->\n", f"<!-- end {slot} -->"
        before, _, rest = text.partition(begin)
        _, found, after = rest.partition(end)
        if not found:
            sys.exit(f"BENCHMARKS.md has no {begin.strip()} section")
        names = " and ".join(f"`{p.resolve().relative_to(HERE.parent)}`" for p in paths)
        text = f"{before}{begin}\n{tables}\nFrom {names}.\n\n{end}{after}"
    document.write_text(text)


def install_tsrs():
    if not COMPILERS["tsrs"]["binary"].exists():
        TSRS.mkdir(parents=True, exist_ok=True)
        subprocess.run(["npm", "install", "--prefix", TSRS, "--ignore-scripts", "--no-audit", "--no-fund", "--silent",
                        f"tsrs@{TSRS_VERSION}"], check=True, cwd="/")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("projects", nargs="*", help="default: the scenario's projects; for check, all that aren't marked heavy")
    parser.add_argument("--compilers", default="tsc,tsrs,tsb", help=f"any of {', '.join(COMPILERS)}; tsc comes first")
    parser.add_argument("--modes", default="single,parallel")
    parser.add_argument("--runs", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--phase-runs", type=int, default=3)
    parser.add_argument("--startup-runs", type=int, default=20)
    parser.add_argument("--label", help="part of the results file's name, by default the scenario")
    parser.add_argument("--tsb", type=Path, help="the tsb binary, default build/tsb")
    parser.add_argument("--build", default="not recorded", help="how that binary was built, for the tables")
    parser.add_argument("--plain", type=Path, help=f"the plain build of the same commit, timed on {PROFILED} only")
    parser.add_argument("--scenario", choices=list(SCENARIOS), default="check")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--publish", type=Path, nargs="+", metavar="FILE")
    options = parser.parse_args()
    if options.publish:
        publish(options.publish)
        return
    if options.tsb:
        COMPILERS["tsb"]["binary"] = options.tsb.resolve()
    compilers = ["tsc"] + [c for c in options.compilers.split(",") if c != "tsc"]
    COMPILERS[PLAIN] = COMPILERS["tsb"] | {"binary": options.plain and options.plain.resolve()}
    install_tsrs()
    projects = corpora.select(options.projects or SCENARIOS[options.scenario] or [])
    started = datetime.datetime.now(datetime.timezone.utc)
    described = compilers + ([PLAIN] if options.plain and PROFILED in projects else [])
    result = {"started": started.isoformat(timespec="seconds"), "scenario": options.scenario, "machine": machine(),
              "settings": {"runs": options.runs, "warmups": options.warmups, "phase_runs": options.phase_runs,
                           "minimum_types_share": MIN_TYPES},
              "load_before": os.getloadavg(), "compilers": {c: describe(c, options.build) for c in described}, "results": []}
    if options.startup_runs and options.scenario == "check":
        result["startup"] = measure_startup(compilers, options.startup_runs)
    for project in projects:
        for mode in options.modes.split(","):
            rebuilds = options.scenario in ("incremental", "solution")
            timed = described if project == PROFILED else compilers
            entries = measure_rebuilds(project, mode, timed, options) if rebuilds else [measure(project, mode, timed, options)]
            result["results"] += entries
            for entry in entries:
                cells = [f"{c} {seconds(d['summary']['wall']['median']) if 'summary' in d else 'failed'}"
                         f"{' (not comparable)' if d['not_comparable'] else ''}" for c, d in entry["compilers"].items()]
                print(f"{label(entry)}, {mode}: {', '.join(cells)}", file=sys.stderr, flush=True)
    result["load_after"] = os.getloadavg()
    print("\n".join(render(result).values()), end="")
    if not options.no_save:
        path = HERE / "results" / f"{started:%Y%m%dT%H%MZ}-{options.label or options.scenario}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(result, indent=1) + "\n")
        print(f"\nSaved {path.relative_to(HERE.parent)}", file=sys.stderr)


if __name__ == "__main__":
    main()
