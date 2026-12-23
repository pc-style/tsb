# Roadmap

What is left, in order. A step is done when its check passes. PROGRESS.md says who owns each part, and COMPATIBILITY.md has the
measured results.

## Done

- [x] Scanning, parsing, binding, module resolution, options and `tsconfig.json`.
- [x] The checker. Check: every `errors`, `types` and `symbols` baseline that needs neither content mappers nor an editor.
- [x] JavaScript down to ES2015, declaration files, source maps and declaration maps. Check: the `js`, `dts` and `map` baselines,
      and equal files on the projects in benchmarks/.
- [x] Several checkers at once, with the same errors in the same order as with one.
- [x] `ts.api`, a library for linters, codemods and editor tools, with two examples.
- [x] `tsb -b` for a first build, `--clean` and `--dry`, and `--incremental` without edits.

## 1. Builds after an edit

- [ ] Signatures in `.tsbuildinfo` (17). Check: `tsc` and `tsb` write equal `.tsbuildinfo` files, and recheck the same files after
      an edit.
- [ ] `composite` projects under `-b` (15b). Check: the TypeScript 5.9 solution, built again after a change to a comment, a body
      and an exported type.
- [ ] `--watch` (15b).
- [ ] Build projects that don't depend on each other at the same time. `tsc` builds four at once; `tsb` takes twice as long on the
      TypeScript 5.9 solution.

## 2. Editors

- [ ] The language server (26): diagnostics, hover (29), definitions, references, rename.
- [ ] Completions in strings, module paths among them, and the details of one item (20).
- [ ] Signature help and inlay hints (22), highlights of names, once references land (28).
- [ ] The 18 `@checkOrder: editorfirst` cases (22).

## 3. Content mappers

- [ ] Run the mappers (25). About 50 cases of the suite need them.

## 4. Speed

- [ ] Load faster on one thread and on many (07, 01).
- [ ] Faster checking on one thread (23).
- [ ] Final numbers in BENCHMARKS.md (19).

## Not planned

- Completions that import a name, complete all cases of a `switch`, or insert a snippet.
- The options TypeScript 7 removed, whose tests the reference's own runner skips too.
