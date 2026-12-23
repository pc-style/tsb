"""Compares tsb with tsc 7.1.2 on the tsconfig.json files of 17 large repositories, at pinned commits.

  python3 -I tests/differential/repositories.py --install      clones them into --folder and installs their dependencies
  python3 -I tests/differential/repositories.py [NAME ...]     checks every config with --noEmit, or those of some repositories

No package's scripts run while installing. Errors, their order and exit codes must be equal; checks that differ keep both
outputs in --out. Both compilers use their default number of checkers.
"""

import argparse
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSC = Path.home() / "ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc"
REPOSITORIES = {
    "eslint": ("eslint/eslint", "44f76f0e43d10b77be4490a06cbd4632428d752c"),
    "excalidraw": ("excalidraw/excalidraw", "c2afe49b0c37eef1983e65fc6a4a15d873a1fd0c"),
    "mui": ("mui/material-ui", "d217bc12804529f21507ff2b24974f59ae123f18"),
    "nest": ("nestjs/nest", "985066a0118ab5c31a3a23161d8e61c8afc5d249"),
    "playwright": ("microsoft/playwright", "fc76d166768430e7303e7580ba1dfdf9b0fb06a0"),
    "prettier": ("prettier/prettier", "de63a37cbfc6ed3f87ab56848080846e0c28670c"),
    "prisma": ("prisma/prisma", "0ff0b97e377882cdd3419a7ae04c6426dd320aa3"),
    "redux": ("reduxjs/redux-toolkit", "e688790c508d40c8c4699787034440dec5b9a149"),
    "rxjs": ("ReactiveX/rxjs", "aa809af2ec0a51475253c9be17aeb42e1206215e"),
    "storybook": ("storybookjs/storybook", "e88b292591addd8abae338cfc92d2964cb7de116"),
    "svelte": ("sveltejs/svelte", "f5d22b3b5ca4bdfe007313e8af4d6db586afd8bd"),
    "tldraw": ("tldraw/tldraw", "4ef85f2787670b6eaaf5e4f94786dac1bac9bd93"),
    "typeorm": ("typeorm/typeorm", "a68efbacdfceca3f2b76ffcbdf7de7c1ab8b09a5"),
    "vite": ("vitejs/vite", "615bd3b3586c1f5fe4d7f32cda7837577e1735af"),
    "vscode": ("microsoft/vscode", "25119fd268a19c2bac50d914986572ce5d4aaa5d"),
    "vue": ("vuejs/core", "132459294e814399d3e9e9f8f0fb8cc5bd30a4e2"),
    "webpack": ("webpack/webpack", "a4027f66c9c4378c805361bd4ebd63fbaa93a295"),
}
# VS Code's other configs need its own build; `src` has nearly all of its code.
ONLY = {"vscode": ["src/tsconfig.json"]}
LEFT_OUT = ("fixture", "template", "playground", "e2e", "__tests")


def install(folder, name):
    repository, commit = REPOSITORIES[name]
    where = folder / name
    if not where.exists():
        where.mkdir(parents=True)
        for command in (["init", "-q"], ["remote", "add", "origin", f"https://github.com/{repository}"],
                        ["fetch", "-q", "--depth", "1", "origin", commit], ["checkout", "-q", "FETCH_HEAD"]):
            subprocess.run(["git", *command], cwd=where, check=True)
    if (where / "node_modules").exists():
        return
    if (where / "pnpm-lock.yaml").exists():
        command = ["pnpm", "--pm-on-fail=ignore", "install", "--frozen-lockfile", "--ignore-scripts"]
    elif (where / "yarn.lock").exists():
        command = ["npx", "-y", "yarn@1.22.22", "install", "--frozen-lockfile", "--ignore-scripts", "--ignore-engines"]
    else:
        command = ["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", "--legacy-peer-deps"]
    # A failed install only makes both compilers report missing modules.
    done = subprocess.run(command, cwd=where, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"{name}: installed" if done.returncode == 0 else f"{name}: {command[0]} ended with {done.returncode}", flush=True)


def configs(folder, name):
    if name in ONLY:
        return ONLY[name]
    files = subprocess.run(["git", "ls-files", "*tsconfig*.json"], cwd=folder / name, capture_output=True, text=True, check=True)
    return [f for f in files.stdout.split() if not any(word in f for word in LEFT_OUT)]


def run(compiler, folder, config, limit):
    command = [compiler, "-p", config, "--noEmit", "--incremental", "false", "--composite", "false", "--pretty", "false"]
    start = time.monotonic()
    try:
        done = subprocess.run(command, cwd=folder, capture_output=True, timeout=limit)
        return done.stdout + done.stderr + f"exit {done.returncode}\n".encode(), time.monotonic() - start
    except subprocess.TimeoutExpired:
        return f"no answer in {limit} s\n".encode(), limit


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="NAME", help=", ".join(REPOSITORIES))
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path.home() / "ref/big")
    parser.add_argument("--out", type=Path, default=Path("/tmp/tsb-repositories"))
    parser.add_argument("--tsb", type=Path, default=ROOT / "build/tsb")
    parser.add_argument("--limit", type=int, default=150, help="seconds for one run")
    a = parser.parse_args()
    names = a.names or list(REPOSITORIES)
    if unknown := [n for n in names if n not in REPOSITORIES]:
        parser.error(f"no repository named {', '.join(unknown)}")
    if a.install:
        for name in names:
            install(a.folder, name)
        return 0
    _, most = resource.getrlimit(resource.RLIMIT_STACK)
    resource.setrlimit(resource.RLIMIT_STACK, (most, most))
    a.out.mkdir(parents=True, exist_ok=True)
    checked = differ = errors = 0
    total = {"tsc": 0.0, "tsb": 0.0}
    for name in names:
        for config in configs(a.folder, name):
            expected, tsc_time = run(TSC, a.folder / name, config, a.limit)
            actual, tsb_time = run(a.tsb.resolve(), a.folder / name, config, a.limit)
            checked += 1
            errors += expected.count(b"error TS")
            total["tsc"] += tsc_time
            total["tsb"] += tsb_time
            if expected != actual:
                differ += 1
                case = a.out / f"{name}-{config.replace(os.sep, '_')}"
                case.with_suffix(".tsc").write_bytes(expected)
                case.with_suffix(".tsb").write_bytes(actual)
                print(f"{name}/{config}: differs, see {case}.tsc and .tsb", flush=True)
        print(f"{name}: done, {checked} configs so far", flush=True)
    print(f"{checked - differ} of {checked} configs give equal output, with {errors} errors. "
          f"All runs together: tsc {total['tsc']:.1f} s, tsb {total['tsb']:.1f} s")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
