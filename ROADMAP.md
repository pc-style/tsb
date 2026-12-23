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
- [x] What an edit makes stale. Check: `tests/model/run.sh`, which tries every order of edits, builds, killed builds and edits during
      builds of eleven small projects with the real compiler.
- [x] Content mappers, and `--generateTrace`.
- [x] The language server, except for what PROGRESS.md lists under "Missing". Check: `tests/lsp/compare.mjs` and `tests/lsp/edits.mjs`.
- [x] `ts.api`, a library for linters, codemods and editor tools, with two examples.

## 1. Speed: faster than tsrs

This comes before everything below. tsrs is the Rust port of the same compiler, and `tsb` has to beat it in every table of BENCHMARKS.md: checking
with one thread and with several, building, `--incremental` and `-b`. On December 23 tsrs is ahead in nearly every row, by 1.1 to 3.1 times.

At 2c61257 tsb runs 7.0 billion instructions on zod where tsrs runs 6.0, and 5.7 on trpc where tsrs runs 4.4. No function takes more than
3% by itself, so the work is split by the rows of [research/tsrs-gap.md](research/tsrs-gap.md). In millions of instructions, on one
thread and without a profile:

| Part | Thread | zod: tsb, tsrs | trpc: tsb, tsrs |
|---|---|---|---|
| Member resolution | 28; properties of unions and intersections 20 | 1196, 1029 | 694, 527 |
| Instantiation | 22 | 1090, 1010 | 596, 545 |
| Symbols, names, sorting | lead | 744, 400 | 487, 251 |
| Relations; unions and intersections | 27 | 1360, 1077 | 660, 480 |
| Expressions, statements, contextual types, calls | 23 | 664, 666 | 389, 335 |
| Control flow; binding | 15b; 10 | 464, 434 | 619, 592 |
| Parsing and scanning | 08 | 513, 405 | 1179, 912 |
| Inference, conditional types | 25 | 324, 320 | 170, 165 |
| Indexed and property access | 26 | 146, 189 | 87, 102 |
| Start, loading files, output | 07 | 144, 51 | 572, 257 |
| Four checkers: waiting, repeated work, memory | 31 | | |
| `-b` | 01 | | |
| `--incremental` | 17 | | |
| Writing files | 24 | | |

The totals are exact, but the rows count inlined code differently. In tsrs it counts for the function it was written in, in tsb for the
function it was inlined into. So a row of tsb can have work of another row, and a small gap in one row says little.

- [ ] A check on one thread needs fewer instructions than tsrs, both without a profile. Check: `tools/profile/count.sh` on zod, trpc and effect.
- [ ] A check with four checkers takes less time than tsrs, on 4 CPUs and on 16. Check: `benchmarks/`.
- [ ] Building and `--incremental`, which are 1.2 to 3.1 times slower than tsrs.

- [x] Build projects that don't depend on each other at the same time with `-b`. 16 small projects take 1.57 s instead of 2.67 on
      4 CPUs. The TypeScript 5.9 solution is nearly a chain and gains nothing, on 4 CPUs or on 16.
- [ ] Less memory and CPU time for `-b`. Check: the TypeScript 5.9 solution on 16 CPUs, 490 MiB and 7.8 s of CPU time at c4c4a78,
      where tsrs takes 168 MiB and 3.9 s.
- [ ] Less memory with several checkers. Check: effect, 1.1 GB on 16 cores at 69256bc, against 1.0 GB on one thread.

## 2. Editors

- [x] After a new import, keep the files that didn't change. It takes 14 to 16 ms in zod and 15 to 18 in tRPC at 86a8f27, where `tsc`
      takes 13 to 15 and 20 to 27. Check: `tests/lsp/edits.mjs`.
- [x] Stop requests that nobody waits for, and follow the user's `locale`.
- [ ] Pass TypeScript's own editor tests: 4,239 of 4,726 did at 2dab625 on December 23, and the reference skips 408. Of the 79 left, 64
      look inside the reference's server, 10 implement an interface that needs an import, and 5 format content-mapped files. Check:
      `tests/conformance/editor/failing.txt`, which should end up with only those 64.
- [ ] Answers that agree with `tsc --lsp`, and with a freshly started `tsb --lsp`, after random edits of real projects.

## 3. JavaScript tools

- [ ] The `--api` server, which the npm package `typescript` talks to. Check: the same program on that package's client gets the same
      answers from `tsc` and `tsb`, and the two `api` baselines pass.

## 4. Other systems

- [ ] macOS and Windows: `--watch`, file names, and the test suite.

## 5. Upkeep

- [ ] Remove code that nothing calls. `blood lint` lists it.
- [ ] Decide whether `-b` should notice more than `tsc -b` in a project without `incremental`. Both say that it's up to date after an
      edit to a file that it imports but that isn't in its `files` or `include`, or to a `.d.ts` file of a project that it refers to.
      `.tsbuildinfo` names only the root files there.

## Not planned

- The options TypeScript 7 removed, whose tests the reference's own runner skips too.
