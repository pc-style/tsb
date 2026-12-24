#!/usr/bin/env python3
"""Writes a solution of small projects that all refer to one, so that `-b` loads and checks several at the same time.

usage: python3 -I tools/repro/wide_solution.py DIR [PROJECTS=16]

Then time `tsb -b DIR`. For another first build, delete DIR/p*/out."""
import json
import pathlib
import sys

FILES, FUNCTIONS = 4, 300
OPTIONS = {"composite": True, "outDir": "out", "strict": True, "types": [], "module": "esnext", "moduleResolution": "bundler"}

root = pathlib.Path(sys.argv[1])
count = int(sys.argv[2]) if len(sys.argv) > 2 else 16
for i in range(count + 1):
    at = root / f"p{i}"
    at.mkdir(parents=True, exist_ok=True)
    config = {"compilerOptions": {**OPTIONS, "tsBuildInfoFile": "out/.tsbuildinfo"}, "include": ["*.ts"], "references": [{"path": "../p0"}] if i else []}
    (at / "tsconfig.json").write_text(json.dumps(config, indent=2) + "\n")
    for f in range(FILES):
        lines = ['import { p0_f0_1 } from "../p0/f0";', "export const first = p0_f0_1(1, { x: \"\" });"] if i and f == 0 else []
        for k in range(1, FUNCTIONS + 1):
            lines.append(f"export function p{i}_f{f}_{k}(a: number, b: {{ x: string }}) {{ return {{ a: a + {k}, b: b.x.length, c: [a, b] as const, d: Object.keys(b).map(k => ({{ k, n: a }})) }}; }}")
        (at / f"f{f}.ts").write_text("\n".join(lines) + "\n")
(root / "tsconfig.json").write_text(json.dumps({"files": [], "references": [{"path": f"./p{i}"} for i in range(count + 1)]}, indent=2) + "\n")
