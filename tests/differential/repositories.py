"""Compares tsb with tsc 7.1.2 on the tsconfig.json files of 17 large repositories, at pinned commits.

  python3 -I tests/differential/repositories.py --install      clones them into --folder and installs their dependencies
  python3 -I tests/differential/repositories.py [NAME ...] [--checkers 1] [--again]
                                                               checks every config with --noEmit, or those of some repositories

No package's scripts run while installing. Errors, their order and exit codes must be equal, and so must the numbers of files, types
and instantiations. After errors, a check that differs in the numbers alone is listed but isn't counted as different. Neither is a
config without files or with syntax errors, for which tsb makes no types at all. Checks that differ keep both outputs in --out. tsc runs once for each check; its answers stay in --out until --again.
"""

import argparse
import json
import os
import resource
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from packages import TIMED_OUT, TSC, differences, run, threads  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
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
    # Such as pnpm@10.27.0+sha512.72d6. Other versions refuse the lock file, or the repository refuses them.
    manager = json.loads((where / "package.json").read_text()).get("packageManager", "").split("+")[0]
    if (where / "pnpm-lock.yaml").exists():
        command = ["npx", "-y", manager or "pnpm", "install", "--frozen-lockfile", "--ignore-scripts"]
    elif (where / ".yarnrc.yml").exists():
        command = ["npx", "-y", manager.replace("yarn@", "@yarnpkg/cli-dist@"), "install", "--immutable", "--mode=skip-build"]
    elif (where / "yarn.lock").exists():
        command = ["npx", "-y", "yarn@1.22.22", "install", "--frozen-lockfile", "--ignore-scripts", "--ignore-engines"]
    else:
        command = ["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", "--legacy-peer-deps"]
    # A failed install only makes both compilers report missing modules.
    done = subprocess.run(command, cwd=where, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"{name}: installed" if done.returncode == 0 else f"{name}: {command[2]} ended with {done.returncode}", flush=True)


def configs(folder, name):
    if name in ONLY:
        return ONLY[name]
    files = subprocess.run(["git", "ls-files", "*tsconfig*.json"], cwd=folder / name, capture_output=True, text=True, check=True)
    return [f for f in files.stdout.split() if not any(word in f for word in LEFT_OUT)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="NAME", help=", ".join(REPOSITORIES))
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path.home() / "ref/big")
    parser.add_argument("--out", type=Path, default=Path("/tmp/tsb-repositories"))
    parser.add_argument("--tsb", type=Path, default=ROOT / "build/tsb")
    parser.add_argument("--limit", type=int, default=150, help="seconds for one run")
    parser.add_argument("--checkers", type=int, help="default: what the compilers choose, 4")
    parser.add_argument("--again", action="store_true", help="run tsc again as well")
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
    checked = differ = errors = other_counts = unknown = 0
    total = {"tsc": 0.0, "tsb": 0.0}
    for name in names:
        for config in configs(a.folder, name):
            case = a.out / f"{name}-{config.replace(os.sep, '_')}.{a.checkers or 'default'}"
            arguments = ["-p", config, "--noEmit", "--incremental", "false", "--composite", "false", *threads(a.checkers)]
            saved = Path(f"{case}.tsc.json")
            if a.again or not saved.exists():
                saved.write_text(json.dumps(run(TSC, a.folder / name, arguments, a.limit)))
            expected = json.loads(saved.read_text())
            if expected["text"] == TIMED_OUT:
                unknown += 1
                print(f"{name}/{config}: not compared, tsc timed out", flush=True)
                continue
            actual = run(a.tsb.resolve(), a.folder / name, arguments, a.limit)
            checked += 1
            errors += expected["text"].count("error TS")
            total["tsc"] += expected["seconds"]
            total["tsb"] += actual["seconds"]
            found = differences(expected, actual)
            if not found:
                continue
            for end, side in (("tsc", expected), ("tsb", actual)):
                Path(f"{case}.{end}").write_text(side["text"] + json.dumps(side["counts"]) + "\n")
            if expected["text"] == actual["text"] and ("error TS" in expected["text"] or actual["counts"].get("Types") == 0):
                other_counts += 1
                print(f"{name}/{config}: equal output, other numbers: {found[-1]}", flush=True)
                continue
            differ += 1
            print(f"{name}/{config}: differs, see {case}.tsc and .tsb", *found, sep="\n    ", flush=True)
        print(f"{name}: done, {checked} configs so far", flush=True)
    print(f"{checked - differ} of {checked} configs give equal output, with {errors} errors. {other_counts} of them have other "
          f"numbers. {unknown} more weren't compared. All runs together: tsc {total['tsc']:.1f} s, tsb {total['tsb']:.1f} s")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
