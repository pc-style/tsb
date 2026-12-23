#!/usr/bin/env python3
"""Compares src/config with the reference and prints the match rate of each group.

usage: python3 tests/config/compare.py [-v] [GROUP ...]
  tsoptions   the reference's command-line baselines
  config      the reference's tsconfig.json baselines
  commands    random command lines, against the reference's own code
  configs     random config files that extend each other, against the reference's own code
  globs       random file trees with random include and exclude patterns, against the reference's own code
Build the programs first: blood build tests/config --dev -o /tmp/config-dump (or set CONFIG_DUMP), and
tests/config/oracle/build.sh for the groups that run the reference."""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINES = Path.home() / "ref/ts/tsc/testdata/baselines/reference"
DUMP = os.environ.get("CONFIG_DUMP", "/tmp/config-dump")
ORACLE = Path.home() / "ref/config-oracle"
DEFAULTS = {
    "kind": "command", "cwd": "/project", "case_sensitive": True, "files": [], "args": [], "config": "",
    "extensions": [], "includes": [], "excludes": [], "depth": 0,
}


def dump(cases, program=DUMP):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
        for case in cases:
            case = DEFAULTS | case
            case["files"] = [{"text": "", "target": ""} | file for file in case["files"]]
            f.write(json.dumps(case) + "\n")
        f.flush()
        out = subprocess.run([program, f.name], capture_output=True, text=True)
    lines = out.stdout.splitlines()
    if out.returncode or len(lines) != len(cases):
        sys.exit(f"{program} failed after {len(lines)} of {len(cases)} cases:\n{out.stderr[-2000:]}")
    return [json.loads(line) for line in lines]


def tsoptions():
    """Command lines: each baseline has its arguments, options, files and errors."""
    cases, expected, skipped = [], [], []
    for path in sorted((BASELINES / "tsoptions/commandLineParsing").rglob("*.js")):
        name = f"{path.parent.name}/{path.name}"
        sections = dict(re.findall(r"(\w+)::\n(.*?)(?:\n\n(?=\w+::\n)|\Z)", path.read_text(), re.S))
        args = json.loads(sections["Args"])
        if "--optionName" in args:
            # The reference's test adds an option of this name to the table.
            skipped.append(name)
            continue
        if path.parent.name == "parseBuildOptions":
            cases.append({"kind": "build", "args": args})
            want = {
                "buildOptions": json.loads(sections["buildOptions"]),
                "compilerOptions": json.loads(sections["compilerOptions"]),
                "projects": sections["Projects"].strip("\n"),
            }
        else:
            cases.append({"kind": "command", "args": args})
            names = sections["FileNames"].strip("\n")
            want = {"raw": json.loads(sections["CompilerOptions"]), "spelledFileNames": names}
        expected.append((name, want | {"errors": sections["Errors"]}))
    for path in sorted((BASELINES / "tsoptions/removedWatchOptions").glob("*.js")):
        args = ["--watch", "--" + path.stem]
        tsc, build = path.read_text().splitlines(keepends=True)
        cases += [{"kind": "command", "args": args}, {"kind": "build", "args": args}]
        expected += [(f"{path.name} (tsc)", {"errors": tsc}), (f"{path.name} (build)", {"errors": build})]
    results = []
    for (name, want), got in zip(expected, dump(cases)):
        for key in ("spelledFileNames", "projects"):
            if key in got:
                got[key] = ",".join(got[key])
        results.append((name, want, {key: got[key] for key in want}))
    return results, skipped


def config():
    """Config files: each baseline has one or more file trees with a config file, and what was read from it."""
    cases, expected, skipped = [], [], []
    for path in sorted((BASELINES / "config").rglob("*.js")):
        # The reference's test writes one newline after the errors, and another between two inputs.
        name, text = str(path.relative_to(BASELINES / "config")), path.read_bytes().decode().removesuffix("\n")
        if path.stem.endswith("jsonParse"):
            for i, part in enumerate(re.split(r"\n\n(?=Input::\n)", text)):
                source, raw, errors = re.fullmatch(r"Input::\n(.*)\nConfig::\n(.*)\nErrors::\n(.*)", part, re.S).groups()
                config = "/apath/tsconfig.json"
                cases.append({"kind": "text_to_json", "config": config, "files": [{"name": config, "text": source}]})
                expected.append((f"{name} #{i}", {"raw": json.loads(raw), "prettyErrors": errors}))
            continue
        kind = "json_api" if path.stem.endswith("json api") else "source_file_api"
        for i, part in enumerate(re.split(r"\n\n(?=(?:config:\n.*?\n)?Fs::\n)", text)):
            head, config, tail = re.fullmatch(r"(.*?)\n+configFileName:: (.*?)\n(.*)", part, re.S).groups()
            files = [{"name": n, "text": t} for n, t in re.findall(r"//// \[([^\]]*)\]\r\n(.*?)\r\n\r\n", head + "\n", re.S)]
            result, names, errors = re.fullmatch(r"(.*?)(?:FileNames::\n(.*?)\n)?Errors::\n(.*)", tail, re.S).groups()
            want = {"prettyErrors": errors}
            if head.startswith("config:"):
                # From the tests of TypeScript 6, whose way of printing options and type acquisition is another.
                source = re.match(r"config:\n(.*?)\nFs::\n", head, re.S)[1]
                files.append({"name": config, "text": source})
                printed = json.loads(result.removeprefix("Result\n"))
                want |= {key: printed[key] for key in ("fileNames", "compileOnSave")}
                want["wildcardDirectories"] = {
                    path: flags.endswith("Recursive") for path, flags in printed["wildcardDirectories"].items()
                }
            else:
                want["fileNames"] = names.split(",") if names else []
                for title, key in (("CompilerOptions", "options"), ("TypeAcquisition", "typeAcquisition")):
                    if found := re.search(rf"^{title}::\n(.*?)\n\n", result, re.S | re.M):
                        want[key] = json.loads(found[1])
            if not config.startswith("/") and ":" not in config:
                config = min((f["name"] for f in files if f["name"].endswith("/" + config)), key=len)
            cases.append({"kind": kind, "cwd": config.rpartition("/")[0] or "/", "config": config, "files": files})
            expected.append((f"{name} #{i}", want))
    results = []
    for (name, want), got in zip(expected, dump(cases)):
        if name.startswith("matchFiles"):
            # TypeScript 6 also ended errors differently.
            for side in (want, got):
                side["prettyErrors"] = re.sub(r"[\r\n]+", "\n", side["prettyErrors"]).strip("\n")
        results.append((name, want, {key: got.get(key) for key in want}))
    return results, skipped


def against_oracle(cases):
    """Runs both programs. A case the reference panics on has no expected result."""
    results, skipped = [], []
    for case, want, got in zip(cases, dump(cases, ORACLE), dump(cases)):
        if "panic" in want:
            skipped.append(f"{json.dumps(case)}: reference panics: {want['panic']}")
            continue
        for side in (want, got):
            if "showConfig" in side:
                # As text, because the order counts here.
                side["showConfig"] = json.dumps(side["showConfig"])
        # Go writes a nil list as an empty one.
        if "references" in want:
            want["references"], got["references"] = want["references"] or [], got.get("references") or []
        results.append((json.dumps(case), want, {key: got.get(key) for key in want}))
    return results, skipped


def commands():
    pick = random.Random(7).choice
    names = re.findall(r'CommandLineOption \{ name: "(\w+)"', (ROOT / "src/config/declarations_generated.blood").read_text())
    values = ["true", "false", "null", "es5", "ES2022", "commonjs", "nodenext", "dom,es6", "es5,", ",", "a,b", "./x/../y",
              "/abs/dir/", "..", "\\\\host\\share", "1", "0", "-1", "+4", "x", "", " es5 ", "react-jsx", "lf", "en", "xx"]
    cases = []
    for _ in range(6000):
        args = []
        for _ in range(1 + pick(range(4))):
            name = pick(names)
            if pick(range(6)) == 0:
                at = pick(range(len(name)))
                name = name[:at] + pick(["", "x", name[at].swapcase()]) + name[at + 1 :]
            args.append(pick(["--", "--", "--", "-"]) + name)
            args += [pick(values) for _ in range(pick([0, 1, 1, 1, 2]))]
        cases.append({"kind": pick(["command", "command", "build"]), "args": args, "case_sensitive": pick([True, False])})
    return against_oracle(cases)


def configs():
    """Config files with mistakes in names, types and syntax. Content mappers aren't ported, so none has them."""
    pick = random.Random(13).choice
    names = re.findall(r'CommandLineOption \{ name: "(\w+)"', (ROOT / "src/config/declarations_generated.blood").read_text())
    names = [name for name in names if name != "contentMappers"]
    paths = ["./out", "out/../lib", "/abs/dir/", "${configDir}/out", "${configDir}", "${CONFIGDIR}/x", "//server/share", "..", ""]
    scalars = [True, False, None, 0, 1, -1, 1.5, "es5", "ES2022", "commonjs", "nodenext", "dom", "react-jsx", "lf", "en", *paths]
    globs = ["src", "src/**/*", "*.ts", "**/*", "**", "a.ts", "dir/*.json", "../other", "**/../x", "${configDir}/src", "**/*.js", *paths]
    good = {
        "paths": [{"@/*": ["./src/*"]}, {"a": ["${configDir}/a", "b"]}, {}], "lib": [["es2020", "dom"], ["nope", "es5"], []],
        "target": ["es2020", "esnext", "es5"], "module": ["esnext", "nodenext"], "types": [["node"], [], ["*"]], "outDir": paths,
        "declarationDir": paths, "rootDirs": [paths[:2], paths[3:5], paths], "typeRoots": [paths[:4]], "allowJs": [True, False],
        "resolveJsonModule": [True, False], "strict": [True, False], "tsBuildInfoFile": paths, "moduleResolution": ["bundler"],
    }
    extends = ["./base", "./base.json", "./dir/base.json", "pkg", "pkg/other", "pkg/other.json", "@s/p", "bare", "./missing",
               "../other/shared", "./tsconfig.json", "./dir", "/other/shared.json", "${configDir}/base.json", *paths]

    def chance(n):
        return pick(range(n)) == 0

    def value(depth=0):
        kind = pick(range(8))
        if kind == 0 and depth < 2:
            return {pick(names): value(depth + 1) for _ in range(pick(range(3)))}
        if kind < 3 and depth < 2:
            return [value(depth + 1) for _ in range(pick(range(4)))]
        return pick(scalars)

    def misspell(name):
        at = pick(range(len(name)))
        return name[:at] + pick(["", "x", name[at].swapcase()]) + name[at + 1 :]

    def options():
        out = {}
        for _ in range(pick(range(6))):
            name = pick(list(good)) if not chance(3) else pick(names)
            fitting = pick(good[name]) if name in good and not chance(6) else value()
            out[misspell(name) if chance(12) else name] = None if chance(10) else fitting
        return out

    def strings(choices):
        return value() if chance(12) else [value() if chance(12) else pick(choices) for _ in range(pick([0, 1, 1, 2, 3]))]

    def root():
        out = {}
        if not chance(3):
            out["extends"] = pick(extends) if not chance(3) else strings(extends)
        if not chance(4):
            out["compilerOptions"] = value() if chance(15) else options()
        for name in ("files", "include", "exclude"):
            if chance(3):
                out[name] = strings(globs)
        if chance(4):
            out["references"] = value() if chance(5) else [
                value() if chance(6) else {"path": pick([*globs, 3]), **({"circular": pick([True, False, 1])} if chance(3) else {})}
                for _ in range(pick(range(3)))
            ]
        if chance(5):
            acquisition = ["enable", "include", "exclude", "disableFilenameBasedTypeAcquisition", "Enable", "includ"]
            out["typeAcquisition"] = {pick(acquisition): pick([True, ["jquery"], None, 1, "x"]) for _ in range(pick(range(4)))}
        if chance(5):
            out["compileOnSave"] = pick([True, False, None, 1])
        if chance(8):
            out[pick(names + ["excludes"])] = value()
        items = list(out.items())
        return dict(sorted(items, key=lambda _: pick(range(9))))

    def text(v, mistakes):
        """JSON as people write it: with comments and trailing commas, and with `mistakes` also syntax errors."""
        gap = pick(["", " ", "\n  ", "\n", " /* c */ ", " // c\n"])
        if isinstance(v, dict) or isinstance(v, list):
            parts = []
            for item in v:
                part = text(item, mistakes)
                if isinstance(v, dict):
                    if mistakes and chance(15):
                        part = pick([item or "x", f"'{item}'", f'["{item}"]', f'"{item}"?', "1"])
                    part += pick([":", ": "]) + text(v[item], mistakes)
                parts.append(gap + part)
            comma = pick(["", ",", " "]) if mistakes and chance(10) else ","
            body = comma.join(parts) + (pick(["", "", ","]) if parts else "") + gap
            closing = "" if mistakes and chance(25) else "}" if isinstance(v, dict) else "]"
            return ("{" if isinstance(v, dict) else "[") + body + closing
        if mistakes and chance(25):
            return pick(["undefined", "`x`", "'x'", "- 1", "+1", "0x10", "1e3", "a.b", "{x}", "()", '"open', "\u00e9"])
        return json.dumps(v)

    cases = []
    for _ in range(6000):
        sensitive = pick([True, True, False])
        config = pick(["/project/tsconfig.json"] * 5 + ["/project/jsconfig.json", "/project/dir/tsconfig.json"])
        files = {config: root()}
        for path in ("base.json", "dir/base.json", "dir.json", "node_modules/pkg/tsconfig.json", "node_modules/pkg/other.json",
                     "node_modules/@s/p/config.json", "node_modules/bare.json", "../other/shared.json"):
            if not chance(4):
                files[os.path.normpath("/project/" + path)] = root()
        files = {path: text(content, chance(5)) for path, content in files.items()}
        if chance(40):
            files[config] = pick(["", " ", "// c", "[]", "[{}]", "1", '"x"', "{} {}", "null", "{", "}", "\ufeff{}"])
        files["/project/node_modules/@s/p/package.json"] = pick(['{"tsconfig": "./config.json"}', '{"exports": "./config.json"}', "{}"])
        for path in ("a.ts", "a.js", "a.d.ts", "src/b.ts", "src/b.js", "src/x/c.tsx", "dir/d.ts", "dir/e.json", "out/f.ts", "lib/g.mts"):
            if not chance(3):
                files["/project/" + path] = ""
        args = pick([[], [], [], ["--strict"], ["--outDir", "cli"], ["--target", "null"], ["--allowJs", "false"], ["--lib", "es5"]])
        cases.append({
            "kind": "tsconfig", "cwd": pick(["/project", "/"]), "case_sensitive": sensitive, "config": config, "args": args,
            "files": [{"name": path, "text": content} for path, content in files.items()],
        })
    return against_oracle(cases)


def globs():
    pick = random.Random(11).choice
    names = ["a", "b", "A", "src", "Src", ".git", "node_modules", "bower_components", "x.y", "lib", "z", "\u00e9"]
    files = ["a.ts", "A.ts", "b.ts", "b.d.ts", "ab.tsx", "c.js", "c.min.js", "C.MIN.js", ".h.ts", "k.json", "a..b.ts", "\u00e9.ts"]
    pieces = ["*", "**", "?", "*.ts", "*.min.js", "?.ts", "a*", "*b*.ts", "[a]", "..", ".", "*.*", "??.ts", ".*", "*.d.ts", "c.*.js"]
    cases = []

    def pattern():
        parts = [pick(names + pieces + pieces + files) for _ in range(1 + pick(range(4)))]
        return pick(["", "", "", "./", "/project/", "../", "/"]) + "/".join(parts) + pick(["", "", "", "/"])

    for _ in range(6000):
        tree, spelling, sensitive = {}, {}, pick([True, False])
        for _ in range(2 + pick(range(12))):
            depth = pick(range(4))
            path = "/".join([pick(["/project", "/project", "/project", "/other"])] + [pick(names) for _ in range(depth)] + [pick(files)])
            # One spelling per directory: which of two an insensitive file system keeps is not what this tests.
            for at in range(1, path.count("/")):
                parts = path.split("/")
                parts[at] = spelling.setdefault("/".join(parts[: at + 1]).lower(), parts[at])
                path = "/".join(parts) if not sensitive else path
            tree[path] = {"name": path}
        paths = {}
        for path in tree:
            paths.setdefault(path if sensitive else path.lower(), path)
        if pick(range(5)) == 0:
            paths["/project/link"] = "/project/link"
            tree["/project/link"] = {"name": "/project/link", "target": pick(["/project", "/other", "/project/src"])}
        # A path can't be a file and a directory at once.
        kept = [p for p in paths.values() if not any(q.lower().startswith(p.lower() + "/") for q in paths.values())]
        cases.append({
            "kind": "read_directory", "case_sensitive": sensitive, "files": [tree[p] for p in kept],
            "extensions": pick([[], [".ts", ".tsx", ".d.ts"], [".ts", ".js", ".json"]]),
            "includes": [pattern() for _ in range(pick([0, 1, 1, 2, 3]))],
            "excludes": [pattern() for _ in range(pick([0, 0, 1, 2]))], "depth": pick([0, 0, 0, 1, 2]),
        })
    return against_oracle(cases)


GROUPS = {"tsoptions": tsoptions, "config": config, "commands": commands, "configs": configs, "globs": globs}


def main():
    verbose = "-v" in sys.argv
    chosen = [a for a in sys.argv[1:] if a != "-v"] or list(GROUPS)
    failed = False
    for group in chosen:
        results, skipped = GROUPS[group]()
        bad = [(name, want, got) for name, want, got in results if want != got]
        failed |= bool(bad)
        print(f"{group}: {len(results) - len(bad)} of {len(results)} match, {len(skipped)} skipped")
        for name, want, got in bad[:20]:
            print(f"  differs: {name}")
            if verbose:
                for key in want:
                    if want[key] != got[key]:
                        print(f"    {key}\n      want {want[key]!r}\n      got  {got[key]!r}")
        if verbose:
            for name in skipped[:10]:
                print(f"  skipped: {name}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
