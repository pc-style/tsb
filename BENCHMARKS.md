# Benchmarks

tsb against Microsoft's `tsc` 7.1.2 and tsrs 7.1.0, the Rust port of the same compiler, on pinned versions of real
projects. **On a machine with 4 logical CPUs, tsb was faster than `tsc` in every row, and slower than tsrs in most.**
A row counts only when the outputs were the same as `tsc`'s.

| 4 logical CPUs | tsb against `tsc` | tsb against tsrs |
| --- | --- | --- |
| Checking, one thread, 15 projects | 1.32x to 2.22x as fast | slower on 14, by 1.07x to 1.83x |
| Checking, four checkers, 16 projects | 1.55x to 2.77x as fast | slower on 13 of 15, by 1.35x to 1.88x |
| Building, 5 projects | 2.01x to 2.51x as fast | slower on all 5, by 1.16x to 1.90x |
| `--incremental`, 5 projects in 4 steps | 1.87x to 2.50x as fast | slower in all 20, by 1.44x to 2.69x |
| `-b` on TypeScript 5.9, 4 steps | 1.48x to 2.07x as fast | slower in 2, by 1.51x and 1.61x |

This is the profile-guided build that `tools/release.sh` makes, at `69256bc`. Its profile was recorded on TypeScript's own
compiler, so TypeScript 5.9 was also timed with a build that has no profile. That one was 1.13x as fast as `tsc` when
checking on one thread, 1.55x with four checkers, 1.70x when building, 1.49x to 2.11x with `--incremental` and 1.22x to
1.78x with `-b`. The other projects aren't in the profile, and were timed only with the profile-guided build.

The second tables in each section are for a machine with 16 cores.

## Where tsb is slower

On the machine with 4 logical CPUs:

- **Than tsrs: almost everywhere**, in checking, building and rebuilding. tsb was ahead only on `hello`, on `errors` with
  four checkers, and on the two shortest steps of `-b`. All of these take less than 0.2 seconds, and the lead is at most
  1.14x. On type-fest the two can't be compared, because tsrs created 37% of `tsc`'s types there.
- **More memory than tsrs** when checking: up to 2.0x as much (zod, one thread), and less only on `hello` and `errors`.
  Compared with `tsc`, tsb used less on every project. With `--incremental` and no edit, the two use about the same.
- **Than `tsc`: in no row.** The smallest leads were 1.13x on TypeScript 5.9 without the profile, on one thread, and 1.32x
  on next-commerce, on one thread. `--incremental` and `-b` check with several checkers too.

Each section below lists, under its tables, the projects on which tsb is faster, level and slower.

## What counts as a result

A speed ratio appears only when both compilers did the same work:

- They exit with the same code and report the same errors at the same positions.
- Where files are written, every file of every timed run has the same bytes as `tsc`'s.
- When only checking, they also load the same number of files and lines, and create at least 80% of `tsc`'s types.
  Otherwise a project without errors would reward skipping checks.

Anything else is labeled "not comparable", with the reason under the table, and gets no ratio.

Every compiler gets the same project and flags and runs in the same directory. Runs are interleaved, and the order
rotates each round. One run of each compiler comes first and isn't counted. Times are medians of the number of runs that
the table or the row names; the largest projects get 3. "±" is half the distance between the fastest and slowest run. A
bold ratio is how many times faster than `tsc` that compiler is; below 1.00x it is slower. Files go to memory, not to a
disk, except for `-b`.

- Each table names the commit and the kind of build of the tsb it timed. `tsc` and tsrs are the binaries that their npm
  packages contain.
- **A profile-guided tsb has seen the typescript-5.9 project before.** `tools/release.sh` compiles tsb twice, the second
  time with a profile of the first one at work, and it records that profile on TypeScript's compiler and type system
  tests. 99% of those compiler lines are also in typescript-5.9, and most of the solution depends on them, so these two
  can look better than unseen code would. So the row under each of theirs times the same commit built without the profile.
  Both are `--release --lto thin` builds; the profile-guided one also keeps the names of its functions, for crash reports.
  No other project here is in the profile.
- `tsc` is the native binary from the npm package, called directly. Its garbage collector runs on other cores even with
  `--singleThreaded`, so its CPU time is higher than its wall time there.
- tsrs runs in its default mode, which follows `tsc`'s order of work. With `--fast` it was up to 1.4x faster still with
  four checkers (`benchmarks/results/20261222T2345Z-baseline.json`).
- With `--singleThreaded`, tsrs also gets `RAYON_NUM_THREADS=1` and tsb gets `BLOOD_THREADS=1`, so their parsers use one
  thread too.
- The machines are virtual and have no hardware counters, so there are no instruction counts. Treat differences below 5%
  as noise, and more where "±" is larger.

## Checking

`--noEmit` on every project: read, parse, bind and check, then report errors. The outputs compared are the errors. VS
Code runs only on the large machine, because it needs 10 GB, and only with four checkers, which is the default.

<!-- begin check, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `69256bc`, 2026-12-23 05:21 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 5.8 ms | 4.1 ms | 2.4 ms |
| Program | 26.8 MB | 35.1 MB | 18.0 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 ms ±5% | 10 ms ±11%, **2.02x** | 10 ms ±17%, **2.22x** |
| errors | 37 ms ±4% | 16 ms ±8%, **2.33x** | 17 ms ±11%, **2.19x** |
| modules | 208 ms ±3% | 79 ms ±6%, **2.63x** | 134 ms ±16%, **1.55x** |
| types-react | 322 ms ±6% | 131 ms ±14%, **2.46x** | 221 ms ±9%, **1.46x** |
| types-node | 249 ms ±3% | 97 ms ±10%, **2.58x** | 149 ms ±7%, **1.67x** |
| openapi-types | 394 ms ±6% | 147 ms ±9%, **2.68x** | 241 ms ±11%, **1.63x** |
| typescript-5.9 | 1.95 s ±4% | 868 ms ±5%, **2.25x** | 1.32 s ±5%, **1.48x** |
| typescript-5.9, tsb without the profile |  |  | 1.73 s ±3%, **1.13x** |
| hono | 591 ms ±9% | 252 ms ±7%, **2.35x** | 393 ms ±5%, **1.50x** |
| hono-spec | 2.18 s ±6% | 870 ms ±5%, **2.51x** | 1.45 s ±9%, **1.51x** |
| query-core | 1.38 s ±4% | 551 ms ±7%, **2.51x** | 846 ms ±5%, **1.64x** |
| react-query | 1.26 s ±5% | 519 ms ±6%, **2.43x** | 858 ms ±7%, **1.47x** |
| next-commerce | 469 ms ±3% | 194 ms ±11%, **2.42x** | 355 ms ±2%, **1.32x** |
| zod | 3.29 s ±4% | 1.19 s ±3%, **2.77x** | 2.08 s ±2%, **1.58x** |
| trpc | 2.27 s ±3% | 965 ms ±2%, **2.35x** | 1.59 s ±2%, **1.43x** |
| effect (3 runs) | 9.01 s ±1% | 3.97 s ±2%, **2.27x** | 6.27 s ±2%, **1.44x** |

- tsb against tsc: **faster on** all 15 (1.32x to 2.22x).
- tsb against tsrs: **faster on** hello (1.10x to 1.10x); **slower on** errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.07x to 1.83x).
- What the profile adds to tsb, on the source it was recorded on: 1.32x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 4 + 10 | 2 + 3 | 3 + 3 |
| errors | 11 + 18 | 4 + 6 | 7 + 7 |
| modules | 55 + 151 | 16 + 56 | 36 + 99 |
| types-react | 72 + 248 | 25 + 87 | 49 + 184 |
| types-node | 70 + 159 | 30 + 72 | 50 + 96 |
| openapi-types | 138 + 220 | 48 + 99 | 90 + 162 |
| typescript-5.9 | 373 + 1609 | 170 + 737 | 261 + 1073 |
| typescript-5.9, tsb without the profile |  |  | 299 + 1449 |
| hono | 154 + 370 | 67 + 155 | 117 + 278 |
| hono-spec | 341 + 1723 | 144 + 787 | 275 + 1129 |
| query-core | 333 + 978 | 150 + 392 | 227 + 600 |
| react-query | 384 + 760 | 171 + 303 | 308 + 496 |
| next-commerce | 226 + 235 | 95 + 85 | 176 + 167 |
| zod | 303 + 2869 | 123 + 987 | 214 + 1906 |
| trpc | 656 + 1484 | 297 + 607 | 546 + 969 |
| effect (3 runs) | 1014 + 8247 | 478 + 3689 | 794 + 5481 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 ms ±10% | 12 ms ±22%, **1.69x** | 11 ms ±10%, **1.93x** |
| errors | 38 ms ±14% | 16 ms ±2%, **2.43x** | 14 ms ±5%, **2.77x** |
| modules | 192 ms ±3% | 75 ms ±10%, **2.57x** | 123 ms ±8%, **1.55x** |
| types-react | 274 ms ±3% | 78 ms ±6%, **3.50x** | 138 ms ±15%, **1.99x** |
| types-node | 177 ms ±5% | 51 ms ±16%, **3.47x** | 69 ms ±13%, **2.56x** |
| openapi-types | 327 ms ±4% | 103 ms ±6%, **3.17x** | 158 ms ±14%, **2.07x** |
| typescript-5.9 | 1.21 s ±4% | 404 ms ±10%, **2.99x** | 650 ms ±5%, **1.86x** |
| typescript-5.9, tsb without the profile |  |  | 779 ms ±5%, **1.55x** |
| hono | 511 ms ±3% | 150 ms ±4%, **3.41x** | 214 ms ±5%, **2.39x** |
| hono-spec | 1.55 s ±6% | 385 ms ±8%, **4.01x** | 689 ms ±8%, **2.25x** |
| query-core | 786 ms ±2% | 169 ms ±11%, **4.65x** | 308 ms ±7%, **2.55x** |
| react-query | 775 ms ±2% | 191 ms ±4%, **4.06x** | 316 ms ±2%, **2.46x** |
| next-commerce | 487 ms ±7% | 135 ms ±11%, **3.61x** | 254 ms ±10%, **1.92x** |
| zod | 2.13 s ±4% | 498 ms ±23%, **4.28x** | 878 ms ±4%, **2.43x** |
| trpc | 1.67 s ±4% | 418 ms ±3%, **4.00x** | 766 ms ±4%, **2.18x** |
| effect (3 runs) | 5.16 s ±2% | 1.63 s ±6%, **3.17x** | 2.57 s ±4%, **2.01x** |
| type-fest (3 runs) | 13.80 s ±1% | 2.54 s ±5%, not comparable | 5.39 s ±4%, **2.56x** |

- tsb against tsc: **faster on** all 16 (1.55x to 2.77x).
- tsb against tsrs: **faster on** hello, errors (1.14x to 1.14x); **slower on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.35x to 1.88x).
- What the profile adds to tsb, on the source it was recorded on: 1.20x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 5 + 10 | 2 + 3 | 4 + 3 |
| errors | 11 + 14 | 4 + 5 | 7 + 4 |
| modules | 46 + 128 | 17 + 46 | 26 + 84 |
| types-react | 62 + 179 | 23 + 65 | 28 + 124 |
| types-node | 54 + 122 | 13 + 30 | 23 + 40 |
| openapi-types | 143 + 186 | 53 + 71 | 71 + 89 |
| typescript-5.9 | 286 + 921 | 69 + 317 | 100 + 531 |
| typescript-5.9, tsb without the profile |  |  | 118 + 727 |
| hono | 128 + 333 | 33 + 93 | 55 + 179 |
| hono-spec | 261 + 1169 | 59 + 313 | 110 + 587 |
| query-core | 216 + 557 | 45 + 130 | 104 + 194 |
| react-query | 277 + 437 | 67 + 138 | 115 + 195 |
| next-commerce | 169 + 251 | 36 + 77 | 78 + 148 |
| zod | 209 + 1830 | 45 + 399 | 90 + 729 |
| trpc | 435 + 1057 | 92 + 289 | 225 + 457 |
| effect (3 runs) | 653 + 4447 | 135 + 1385 | 291 + 2184 |
| type-fest (3 runs) | 256 + 12242 | 34 + 2557 | 98 + 5377 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261223T0521Z-check.json` and `benchmarks/results/20261223T0536Z-type-fest.json`.

<!-- end check, small machine -->

<!-- begin check, large machine -->

Not run yet.

<!-- end check, large machine -->

## Building with declarations and maps

The same with files written: JavaScript, `.d.ts`, and source maps for both, with four checkers. The outputs compared are the errors and every
file written.

<!-- begin build, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `69256bc`, 2026-12-23 05:30 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.36 s ±3% | 560 ms ±8%, **4.22x** | 943 ms ±5%, **2.51x** |
| trpc | 1.75 s ±8% | 458 ms ±15%, **3.81x** | 869 ms ±6%, **2.01x** |
| hono | 580 ms ±7% | 162 ms ±7%, **3.58x** | 232 ms ±4%, **2.49x** |
| query-core | 853 ms ±8% | 194 ms ±6%, **4.39x** | 356 ms ±9%, **2.40x** |
| typescript-5.9 | 2.11 s ±2% | 843 ms ±3%, **2.50x** | 976 ms ±3%, **2.16x** |
| typescript-5.9, tsb without the profile |  |  | 1.24 s ±4%, **1.70x** |

- tsb against tsc: **faster on** all 5 (2.01x to 2.51x).
- tsb against tsrs: **slower on** all 5 (1.16x to 1.90x).
- What the profile adds to tsb, on the source it was recorded on: 1.27x on typescript-5.9.

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 210 + 1786 + 249 | 40 + 401 + 79 | 85 + 709 + 98 |
| trpc | 437 + 1076 + 143 | 93 + 285 + 65 | 219 + 463 + 97 |
| hono | 111 + 331 + 69 | 36 + 93 + 32 | 48 + 142 + 36 |
| query-core | 245 + 543 + 73 | 43 + 134 + 32 | 104 + 187 + 46 |
| typescript-5.9 | 255 + 828 + 907 | 66 + 320 + 404 | 99 + 584 + 473 |
| typescript-5.9, tsb without the profile |  |  | 111 + 618 + 478 |

From `benchmarks/results/20261223T0530Z-build.json`.

<!-- end build, small machine -->

<!-- begin build, large machine -->

Not run yet.

<!-- end build, large machine -->

## Running again with `--incremental`

`--noEmit --incremental`, with the build info file kept between runs. The outputs compared are the errors and the build
info file. Four steps, each repeated:

- *first run*: no build info yet.
- *no edit*: nothing changed since the last run.
- *edited body*: one function body changed in a file that much of the project imports. Its declarations stay the same, so
  no other file has to be checked again.
- *edited export*: an exported type changed in that file, so the files that import it have to be checked again.

The first edit after a first run takes longer, because the file's declarations weren't recorded yet. It falls in the
round that isn't counted.

<!-- begin incremental, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `69256bc`, 2026-12-23 05:31 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.11 s ±1% | 471 ms ±4%, **4.49x** | 913 ms ±9%, **2.32x** |
| zod (no edit) | 269 ms ±8% | 55 ms ±4%, **4.90x** | 111 ms ±1%, **2.42x** |
| zod (edited body) | 304 ms ±10% | 69 ms ±5%, **4.41x** | 129 ms ±2%, **2.36x** |
| zod (edited export) | 1.95 s ±3% | 450 ms ±4%, **4.32x** | 779 ms ±4%, **2.50x** |
| trpc (first run) | 1.75 s ±5% | 455 ms ±5%, **3.84x** | 810 ms ±5%, **2.16x** |
| trpc (no edit) | 597 ms ±5% | 114 ms ±2%, **5.25x** | 306 ms ±5%, **1.95x** |
| trpc (edited body) | 616 ms ±3% | 120 ms ±5%, **5.13x** | 322 ms ±5%, **1.91x** |
| trpc (edited export) | 1.75 s ±4% | 452 ms ±3%, **3.86x** | 830 ms ±4%, **2.11x** |
| hono (first run) | 498 ms ±2% | 138 ms ±9%, **3.61x** | 208 ms ±4%, **2.40x** |
| hono (no edit) | 142 ms ±2% | 44 ms ±2%, **3.24x** | 64 ms ±3%, **2.22x** |
| hono (edited body) | 170 ms ±8% | 51 ms ±6%, **3.32x** | 74 ms ±13%, **2.30x** |
| hono (edited export) | 407 ms ±3% | 123 ms ±7%, **3.31x** | 181 ms ±13%, **2.25x** |
| query-core (first run) | 818 ms ±3% | 176 ms ±13%, **4.64x** | 333 ms ±4%, **2.46x** |
| query-core (no edit) | 268 ms ±3% | 55 ms ±7%, **4.90x** | 129 ms ±10%, **2.07x** |
| query-core (edited body) | 288 ms ±5% | 62 ms ±5%, **4.62x** | 142 ms ±6%, **2.02x** |
| query-core (edited export) | 738 ms ±4% | 167 ms ±5%, **4.41x** | 300 ms ±3%, **2.46x** |
| typescript-5.9 (first run) | 1.13 s ±3% | 384 ms ±4%, **2.93x** | 602 ms ±11%, **1.87x** |
| typescript-5.9 (first run), tsb without the profile |  |  | 754 ms ±4%, **1.49x** |
| typescript-5.9 (no edit) | 274 ms ±4% | 70 ms ±10%, **3.93x** | 119 ms ±7%, **2.31x** |
| typescript-5.9 (no edit), tsb without the profile |  |  | 130 ms ±3%, **2.11x** |
| typescript-5.9 (edited body) | 349 ms ±6% | 97 ms ±15%, **3.60x** | 154 ms ±3%, **2.27x** |
| typescript-5.9 (edited body), tsb without the profile |  |  | 190 ms ±10%, **1.84x** |
| typescript-5.9 (edited export) | 1.20 s ±3% | 411 ms ±10%, **2.92x** | 637 ms ±12%, **1.89x** |
| typescript-5.9 (edited export), tsb without the profile |  |  | 796 ms ±4%, **1.51x** |

- tsb against tsc: **faster on** all 20 (1.87x to 2.50x).
- tsb against tsrs: **slower on** all 20 (1.44x to 2.69x).
- What the profile adds to tsb, on the source it was recorded on: 1.25x on typescript-5.9 (first run), 1.10x on typescript-5.9 (no edit), 1.23x on typescript-5.9 (edited body), 1.25x on typescript-5.9 (edited export).

From `benchmarks/results/20261223T0531Z-incremental.json`.

<!-- end incremental, small machine -->

<!-- begin incremental, large machine -->

Not run yet.

<!-- end incremental, large machine -->

## Building a solution with `-b`

`-b` on TypeScript 5.9's own `src/`: 13 projects that refer to each other and write declarations, declaration maps and
build info. The steps are the same four, and the edited file is in `src/compiler`, on which 11 of the others depend. The
outputs compared are the errors and every file written, build info included.

<!-- begin solution, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `69256bc`, 2026-12-23 05:34 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.34 s ±7% | 982 ms ±3%, **2.38x** | 1.58 s ±4%, **1.48x** |
| typescript-5.9 solution (first run), tsb without the profile |  |  | 1.92 s ±5%, **1.22x** |
| typescript-5.9 solution (no edit) | 35 ms ±24% | 22 ms ±2%, **1.60x** | 20 ms ±4%, **1.72x** |
| typescript-5.9 solution (no edit), tsb without the profile |  |  | 22 ms ±18%, **1.61x** |
| typescript-5.9 solution (edited body) | 359 ms ±5% | 191 ms ±3%, **1.88x** | 173 ms ±3%, **2.07x** |
| typescript-5.9 solution (edited body), tsb without the profile |  |  | 201 ms ±8%, **1.78x** |
| typescript-5.9 solution (edited export) | 2.35 s ±2% | 1000 ms ±7%, **2.35x** | 1.51 s ±5%, **1.55x** |
| typescript-5.9 solution (edited export), tsb without the profile |  |  | 1.90 s ±5%, **1.24x** |

- tsb against tsc: **faster on** all 4 (1.48x to 2.07x).
- tsb against tsrs: **faster on** typescript-5.9 solution (no edit), typescript-5.9 solution (edited body) (1.07x to 1.10x); **slower on** typescript-5.9 solution (first run), typescript-5.9 solution (edited export) (1.51x to 1.61x).
- What the profile adds to tsb, on the source it was recorded on: 1.22x on typescript-5.9 solution (first run), 1.07x on typescript-5.9 solution (no edit), 1.16x on typescript-5.9 solution (edited body), 1.26x on typescript-5.9 solution (edited export).

From `benchmarks/results/20261223T0534Z-solution.json`.

<!-- end solution, small machine -->

<!-- begin solution, large machine -->

Not run yet.

<!-- end solution, large machine -->

## Memory and CPU time

From the same runs as the checking tables. Peak memory is the most the process had resident. CPU time counts all threads.

<!-- begin memory, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `69256bc`, 2026-12-23 05:21 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 MiB / 22 MiB | 15 MiB / 15 MiB | 12 MiB / 13 MiB |
| errors | 27 MiB / 30 MiB | 17 MiB / 19 MiB | 15 MiB / 17 MiB |
| modules | 61 MiB / 65 MiB | 35 MiB / 38 MiB | 40 MiB / 48 MiB |
| types-react | 90 MiB / 103 MiB | 46 MiB / 55 MiB | 57 MiB / 74 MiB |
| types-node | 70 MiB / 82 MiB | 40 MiB / 45 MiB | 50 MiB / 54 MiB |
| openapi-types | 105 MiB / 109 MiB | 59 MiB / 63 MiB | 77 MiB / 92 MiB |
| typescript-5.9 | 235 MiB / 280 MiB | 117 MiB / 138 MiB | 179 MiB / 200 MiB |
| typescript-5.9, tsb without the profile |  |  | 180 MiB / 202 MiB |
| hono | 132 MiB / 182 MiB | 74 MiB / 99 MiB | 99 MiB / 121 MiB |
| hono-spec | 343 MiB / 435 MiB | 167 MiB / 211 MiB | 293 MiB / 333 MiB |
| query-core | 261 MiB / 306 MiB | 125 MiB / 144 MiB | 199 MiB / 211 MiB |
| react-query | 244 MiB / 290 MiB | 123 MiB / 144 MiB | 197 MiB / 206 MiB |
| next-commerce | 130 MiB / 154 MiB | 66 MiB / 82 MiB | 108 MiB / 136 MiB |
| zod | 505 MiB / 690 MiB | 193 MiB / 254 MiB | 389 MiB / 469 MiB |
| trpc | 431 MiB / 539 MiB | 209 MiB / 256 MiB | 376 MiB / 434 MiB |
| effect (3 runs) | 1.04 GiB / 1.25 GiB | 531 MiB / 608 MiB | 909 MiB / 993 MiB |
| type-fest (3 runs) | - / 4.97 GiB | - / 1.39 GiB | - / 2.35 GiB |

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 28 ms / 29 ms | 11 ms / 16 ms | 9 ms / 13 ms |
| errors | 49 ms / 102 ms | 16 ms / 30 ms | 17 ms / 26 ms |
| modules | 268 ms / 329 ms | 80 ms / 95 ms | 134 ms / 146 ms |
| types-react | 429 ms / 740 ms | 131 ms / 167 ms | 220 ms / 311 ms |
| types-node | 335 ms / 593 ms | 97 ms / 132 ms | 148 ms / 176 ms |
| openapi-types | 502 ms / 728 ms | 147 ms / 172 ms | 241 ms / 263 ms |
| typescript-5.9 | 2.23 s / 3.51 s | 866 ms / 999 ms | 1.32 s / 1.61 s |
| typescript-5.9, tsb without the profile |  |  | 1.73 s / 1.96 s |
| hono | 801 ms / 1.61 s | 251 ms / 347 ms | 393 ms / 539 ms |
| hono-spec | 2.66 s / 5.04 s | 869 ms / 1.03 s | 1.44 s / 1.86 s |
| query-core | 1.71 s / 2.96 s | 552 ms / 589 ms | 845 ms / 1.00 s |
| react-query | 1.54 s / 2.70 s | 517 ms / 580 ms | 856 ms / 949 ms |
| next-commerce | 573 ms / 1.39 s | 194 ms / 298 ms | 355 ms / 525 ms |
| zod | 4.17 s / 7.28 s | 1.19 s / 1.57 s | 2.08 s / 2.65 s |
| trpc | 2.89 s / 5.66 s | 964 ms / 1.22 s | 1.59 s / 2.05 s |
| effect (3 runs) | 10.81 s / 16.62 s | 3.97 s / 4.67 s | 6.27 s / 7.40 s |
| type-fest (3 runs) | - / 48.70 s | - / 7.96 s | - / 15.98 s |

From `benchmarks/results/20261223T0521Z-check.json` and `benchmarks/results/20261223T0536Z-type-fest.json`.

<!-- end memory, small machine -->

<!-- begin memory, large machine -->

Not run yet.

<!-- end memory, large machine -->

## Stages

`benchmarks/micro.py` times one stage against the reference's Go code for it, on one thread, with files already in
memory. It gives a ratio only when both sides produce the same tokens, or the same tree (kind, start and end of every
node). Both stages match on all 994 files.

This is a quick look, not a baseline: one process, best of 3 rounds, tsb at `8f070ab`, on the 4-CPU machine below. The
reference's time includes its garbage collection.

| Stage | Files | tsb | reference | tsb faster by |
| --- | --- | ---: | ---: | ---: |
| lex | TypeScript 5.9 compiler, 9.9 MB | 388 MB/s | 300 MB/s | 1.29x |
| lex | declaration files, 6.8 MB | 687 MB/s | 424 MB/s | 1.62x |
| lex | TSX, 5.0 MB | 282 MB/s | 241 MB/s | 1.17x |
| parse | TypeScript 5.9 compiler, 9.9 MB | 71 MB/s | 63 MB/s | 1.14x |
| parse | declaration files, 6.8 MB | 111 MB/s | 89 MB/s | 1.25x |
| parse | TSX, 5.0 MB | 44 MB/s | 31 MB/s | 1.43x |

## Projects

`benchmarks/corpora.json` pins every project to a commit and its dependencies to a lockfile or exact versions.
`benchmarks/expected/<project>.json` records what `tsc` 7.1.2 reports: files, lines, types and every error.

Two projects are too big for a small machine and are skipped unless named. `type-fest` creates 6.4 million types on one
thread and 9.2 million with four checkers, which takes `tsc` 5 GB. `vscode` is VS Code's `src`: 12,834 files and 5.1
million lines, and 10 GB. It reports errors about Electron, whose types its own build downloads and this setup doesn't.
It has no recorded result yet.

Some configurations need a small change to run under TypeScript 7, such as dropping `baseUrl`. The change is in
`corpora.json`, and every compiler gets the same one. Building turns `allowImportingTsExtensions` off, which TypeScript
allows only without JavaScript output; tRPC and TanStack Query then report one error for it (TS5097), and still build.

## Run it yourself

```sh
benchmarks/all.sh                                          # builds tsb and fills in every table for this machine
TSB=path/to/tsb BUILD="how it was built" benchmarks/all.sh # the same with a given binary of this commit

python3 -I benchmarks/corpora.py list                      # projects and where their tsconfig is
python3 -I benchmarks/corpora.py fetch                     # into ~/ref/corpora, about a minute and 4 GB
python3 -I benchmarks/run.py zod hono --label my-change    # tsc, tsrs and build/tsb, both modes
python3 -I benchmarks/run.py zod --compilers tsc,tsb --modes single --runs 3 --no-save
python3 -I benchmarks/run.py --scenario solution --modes parallel
tools/parse_oracle/build.sh                                # once, installs Go for the next line
python3 -I benchmarks/micro.py lex parse                   # single stages against the reference's code
```

Results are saved to `benchmarks/results/` with every sample, the machine, versions, binary hashes, commands and phase
times. `--publish FILE` replaces the tables here with those of a results file.
