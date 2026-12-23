"""Runs the oracle and tsb's dump program on the files of a list, and prints where they differ. tests/ls/run.sh calls it.

usage: compare.py MODE LIST DIR     (DIR has the programs `oracle` and `dump`)
"""
import collections
import concurrent.futures
import os
import subprocess
import sys

mode, list_path, out = sys.argv[1:4]
paths = open(list_path).read().split()
jobs = os.cpu_count() or 4


def answers(program, files, scratch):
    """The lines of each file, and the files that crash the program, which goes on with the next file."""
    found, crashes, at = {}, {}, 0
    while at < len(files):
        with open(scratch, "w") as f:
            f.write("\n".join(files[at:]) + "\n")
        run = subprocess.run([program, mode, scratch], capture_output=True, text=True, errors="replace")
        names = []
        for part in ("\n" + run.stdout).split("\n== ")[1:]:
            name, _, body = part.partition("\n")
            names.append(name)
            found[name] = body.rstrip("\n").split("\n")
        if run.returncode == 0:
            break
        # The oracle names a file before it answers, and tsb after.
        crashed = names[-1] if os.path.basename(program) == "oracle" and names else files[at + len(names)]
        found.pop(crashed, None)
        crashes[crashed] = (run.stderr.strip().split("\n") or [""])[0][:160]
        at = files.index(crashed) + 1
    return found, crashes


def work(start):
    """How a few of the files compare: (path, "same", "different" or "crash", what to print) and the number of lines."""
    files, results, lines = paths[start:start + 100], [], 0
    expected, expected_crashes = answers(f"{out}/oracle", files, f"{out}/oracle.{start}")
    got, got_crashes = answers(f"{out}/dump", files, f"{out}/dump.{start}")
    os.remove(f"{out}/oracle.{start}"), os.remove(f"{out}/dump.{start}")
    for path in files:
        ours, theirs = got.get(path, []), expected.get(path, [])
        lines += len(theirs)
        # A panic of the reference in one answer says so in its line, and tsb stops at the first.
        reference_fails = path in expected_crashes or any("panic" in line for line in theirs)
        if path in got_crashes:
            results.append((path, "crash both" if reference_fails else "crash tsb", ["   " + got_crashes[path]]))
        elif path in expected_crashes:
            results.append((path, "crash the reference", ["   " + expected_crashes[path]]))
        elif ours == theirs:
            results.append((path, "are the same", []))
        else:
            shown = []
            for name, own, other in (("ref", theirs, set(ours)), ("tsb", ours, set(theirs))):
                shown += [f"   {name} {line[:200]}" for line in own if line not in other][:3]
            results.append((path, "differ", shown))
    return results, lines


counts, total, shown = collections.Counter(), 0, 0
with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
    for results, lines in pool.map(work, range(0, len(paths), 100)):
        total += lines
        for path, result, details in results:
            counts[result] += 1
            if result in ("differ", "crash tsb") and shown < 30:
                shown += 1
                print("--", path.split("testdata/")[-1], result, *details, sep="\n" if details else " ")
print(f"{mode}: of {len(paths)} files with {total} answers,", ", ".join(f"{n} {what}" for what, n in counts.most_common()))
sys.exit(1 if counts["differ"] or counts["crash tsb"] else 0)
