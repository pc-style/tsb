# Roadmap

What is left, in order. A step is done when its check passes. PROGRESS.md says who owns each part, and COMPATIBILITY.md has the
measured results.

## Done

- [x] Scanning, parsing, binding, module resolution, options and `tsconfig.json`.
- [x] The checker, with no function left as a stub in code that `tsb` reaches. Check: the `errors`, `types` and `symbols` baselines.
- [x] JavaScript for ES modules and CommonJS, for targets down to ES2015, and source maps.

## 1. Finish the compiler's output

- [ ] Declaration files and the errors they cause (27). They stop about 1,900 `errors` cases and all `dts` baselines.
- [ ] ES decorators for older targets (24), and the last wrong JavaScript baselines (16).
- [ ] Emit before checking in the conformance runner, as the reference's harness does (18). Four `errors` cases need it.

## 2. Speed

- [ ] Check with several checkers at once, as `tsc` does by default (01). Check: the same errors in the same order, and less wall
      time than `tsc` on the projects in benchmarks/.
- [ ] Profile one checker (01), and compare instantiation counts with `tsc`.
- [ ] Publish comparable numbers in BENCHMARKS.md (19).

## 3. Projects

- [ ] Project references (15b).
- [ ] `--incremental` and `.tsbuildinfo` (17).
- [ ] `tsb --build`, then `--watch` (15b).
- [ ] Content mappers. They stop about 50 cases.

## 4. Editors

- [ ] A language server: diagnostics, hover, go to definition, references, rename (26).
- [ ] Signature help, inlay hints and completions. The `@checkOrder: editorfirst` cases need the first two.

## Not planned

- `--generateTrace`.
- The options TypeScript 7 removed, whose tests the reference's own runner skips too.
