#!/usr/bin/env python3
"""Splits the reference's test cases that declare or import something into OUT/cases/N/, one directory for each case.

usage: corpus.py OUT

OUT/list.txt gets a line for each: directory, name, and the command line, whose arguments \\x1f separates. An option with
several values keeps the first. OUT/libs.txt has every 25th case with the es2015 and dom libs in place of --noLib. Cases with
links or a tsconfig.json are left out.
"""
import os, re, shutil, sys
ref = os.path.expanduser("~/ref/ts/tsc/testdata/tests/cases")
top = sys.argv[1]
out = f"{top}/cases"
shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
KEEP = {k.lower(): k for k in """module moduleResolution target allowJs checkJs esModuleInterop allowSyntheticDefaultImports isolatedModules
verbatimModuleSyntax resolveJsonModule jsx jsxFactory jsxFragmentFactory jsxImportSource moduleDetection strict noImplicitAny
allowImportingTsExtensions rewriteRelativeImportExtensions preserveSymlinks allowUmdGlobalAccess customConditions
resolvePackageJsonExports resolvePackageJsonImports allowArbitraryExtensions useDefineForClassFields erasableSyntaxOnly declaration
noUncheckedSideEffectImports experimentalDecorators emitDecoratorMetadata""".split()}
line = re.compile(r"^\s*//\s*@(\w+)\s*:\s*([^\r\n]*)")
WANT = re.compile(r"\b(import|export|require|namespace|module|global|enum|interface)\b")
n = written = 0
with open(f"{top}/list.txt", "w") as lst, open(f"{top}/libs.txt", "w") as libs:
    for suite in ("compiler", "conformance"):
        for d, dirs, files in os.walk(f"{ref}/{suite}"):
            dirs.sort()
            for f in sorted(files):
                if not f.endswith((".ts", ".tsx", ".js", ".mts", ".cts")): continue
                raw = open(f"{d}/{f}", "rb").read()
                if raw[:2] in (b"\xff\xfe", b"\xfe\xff"): continue
                text = raw.decode("utf-8", "replace").lstrip("﻿")
                if not WANT.search(text): continue
                opts, units, cur, body = {}, [], None, []
                skip = False
                for l in text.splitlines(keepends=True):
                    m = line.match(l)
                    if m:
                        k, v = m.group(1).lower(), m.group(2).strip()
                        if k == "filename":
                            if cur is not None: units.append((cur, "".join(body)))
                            cur, body = v, []
                            continue
                        if k == "link" or k == "symlink": skip = True
                        if k in KEEP: opts[KEEP[k]] = v.split(",")[0].strip() if k != "customconditions" else v
                        if cur is None: continue
                    body.append(l)
                units.append((cur if cur is not None else f, "".join(body)))
                if skip or any("tsconfig" in u[0] for u in units): continue
                n += 1
                root = f"{out}/{n}"
                roots = []
                for name, content in units:
                    name = name.replace("\\", "/")
                    name = re.sub(r"^[a-zA-Z]:/", "/", name)
                    p = os.path.normpath(root + (name if name.startswith("/") else "/.src/" + name))
                    if not p.startswith(root + "/"): p = root + "/" + os.path.basename(p)
                    try:
                        os.makedirs(os.path.dirname(p), exist_ok=True)
                        open(p, "w", newline="").write(content)
                    except OSError: continue
                    if p.endswith((".ts", ".tsx", ".mts", ".cts")) or opts.get("allowJs", "").lower() == "true" and p.endswith((".js", ".jsx", ".mjs", ".cjs")):
                        if "/node_modules/" not in p: roots.append(p)
                if not roots: continue
                args = []
                for k, v in opts.items(): args += [f"--{k}", v]
                args += ["--noLib", "--types", ""] + roots
                name = os.path.relpath(f"{d}/{f}", ref)
                text = "\x1f".join(args)
                written += 1
                lst.write(f"{root}\t{name}\t{text}\n")
                if n % 25 == 3: libs.write(f"{root}\t{name}\t" + text.replace("--noLib", "--lib\x1fes2015,dom") + "\n")
print(written, "cases")
