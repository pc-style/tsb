# Roadmap

What is left, in order. A step is done when its check passes. PROGRESS.md says who wrote each part, and COMPATIBILITY.md and
BENCHMARKS.md have the measured results.

## Done

- [x] Scanning, parsing, binding, module resolution, options and `tsconfig.json`.
- [x] The checker. Check: the `errors`, `types` and `symbols` baselines.
- [x] JavaScript down to ES2015, declaration files, source maps and declaration maps. Check: the `js`, `dts` and `map` baselines,
      and equal files on the projects in benchmarks/ and on VS Code.
- [x] Several checkers at once, with the same errors in the same order as with one.
- [x] `-b`, `--incremental` and `--watch`. Check: the `tsc`, `tsbuild`, `tscWatch` and `tsbuildWatch` baselines, and the TypeScript 5.9
      solution built again after edits.
- [x] Content mappers, and `--generateTrace`.
- [x] The language server, except for what PROGRESS.md lists under "Missing". Check: `tests/lsp/compare.mjs` and `tests/lsp/edits.mjs`.
- [x] `ts.api`, a library for linters, codemods and editor tools, with two examples.

## 1. Speed

- [ ] Less work for each comparison of types. tsrs, the Rust port, checks 1.5 to 2.5 times faster than `tsb`. On zod, 36% of the
      time goes to comparing types and 16% to conditional types, and no single function takes more than 3%, so faster helpers
      won't be enough.
- [ ] Build projects that don't depend on each other at the same time with `-b`. Check: the solution in BENCHMARKS.md.
- [ ] Less memory with several checkers. Check: effect, 1.1 GB on 16 cores at 69256bc, against 1.0 GB on one thread.

## 2. Editors

- [ ] After a new import, keep the files that didn't change. It takes 58 ms in zod and 66 ms in tRPC, where `tsc` takes 14 and 25.
      Check: `tests/lsp/edits.mjs`.
- [ ] Stop requests that nobody waits for, and follow the user's `locale`.
- [ ] Pass TypeScript's own editor tests: 2,899 of 4,726 did on December 23, and the reference skips 408. The largest groups are code
      actions (554), formatting (253), completions that import a name (143) and source definition (91). Check:
      `tests/conformance/editor/failing.txt`, which should end up with only the tests that look inside the reference's server.

## 3. Other systems

- [ ] macOS and Windows: `--watch`, file names, and the test suite.

## 4. Upkeep

- [ ] Remove code that nothing calls. `blood lint` lists it.
- [ ] Record `missingPackageJsons` in `.tsbuildinfo` for lookups that naming a module makes (29 has a fix ready).
- [ ] Check the rules for what an edit makes stale with a model, using Blood's `verify` package. So far only runs beside `tsc` and
      random edits check them.

## Not planned

- The options TypeScript 7 removed, whose tests the reference's own runner skips too.
