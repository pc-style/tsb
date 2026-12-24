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
      builds of thirteen small projects with the real compiler. Two more are built on several threads, where it proves nothing and stops
      after 3,000 states.
- [x] Content mappers, and `--generateTrace`.
- [x] The language server, except for what PROGRESS.md lists under "Missing". Check: `tests/lsp/compare.mjs` and `tests/lsp/edits.mjs`.
- [x] `ts.api`, a library for linters, codemods and editor tools, with two examples.

## 1. Speed: faster than tsrs

This comes before everything below. tsrs is the Rust port of the same compiler, and `tsb` has to beat it in every table of BENCHMARKS.md: checking
with one thread and with several, building, `--incremental` and `-b`. **At 146c8fb, of 119 rows on both machines, tsb is ahead in 28, level in 87
and behind in 4**; at 43880c7 it was 35, 82 and 2, and at 976fde0 13, 62 and 44. On 16 CPUs it is behind in none. On 4 CPUs the first
`--incremental` run on trpc takes 1.14 times as long, and checking openapi-types with four checkers, next-commerce and types-react with one
thread 1.10 to 1.12 times. Those three were level when the table was timed again, and the checker didn't change since 43880c7.

Level isn't faster, and longer series show more than the tables. In 41 interleaved pairs on 16 CPUs with four checkers, at 146c8fb, trpc takes
1.06 times as long as tsrs to check (95% interval 1.03 to 1.10), and 1.09 on 4 of those CPUs (15 pairs, 1.09 to 1.11). hono takes 1.08 to
build (1.01 to 1.12). Building trpc (0.96 to 1.08) and checking hono-spec (0.97 to 1.05) are level, and zod is ahead with 0.92 to build (0.90
to 0.97). `--incremental` adds nothing to that on trpc: its first run takes 4 ms more than a check, and 11 with tsrs. At 43880c7 loading made 4
of the 34 ms on trpc. The rest is what four checkers cost more than one, see "Four checkers
cost CPU time because of their threads" in [research/tsrs-gap.md](research/tsrs-gap.md): with one thread, trpc is level.

At 729232e with 41f4610, tsb runs 5.8 billion instructions on zod where tsrs runs 6.0, 4.6 on trpc where tsrs runs 4.4, and 19.8 on effect
where tsrs runs 20.4. It still takes longer, because it fetches more code and uses more memory. No function takes more than 3% by itself, so
the work is split by the rows of
[research/tsrs-gap.md](research/tsrs-gap.md). In millions of instructions, on one thread and without a profile, at 4d115b7 except where a
row says otherwise:

| Part | Thread | zod: tsb, tsrs | trpc: tsb, tsrs | effect: tsb, tsrs |
|---|---|---|---|---|
| Member resolution: done, before 6ade9ab | 28, 20 | 966, 1037 | 569, 529 | 3196, 3457 |
| Instantiation | 22 | 980, 1048 | 517, 561 | 3382, 3116 |
| Symbols, names: done, at bf0e2bf | 15b | 421, 455 | 290, 260 | 1579, 1769 |
| Sorting, comparing: done, counted on 729232e | 26 | 58, 63 | 40, 45 | 311, 314 |
| Relations: done, at 9b65708 | 27 | 773, 783 | 348, 321 | 2149, 2112 |
| Unions and intersections: done, at 7fcfaa1 | 28 | 204, 170 | 141, 108 | 936, 721 |
| Expressions, statements, contextual types, calls | 23 | 584, 585 | 329, 297 | 2200, 1950 |
| Control flow; binding | 15b; 10 | 395, 431 | 506, 590 | 1642, 1859 |
| Parsing and scanning: done, counted before the last merge of a1dd6e2 | 08 | 381, 405 | 845, 912 | 1320, 1433 |
| Inference, conditional types | 25 | 315, 314 | 168, 162 | 1750, 1448 |
| Indexed and property access | 26 | 161, 178 | 97, 96 | 614, 619 |
| Start, loading files, output: at 8539494 | 15b | 81, 51 | 309, 257 | 218, 145 |
| Instruction fetch: the build, done; the code | 23; 28 | | | |
| trpc with four checkers: done, 1.09 times tsrs on 4 CPUs | 27 | | | |
| Data cache misses, by table: done, nothing to gain | 22 | | | |
| Loading with several threads: done, at de1635e | 31 | | | |
| Memory: huge pages; rows, done; columns, done | 07; 29; 08 | | | |
| `-b`: memory done, at c4035ff | 01 | | | |
| `--incremental` | 17 | | | |
| Writing files: what building adds to a check, at 57d3222 | 24 | 1611, 2266 | | |

- [ ] A check on one thread needs fewer instructions than tsrs, both without a profile. Check: `tools/profile/count.sh` on zod, trpc and effect.
- [ ] A check with four checkers takes less time than tsrs, on 4 CPUs and on 16. Check: `benchmarks/`.
- [x] `--incremental` when nothing changed takes less time than tsrs: 108 ms against 126 on trpc and 47 against 56 on zod, on 4 CPUs without
      a profile. It only skims declaration files then. Check: the step *no edit* of `benchmarks/run.py --scenario incremental`.
- [ ] Building. At 146c8fb with four checkers, tsb takes 0.70 times as long as tsrs on typescript-5.9 on 4 CPUs and 0.80 on 16, zod 0.89 and
      0.92, hono 0.93 and 1.03, query-core 0.98 and 0.98, trpc 1.06 and 0.99.
- [x] `--incremental` after an edited body: 0.79 to 0.94 times as long as tsrs on the five projects at 146c8fb, on 4 CPUs and on 16, because
      it only skims what the edit can't reach, see "`--incremental` after an edited body" in `research/tsrs-gap.md`.
- [ ] `--incremental` for the first time or after an edited export. At 146c8fb first runs take 0.96 to 1.04 times as long as tsrs, except trpc
      with 1.14 on 4 CPUs and 1.08 on 16, which is what checking it costs. Edited exports take 0.92 to 1.08.

- [x] Build projects that don't depend on each other at the same time with `-b`. 16 small projects take 1.57 s instead of 2.67 on
      4 CPUs. The TypeScript 5.9 solution is nearly a chain and gains nothing, on 4 CPUs or on 16.
- [x] Start a project of `-b` before those that it refers to are checked. With `isolatedDeclarations` a declaration file follows from the
      source alone, so it is printed first, and the projects that need it read it from memory. The TypeScript 5.9 solution takes 978 ms
      instead of 1,178 on 4 CPUs without a profile, where tsrs takes 1,031. It needs 4% more CPU time and 347 MiB instead of 305. **Only
      solutions that set the option gain**, and only projects without a usable `.tsbuildinfo` file. Check: `tests/model/run.sh early`.
- [x] Less memory for `-b` than `tsc` takes. At c4035ff the first build of the TypeScript 5.9 solution takes 412 MiB and 750 ms on 16 CPUs,
      where `tsc` takes 416 MiB, and tsrs 168 MiB and 1,120 ms. The threads of `-b` share 5 malloc arenas. With 17 it would take 484 MiB and
      2% less time. 0d9f4ea saves about 14 MiB more, measured on 4 CPUs with 16 threads. 16 small projects that load at the same time
      (`tools/repro/wide_solution.py`) take 290 MiB and 599 ms, `tsc` 447 MiB and 1,656 ms, and tsrs 214 MiB and 652 ms, but tsrs doesn't
      write what `tsc` does.
- [ ] Less CPU time for `-b`. With 5 arenas the first build of the TypeScript 5.9 solution takes 5.2 s on 16 CPUs at 0f34301, where tsrs takes
      3.7. The early start is a part of that: at d2f8caf it took 4.9 s with it and 4.1 without.
- [ ] Less memory with several checkers. Check: on 16 CPUs, no project over what `tsc` takes. At 146c8fb 5 of 17 are, all of them below 180 MiB.
      effect takes 684 MiB where tsrs takes 620, and trpc 372 where tsrs takes 272.

## 2. Editors

- [x] After a new import, keep the files that didn't change. It takes 14 to 16 ms in zod and 15 to 18 in tRPC at 86a8f27, where `tsc`
      takes 13 to 15 and 20 to 27. Check: `tests/lsp/edits.mjs`.
- [x] After a script comes or goes on the disk, look again only for the imports it can change. In VS Code the next hover takes 279 ms after a
      file came and 293 after it went, where it took 728 and 727 (`tsc` 264 and 278), in effect 15 and 16 instead of 29 (`tsc` 22 and 24),
      in tRPC 11 and 12 instead of 16 and 15 (`tsc` 14 and 15; medians on 16 CPUs). When an import missed the file before, all are looked
      for again, because nobody notes who missed what. Check: `tests/lsp/timing.mjs`.
- [x] Stop requests that nobody waits for, and follow the user's `locale`.
- [x] Pass TypeScript's own editor tests: 4,254 of 4,726 do, and the reference skips 408. The 64 left look inside the reference's
      server. Check: `tests/conformance/editor/failing.txt`.
- [ ] Answers that agree with `tsc --lsp`, and with a freshly started `tsb --lsp`, after random edits of real projects. On zod, trpc and hono
      they do, on VS Code too (11 seeds, the last at 938d438), and on effect but for one case with a broken config file (17 seeds at 43880c7).
      What is left are the steps in `tests/lsp/findings/`. VS Code takes 17 GB for this. Check: `tests/lsp/random.mjs`.
- [ ] References in effect as fast as in `tsc --lsp`, also with its packages installed (`pnpm install`). The solution has 72 projects and `tsb`
      keeps 12 processes. In our copy, where most packages don't find each other, a search takes 0.03 s (median), as in `tsc`. With all
      installed, nearly every project has the files of `packages/effect`. A search for a name from there takes 1.5 s (median of 15 names;
      `tsc` 0.13 s) and at most 5 s (`tsc` 3.4 s), because only projects with a file that no other has searched are started: 5 to 20 of
      them, and nearly 50 for one of the 15. The same search again takes as long, because more than 12 projects have the file. After a
      script came or went, only projects that may have it now are asked again: 3.0 to 3.3 s in the installed copy, where it took 5.7
      (`tsc` 1.4 to 1.6), and 0.6 s in ours, where it took 1.2 (`tsc` 0.4). After a config file changed, all still are, which takes 4 to
      6 s. Starting a project takes 0.37 s of CPU time, most of it to parse 540 files on average, of which 206 are in most projects. The
      rest of the way to `tsc` would take trees that projects share. Check: `tests/lsp/latency.mjs`.
- [x] List what can be imported while the user pauses, as `tsc` does. The first completion of a session takes 26 ms in trpc after a pause of
      0.6 s, and 105 ms in VS Code after one of 1 s. `tsc` takes 24 and 74, and tsb took 300 and 360 before (dev builds, 16 CPUs). Until
      the list exists, another request can come while a part of it is made and has to wait: 70 to 110 ms on 16 CPUs, 115 to 200 on 4.
      Check: `src/ls/autoimport_tests.blood`.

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
