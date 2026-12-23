# Benchmarks

tsb against Microsoft's `tsc` 7.1.2 and tsrs 7.1.0, the Rust port of the same compiler, on pinned versions of real
projects. **tsb was faster than `tsc` in every row on both machines, by 1.4 to 6.7 times. Against tsrs it was level in half
of the rows, behind in most of the others, and it needs more memory.** A row counts only when the outputs were the same as
`tsc`'s. "Level" means that the lead is at most 5%, or no larger than the "±" of either compiler in that row.

| 4 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.02x to 2.56x as fast | none | 10 | 5, by 1.11x to 1.18x |
| Checking, four checkers, 16 projects | 1.75x to 4.13x as fast | none | 9 | 6, by 1.10x to 1.30x |
| Building, 5 projects | 2.99x to 4.34x as fast | 1, by 1.20x | 2 | 2, by 1.25x and 1.32x |
| `--incremental`, 5 projects in 4 steps | 2.61x to 6.66x as fast | 4, by 1.17x to 1.53x | 8 | 8, by 1.11x to 1.50x |
| `-b` on TypeScript 5.9, 4 steps | 1.64x to 2.89x as fast | 1, by 1.44x | 3 | none |

| 16 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 1.95x to 2.60x as fast | none | 7 | 8, by 1.08x to 1.20x |
| Checking, four checkers, 16 projects and VS Code | 1.39x to 3.24x as fast | none | 10 | 6, by 1.12x to 1.22x |
| Building, 5 projects | 2.47x to 3.35x as fast | 1, by 1.07x | 1 | 3, by 1.12x to 1.27x |
| `--incremental`, 5 projects in 4 steps | 2.38x to 5.34x as fast | 5, by 1.16x to 1.60x | 9 | 6, by 1.10x to 1.30x |
| `-b` on TypeScript 5.9, 4 steps | 1.64x to 2.38x as fast | 1, by 1.39x | 3 | none |

Both machines timed the same tsb, which `tools/release.sh` built from `976fde0`. **Its profile was recorded on TypeScript's
own compiler, so TypeScript 5.9 was also timed with the plain build of README.md, which has no profile.** On that project the
plain build was 1.77x to 2.67x as fast as `tsc` when checking and building, 1.79x to 4.19x with `--incremental` and 1.53x to
2.65x with `-b`. The other projects aren't in the profile, and were timed only with the profile-guided build.

## Where tsb is ahead of tsrs, level and behind

- **Ahead: `--incremental` when nothing changed**, by 1.16x to 1.60x on zod, tRPC, Hono and TanStack Query. On TypeScript 5.9
  that step is level. With 16 CPUs, Hono is also ahead after an edited function body, by 1.29x.
- **Ahead in two rows of TypeScript 5.9, the project in the profile.** Building it takes 714 ms against 854 with 4 CPUs, and 811
  against 870 with 16. The plain build is only level there. `-b` after an edited function body is ahead by 1.44x and 1.39x,
  and by 1.32x and 1.28x with the plain build.
- **Level: 36 of the 61 rows of checking.** Level isn't equal: tsrs had the lower median in 25 of the 36.
- **Behind when checking**, by up to 1.30x. On both machines these are zod, tRPC, `hono-spec` and `types-react` with one
  thread, and tRPC and TanStack Query with four checkers. **On VS Code, tsb needs 9.84 s and tsrs 8.78, which is 1.12x**;
  `tsc` needs 28.5.
- **Behind when building** tRPC and `query-core`, by 1.25x to 1.32x with 4 CPUs and by 1.25x to 1.27x with 16. With 16 CPUs
  Hono is behind too, by 1.12x.
- **Furthest behind: `--incremental` after an edited function body** on tRPC and `query-core`, by 1.44x to 1.50x with 4 CPUs
  and by 1.14x to 1.30x with 16.
- On type-fest the two can't be compared, because tsrs created 37% of `tsc`'s types there.

**tsb needs more memory than tsrs almost everywhere:**

| Peak memory of tsb against tsrs | 4 logical CPUs | 16 logical CPUs |
| --- | --- | --- |
| Checking, one thread | more on all 15, by 1.19x to 1.66x | more on all 15, by 1.21x to 1.67x |
| Checking, four checkers | more on all 15, by 1.21x to 1.83x | more on all 16, by 1.53x to 2.54x |
| Building | more on all 5, by 1.27x to 1.44x | more on all 5, by 1.46x to 1.74x |
| `--incremental` | less in 2, by 1.09x and 1.23x; level in 1; more in 17, by 1.26x to 2.04x | level in 1; more in 19, by 1.17x to 2.09x |
| `-b` | more in all 4, by 1.26x to 2.18x | more in all 4, by 1.34x to 2.89x |

VS Code takes 5.19 GiB with tsb, 2.63 with tsrs and 7.32 with `tsc`.

**Against `tsc`, tsb loses only on memory.** With one thread it needs less on every project. With four checkers it
needs as much or less on every project with 4 CPUs, but with 16 CPUs it needs 1.10x to 1.73x as much on the 8 smallest, all of
them below 200 MiB. There it also needs up to 1.46x as much with `--incremental`, and up to 1.43x with `-b`.

Each section below lists, under its tables, the projects on which tsb is ahead, level and behind.

## What counts as a result

A speed ratio appears only when both compilers did the same work:

- They exit with the same code and report the same errors at the same positions.
- Where files are written, every file of every timed run has the same bytes as `tsc`'s.
- When checking and building, they also load the same number of files and lines, and tsb creates exactly as many types and
  instantiations as `tsc`. Otherwise a project without errors would reward skipping checks. tsrs leaves out a few types on
  most projects, so for tsrs 80% of them are enough. Its missing types are never a reason to hide a row that it wins.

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
  can look better than unseen code would. So the row under each of theirs times the plain build that README.md describes,
  of the same commit. It has no profile, and it keeps the frame pointers that `tools/release.sh` leaves out, which cost
  about 3%. No other project here is in the profile.
- `tsc` is the native binary from the npm package, called directly. Its garbage collector runs on other cores even with
  `--singleThreaded`, so its CPU time is higher than its wall time there.
- tsrs runs in its default mode, which follows `tsc`'s order of work. With `--fast` it was up to 1.4x faster still with
  four checkers (`benchmarks/results/20261222T2345Z-baseline.json`).
- With `--singleThreaded`, tsrs also gets `RAYON_NUM_THREADS=1` and tsb gets `BLOOD_THREADS=1`, so their parsers use one
  thread too.
- The machines are virtual and have no hardware counters, so there are no instruction counts. The one with 4 CPUs
  got slower for minutes at a time while nothing else ran on it, so "±" is often above 10% there.
- `--incremental`, `-b` and type-fest were timed twice on that machine, because `tsc` and tsrs had taken up to twice their usual
  time for `-b`. The tables show the second try. The first is in `benchmarks/results/20261223T*-first-try.json`. For
  `--incremental` it was no slower than the second, and 5 of the 20 rows fall on the other side of the line between level and
  not. In the first try of `-b`, tsb was behind tsrs when nothing had changed: 45 ms against 32.

## Checking

`--noEmit` on every project: read, parse, bind and check, then report errors. The outputs compared are the errors. VS
Code runs only on the large machine, because it needs 10 GB, and only with four checkers, which is the default.

<!-- begin check, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `976fde0`, 2026-12-23 20:46 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 6.1 ms | 4.3 ms | 3.6 ms |
| Program | 26.8 MB | 35.1 MB | 24.5 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 22 ms ±9% | 11 ms ±8%, **2.03x** | 11 ms ±13%, **2.02x** |
| errors | 41 ms ±5% | 18 ms ±13%, **2.28x** | 17 ms ±17%, **2.45x** |
| modules | 222 ms ±8% | 88 ms ±13%, **2.52x** | 88 ms ±12%, **2.52x** |
| types-react | 349 ms ±4% | 117 ms ±12%, **2.99x** | 137 ms ±8%, **2.54x** |
| types-node | 262 ms ±14% | 108 ms ±15%, **2.43x** | 105 ms ±20%, **2.49x** |
| openapi-types | 393 ms ±6% | 159 ms ±21%, **2.46x** | 162 ms ±12%, **2.43x** |
| typescript-5.9 | 2.01 s ±2% | 880 ms ±7%, **2.29x** | 926 ms ±5%, **2.17x** |
| typescript-5.9, plain build |  |  | 1.11 s ±7%, **1.81x** |
| hono | 611 ms ±6% | 246 ms ±8%, **2.49x** | 280 ms ±8%, **2.18x** |
| hono-spec | 2.18 s ±6% | 920 ms ±6%, **2.37x** | 1.02 s ±8%, **2.15x** |
| query-core | 1.45 s ±16% | 586 ms ±9%, **2.47x** | 566 ms ±10%, **2.56x** |
| react-query | 1.33 s ±11% | 547 ms ±7%, **2.43x** | 617 ms ±14%, **2.16x** |
| next-commerce | 491 ms ±3% | 198 ms ±3%, **2.48x** | 214 ms ±11%, **2.29x** |
| zod | 3.76 s ±11% | 1.32 s ±11%, **2.84x** | 1.48 s ±9%, **2.55x** |
| trpc | 2.36 s ±3% | 963 ms ±7%, **2.45x** | 1.10 s ±7%, **2.15x** |
| effect (3 runs) | 9.52 s ±1% | 4.27 s ±3%, **2.23x** | 4.28 s ±4%, **2.22x** |

- tsb against tsc: **faster on** all 15 (2.02x to 2.56x).
- tsb against tsrs: level on hello, errors, modules, types-node, openapi-types, typescript-5.9, query-core, react-query, next-commerce, effect; **slower on** types-react, hono, hono-spec, zod, trpc (1.11x to 1.18x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.20x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 4 + 10 | 3 + 4 | 4 + 3 |
| errors | 11 + 20 | 6 + 7 | 6 + 6 |
| modules | 49 + 144 | 20 + 59 | 29 + 68 |
| types-react | 80 + 257 | 27 + 91 | 38 + 122 |
| types-node | 81 + 173 | 27 + 67 | 33 + 68 |
| openapi-types | 144 + 238 | 51 + 87 | 51 + 96 |
| typescript-5.9 | 333 + 1609 | 162 + 683 | 176 + 706 |
| typescript-5.9, plain build |  |  | 206 + 901 |
| hono | 164 + 352 | 63 + 160 | 72 + 235 |
| hono-spec | 344 + 1831 | 135 + 706 | 163 + 892 |
| query-core | 363 + 965 | 134 + 348 | 164 + 438 |
| react-query | 404 + 823 | 226 + 372 | 232 + 434 |
| next-commerce | 210 + 240 | 101 + 90 | 106 + 105 |
| zod | 381 + 3530 | 139 + 1139 | 181 + 1233 |
| trpc | 706 + 1549 | 295 + 623 | 325 + 738 |
| effect (3 runs) | 982 + 8645 | 462 + 3761 | 467 + 3804 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 23 ms ±4% | 13 ms ±7%, **1.73x** | 13 ms ±14%, **1.75x** |
| errors | 39 ms ±9% | 18 ms ±11%, **2.13x** | 17 ms ±12%, **2.37x** |
| modules | 199 ms ±4% | 78 ms ±8%, **2.54x** | 86 ms ±10%, **2.30x** |
| types-react | 299 ms ±4% | 93 ms ±7%, **3.21x** | 87 ms ±10%, **3.45x** |
| types-node | 184 ms ±8% | 52 ms ±10%, **3.52x** | 53 ms ±14%, **3.46x** |
| openapi-types | 327 ms ±4% | 98 ms ±12%, **3.35x** | 105 ms ±26%, **3.10x** |
| typescript-5.9 | 1.19 s ±4% | 407 ms ±6%, **2.93x** | 425 ms ±7%, **2.81x** |
| typescript-5.9, plain build |  |  | 501 ms ±11%, **2.38x** |
| hono | 489 ms ±6% | 140 ms ±12%, **3.50x** | 156 ms ±13%, **3.13x** |
| hono-spec | 1.57 s ±8% | 414 ms ±26%, **3.80x** | 458 ms ±15%, **3.43x** |
| query-core | 840 ms ±5% | 186 ms ±13%, **4.51x** | 231 ms ±21%, **3.64x** |
| react-query | 894 ms ±11% | 217 ms ±12%, **4.13x** | 282 ms ±16%, **3.17x** |
| next-commerce | 487 ms ±7% | 134 ms ±16%, **3.64x** | 156 ms ±10%, **3.12x** |
| zod | 2.21 s ±6% | 480 ms ±14%, **4.61x** | 536 ms ±12%, **4.13x** |
| trpc | 1.62 s ±2% | 427 ms ±5%, **3.79x** | 519 ms ±6%, **3.12x** |
| effect (3 runs) | 5.38 s ±2% | 1.63 s ±9%, **3.30x** | 1.82 s ±1%, **2.96x** |
| type-fest (3 runs) | 13.35 s ±2% | 2.54 s ±4%, not comparable | 3.57 s ±2%, **3.74x** |

- tsb against tsc: **faster on** all 16 (1.75x to 4.13x).
- tsb against tsrs: level on hello, errors, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, zod; **slower on** modules, query-core, react-query, next-commerce, trpc, effect (1.10x to 1.30x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 6 + 10 | 2 + 3 | 6 + 4 |
| errors | 11 + 17 | 5 + 4 | 7 + 3 |
| modules | 57 + 140 | 18 + 46 | 22 + 52 |
| types-react | 65 + 200 | 20 + 68 | 36 + 65 |
| types-node | 56 + 117 | 13 + 28 | 17 + 28 |
| openapi-types | 138 + 174 | 37 + 50 | 47 + 50 |
| typescript-5.9 | 255 + 912 | 84 + 327 | 91 + 327 |
| typescript-5.9, plain build |  |  | 95 + 407 |
| hono | 121 + 328 | 35 + 81 | 35 + 116 |
| hono-spec | 260 + 1173 | 78 + 308 | 71 + 365 |
| query-core | 237 + 531 | 40 + 111 | 79 + 133 |
| react-query | 339 + 478 | 55 + 135 | 107 + 140 |
| next-commerce | 163 + 298 | 41 + 77 | 55 + 78 |
| zod | 221 + 1865 | 39 + 417 | 58 + 455 |
| trpc | 489 + 1099 | 85 + 315 | 164 + 333 |
| effect (3 runs) | 591 + 4418 | 124 + 1370 | 199 + 1407 |
| type-fest (3 runs) | 240 + 13045 | 37 + 2436 | 60 + 3602 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261223T2046Z-check.json` and `benchmarks/results/20261223T2110Z-type-fest.json`.

<!-- end check, small machine -->

<!-- begin check, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `976fde0`, 2026-12-23 20:48 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 6.9 ms | 4.7 ms | 3.8 ms |
| Program | 26.8 MB | 35.1 MB | 24.5 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 24 ms ±15% | 12 ms ±10%, **2.02x** | 11 ms ±8%, **2.07x** |
| errors | 44 ms ±12% | 17 ms ±5%, **2.64x** | 18 ms ±18%, **2.44x** |
| modules | 229 ms ±5% | 87 ms ±8%, **2.64x** | 92 ms ±9%, **2.49x** |
| types-react | 347 ms ±6% | 130 ms ±5%, **2.67x** | 154 ms ±13%, **2.25x** |
| types-node | 263 ms ±5% | 111 ms ±14%, **2.38x** | 117 ms ±20%, **2.25x** |
| openapi-types | 435 ms ±11% | 189 ms ±10%, **2.29x** | 186 ms ±10%, **2.34x** |
| typescript-5.9 | 2.18 s ±3% | 939 ms ±5%, **2.32x** | 1.02 s ±7%, **2.14x** |
| typescript-5.9, plain build |  |  | 1.23 s ±7%, **1.77x** |
| hono | 702 ms ±9% | 281 ms ±8%, **2.50x** | 308 ms ±12%, **2.28x** |
| hono-spec | 2.38 s ±3% | 951 ms ±7%, **2.51x** | 1.15 s ±6%, **2.08x** |
| query-core | 1.40 s ±4% | 560 ms ±6%, **2.50x** | 605 ms ±6%, **2.31x** |
| react-query | 1.33 s ±3% | 542 ms ±5%, **2.46x** | 599 ms ±7%, **2.22x** |
| next-commerce | 495 ms ±12% | 201 ms ±12%, **2.46x** | 237 ms ±7%, **2.09x** |
| zod | 3.66 s ±3% | 1.30 s ±4%, **2.81x** | 1.40 s ±8%, **2.60x** |
| trpc | 2.54 s ±3% | 1.10 s ±6%, **2.30x** | 1.30 s ±7%, **1.95x** |
| effect (3 runs) | 10.10 s ±1% | 4.37 s ±6%, **2.31x** | 4.48 s ±5%, **2.25x** |

- tsb against tsc: **faster on** all 15 (1.95x to 2.60x).
- tsb against tsrs: level on hello, errors, modules, types-node, openapi-types, hono, effect; **slower on** types-react, typescript-5.9, hono-spec, query-core, react-query, next-commerce, zod, trpc (1.08x to 1.20x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.21x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 4 + 11 | 2 + 3 | 3 + 3 |
| errors | 11 + 20 | 4 + 6 | 6 + 7 |
| modules | 48 + 169 | 21 + 63 | 29 + 74 |
| types-react | 82 + 269 | 28 + 113 | 31 + 124 |
| types-node | 73 + 177 | 32 + 76 | 36 + 90 |
| openapi-types | 149 + 265 | 50 + 108 | 53 + 108 |
| typescript-5.9 | 366 + 1796 | 165 + 777 | 215 + 860 |
| typescript-5.9, plain build |  |  | 193 + 957 |
| hono | 160 + 401 | 70 + 162 | 93 + 245 |
| hono-spec | 342 + 2004 | 162 + 785 | 178 + 883 |
| query-core | 328 + 1026 | 134 + 401 | 147 + 479 |
| react-query | 376 + 854 | 175 + 337 | 191 + 415 |
| next-commerce | 242 + 271 | 105 + 112 | 116 + 110 |
| zod | 301 + 3497 | 133 + 1317 | 149 + 1303 |
| trpc | 721 + 1690 | 304 + 672 | 450 + 906 |
| effect (3 runs) | 986 + 9285 | 477 + 4247 | 478 + 4174 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 24 ms ±13% | 17 ms ±5%, **1.40x** | 17 ms ±7%, **1.39x** |
| errors | 44 ms ±18% | 23 ms ±10%, **1.90x** | 21 ms ±5%, **2.05x** |
| modules | 244 ms ±14% | 93 ms ±24%, **2.61x** | 97 ms ±9%, **2.51x** |
| types-react | 289 ms ±3% | 95 ms ±10%, **3.04x** | 107 ms ±14%, **2.70x** |
| types-node | 172 ms ±8% | 63 ms ±11%, **2.74x** | 66 ms ±8%, **2.58x** |
| openapi-types | 358 ms ±5% | 121 ms ±20%, **2.96x** | 128 ms ±9%, **2.81x** |
| typescript-5.9 | 1.21 s ±7% | 465 ms ±5%, **2.59x** | 491 ms ±11%, **2.46x** |
| typescript-5.9, plain build |  |  | 604 ms ±9%, **2.00x** |
| hono | 444 ms ±5% | 164 ms ±6%, **2.70x** | 173 ms ±10%, **2.57x** |
| hono-spec | 1.31 s ±6% | 408 ms ±12%, **3.21x** | 470 ms ±7%, **2.79x** |
| query-core | 662 ms ±4% | 182 ms ±8%, **3.63x** | 223 ms ±9%, **2.97x** |
| react-query | 655 ms ±3% | 203 ms ±8%, **3.23x** | 228 ms ±10%, **2.88x** |
| next-commerce | 435 ms ±7% | 147 ms ±12%, **2.97x** | 146 ms ±11%, **2.99x** |
| zod | 2.12 s ±7% | 575 ms ±7%, **3.68x** | 653 ms ±12%, **3.24x** |
| trpc | 1.35 s ±5% | 443 ms ±9%, **3.04x** | 520 ms ±7%, **2.59x** |
| effect (3 runs) | 4.96 s ±5% | 1.68 s ±2%, **2.96x** | 1.75 s ±4%, **2.84x** |
| type-fest (3 runs) | 11.43 s ±6% | 3.43 s ±13%, not comparable | 4.46 s ±2%, **2.56x** |
| vscode (3 runs) | 28.52 s ±4% | 8.78 s ±5%, **3.25x** | 9.84 s ±8%, **2.90x** |

- tsb against tsc: **faster on** all 17 (1.39x to 3.24x).
- tsb against tsrs: level on hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, next-commerce, effect; **slower on** hono-spec, query-core, react-query, zod, trpc, vscode (1.12x to 1.22x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.23x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 6 + 8 | 2 + 6 | 14 + 5 |
| errors | 17 + 16 | 8 + 5 | 11 + 4 |
| modules | 52 + 168 | 23 + 59 | 41 + 81 |
| types-react | 64 + 217 | 21 + 58 | 37 + 82 |
| types-node | 43 + 125 | 15 + 49 | 21 + 38 |
| openapi-types | 136 + 212 | 45 + 71 | 71 + 67 |
| typescript-5.9 | 178 + 1043 | 75 + 336 | 95 + 412 |
| typescript-5.9, plain build |  |  | 99 + 524 |
| hono | 97 + 328 | 38 + 90 | 42 + 127 |
| hono-spec | 160 + 1087 | 45 + 296 | 54 + 381 |
| query-core | 184 + 437 | 38 + 122 | 76 + 152 |
| react-query | 171 + 397 | 43 + 121 | 53 + 144 |
| next-commerce | 116 + 295 | 38 + 95 | 48 + 141 |
| zod | 156 + 2037 | 36 + 488 | 59 + 591 |
| trpc | 235 + 972 | 59 + 321 | 105 + 381 |
| effect (3 runs) | 317 + 4455 | 97 + 1511 | 105 + 1653 |
| type-fest (3 runs) | 234 + 12811 | 56 + 3674 | 64 + 5507 |
| vscode (3 runs) | 3850 + 23884 | 524 + 7876 | 1082 + 9027 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261223T2048Z-check-16cpu.json` and `benchmarks/results/20261223T2104Z-type-fest-16cpu.json` and `benchmarks/results/20261223T2105Z-vscode-16cpu.json`.

<!-- end check, large machine -->

## Building with declarations and maps

The same with files written: JavaScript, `.d.ts`, and source maps for both, with four checkers. The outputs compared are the errors and every
file written.

<!-- begin build, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `976fde0`, 2026-12-23 20:56 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.35 s ±4% | 556 ms ±14%, **4.23x** | 542 ms ±5%, **4.34x** |
| trpc | 1.74 s ±6% | 468 ms ±5%, **3.72x** | 583 ms ±7%, **2.99x** |
| hono | 555 ms ±4% | 171 ms ±9%, **3.24x** | 176 ms ±9%, **3.15x** |
| query-core | 877 ms ±8% | 201 ms ±12%, **4.37x** | 264 ms ±13%, **3.31x** |
| typescript-5.9 | 2.24 s ±8% | 854 ms ±14%, **2.63x** | 714 ms ±9%, **3.15x** |
| typescript-5.9, plain build |  |  | 839 ms ±16%, **2.67x** |

- tsb against tsc: **faster on** all 5 (2.99x to 4.34x).
- tsb against tsrs: **faster on** typescript-5.9 (1.20x); level on zod, hono; **slower on** trpc, query-core (1.25x to 1.32x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** all 5 (1.38x to 2.00x).
- Peak memory of tsb against tsrs: **more on** all 5 (1.27x to 1.44x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 224 + 1872 + 258 | 39 + 388 + 76 | 62 + 473 + 46 |
| trpc | 503 + 947 + 150 | 87 + 286 + 70 | 155 + 335 + 63 |
| hono | 122 + 355 + 72 | 40 + 95 + 28 | 39 + 108 + 29 |
| query-core | 226 + 505 + 73 | 37 + 106 + 35 | 91 + 115 + 21 |
| typescript-5.9 | 293 + 1015 + 1128 | 69 + 334 + 467 | 90 + 355 + 277 |
| typescript-5.9, plain build |  |  | 78 + 406 + 318 |

From `benchmarks/results/20261223T2056Z-build.json`.

<!-- end build, small machine -->

<!-- begin build, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `976fde0`, 2026-12-23 20:57 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.20 s ±4% | 596 ms ±9%, **3.70x** | 658 ms ±12%, **3.35x** |
| trpc | 1.50 s ±7% | 469 ms ±5%, **3.20x** | 589 ms ±9%, **2.55x** |
| hono | 517 ms ±4% | 176 ms ±7%, **2.93x** | 198 ms ±10%, **2.61x** |
| query-core | 762 ms ±7% | 210 ms ±4%, **3.64x** | 266 ms ±10%, **2.86x** |
| typescript-5.9 | 2.00 s ±2% | 870 ms ±3%, **2.30x** | 811 ms ±4%, **2.47x** |
| typescript-5.9, plain build |  |  | 904 ms ±5%, **2.21x** |

- tsb against tsc: **faster on** all 5 (2.47x to 3.35x).
- tsb against tsrs: **faster on** typescript-5.9 (1.07x); level on zod; **slower on** trpc, hono, query-core (1.12x to 1.27x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.11x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** zod, trpc, query-core, typescript-5.9 (1.06x to 1.54x); level on hono.
- Peak memory of tsb against tsrs: **more on** all 5 (1.46x to 1.74x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 171 + 1798 + 138 | 52 + 498 + 49 | 58 + 528 + 49 |
| trpc | 245 + 1045 + 156 | 67 + 323 + 45 | 109 + 419 + 68 |
| hono | 97 + 307 + 51 | 38 + 96 + 30 | 58 + 141 + 30 |
| query-core | 151 + 495 + 50 | 38 + 139 + 25 | 63 + 172 + 27 |
| typescript-5.9 | 197 + 922 + 803 | 73 + 381 + 432 | 100 + 388 + 268 |
| typescript-5.9, plain build |  |  | 94 + 515 + 304 |

From `benchmarks/results/20261223T2057Z-build-16cpu.json`.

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

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `976fde0`, 2026-12-23 21:06 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.17 s ±6% | 466 ms ±10%, **4.66x** | 564 ms ±8%, **3.85x** |
| zod (no edit) | 278 ms ±5% | 55 ms ±8%, **5.06x** | 47 ms ±12%, **5.90x** |
| zod (edited body) | 310 ms ±3% | 74 ms ±7%, **4.18x** | 86 ms ±20%, **3.63x** |
| zod (edited export) | 1.96 s ±7% | 447 ms ±8%, **4.39x** | 512 ms ±5%, **3.84x** |
| trpc (first run) | 1.87 s ±10% | 494 ms ±12%, **3.78x** | 578 ms ±12%, **3.23x** |
| trpc (no edit) | 701 ms ±8% | 145 ms ±6%, **4.84x** | 114 ms ±7%, **6.17x** |
| trpc (edited body) | 965 ms ±21% | 177 ms ±12%, **5.45x** | 265 ms ±18%, **3.64x** |
| trpc (edited export) | 2.03 s ±12% | 565 ms ±9%, **3.59x** | 657 ms ±18%, **3.09x** |
| hono (first run) | 617 ms ±10% | 180 ms ±12%, **3.42x** | 187 ms ±8%, **3.30x** |
| hono (no edit) | 201 ms ±7% | 61 ms ±17%, **3.31x** | 40 ms ±15%, **5.06x** |
| hono (edited body) | 181 ms ±14% | 63 ms ±24%, **2.88x** | 59 ms ±9%, **3.09x** |
| hono (edited export) | 478 ms ±6% | 134 ms ±5%, **3.56x** | 149 ms ±10%, **3.21x** |
| query-core (first run) | 875 ms ±14% | 204 ms ±6%, **4.29x** | 264 ms ±11%, **3.32x** |
| query-core (no edit) | 305 ms ±4% | 59 ms ±4%, **5.19x** | 46 ms ±6%, **6.66x** |
| query-core (edited body) | 328 ms ±4% | 71 ms ±13%, **4.60x** | 103 ms ±17%, **3.19x** |
| query-core (edited export) | 814 ms ±3% | 189 ms ±10%, **4.30x** | 224 ms ±15%, **3.63x** |
| typescript-5.9 (first run) | 1.23 s ±6% | 419 ms ±13%, **2.94x** | 470 ms ±7%, **2.62x** |
| typescript-5.9 (first run), plain build |  |  | 508 ms ±4%, **2.42x** |
| typescript-5.9 (no edit) | 282 ms ±7% | 74 ms ±5%, **3.83x** | 65 ms ±17%, **4.33x** |
| typescript-5.9 (no edit), plain build |  |  | 67 ms ±15%, **4.19x** |
| typescript-5.9 (edited body) | 391 ms ±6% | 111 ms ±13%, **3.51x** | 126 ms ±13%, **3.10x** |
| typescript-5.9 (edited body), plain build |  |  | 145 ms ±7%, **2.70x** |
| typescript-5.9 (edited export) | 1.24 s ±10% | 482 ms ±17%, **2.57x** | 474 ms ±11%, **2.61x** |
| typescript-5.9 (edited export), plain build |  |  | 565 ms ±9%, **2.19x** |

- tsb against tsc: **faster on** all 20 (2.61x to 6.66x).
- tsb against tsrs: **faster on** zod (no edit), trpc (no edit), hono (no edit), query-core (no edit) (1.17x to 1.53x); level on zod (edited body), trpc (edited export), hono (first run), hono (edited body), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export); **slower on** zod (first run), zod (edited export), trpc (first run), trpc (edited body), hono (edited export), query-core (first run), query-core (edited body), query-core (edited export) (1.11x to 1.50x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.08x on typescript-5.9 (first run), 1.03x on typescript-5.9 (no edit), 1.15x on typescript-5.9 (edited body), 1.19x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** zod (first run), zod (no edit), zod (edited export), trpc (first run), trpc (no edit), trpc (edited export), hono (first run), hono (no edit), hono (edited export), query-core (first run), query-core (no edit), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited export) (1.22x to 2.28x); level on trpc (edited body), typescript-5.9 (no edit); **more on** zod (edited body), hono (edited body), query-core (edited body), typescript-5.9 (edited body) (1.11x to 1.21x).
- Peak memory of tsb against tsrs: **less on** trpc (no edit), query-core (no edit) (1.09x to 1.23x); level on hono (no edit); **more on** zod (first run), zod (no edit), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (edited body), hono (edited export), query-core (first run), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.26x to 2.04x).

From `benchmarks/results/20261223T2106Z-incremental.json`.

<!-- end incremental, small machine -->

<!-- begin incremental, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `976fde0`, 2026-12-23 20:59 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.08 s ±3% | 531 ms ±5%, **3.91x** | 585 ms ±2%, **3.55x** |
| zod (no edit) | 198 ms ±3% | 60 ms ±9%, **3.33x** | 42 ms ±8%, **4.77x** |
| zod (edited body) | 218 ms ±17% | 76 ms ±8%, **2.87x** | 74 ms ±27%, **2.96x** |
| zod (edited export) | 1.87 s ±9% | 559 ms ±6%, **3.35x** | 561 ms ±17%, **3.34x** |
| trpc (first run) | 1.59 s ±4% | 474 ms ±9%, **3.35x** | 581 ms ±5%, **2.73x** |
| trpc (no edit) | 392 ms ±5% | 85 ms ±12%, **4.60x** | 73 ms ±13%, **5.34x** |
| trpc (edited body) | 466 ms ±8% | 103 ms ±3%, **4.52x** | 134 ms ±13%, **3.48x** |
| trpc (edited export) | 1.70 s ±6% | 519 ms ±7%, **3.27x** | 617 ms ±10%, **2.75x** |
| hono (first run) | 489 ms ±7% | 170 ms ±19%, **2.88x** | 192 ms ±12%, **2.54x** |
| hono (no edit) | 154 ms ±10% | 60 ms ±21%, **2.57x** | 37 ms ±29%, **4.11x** |
| hono (edited body) | 173 ms ±9% | 75 ms ±7%, **2.29x** | 58 ms ±8%, **2.97x** |
| hono (edited export) | 443 ms ±9% | 160 ms ±11%, **2.76x** | 180 ms ±14%, **2.46x** |
| query-core (first run) | 767 ms ±7% | 216 ms ±12%, **3.56x** | 240 ms ±7%, **3.19x** |
| query-core (no edit) | 217 ms ±6% | 63 ms ±8%, **3.46x** | 47 ms ±5%, **4.57x** |
| query-core (edited body) | 256 ms ±5% | 70 ms ±13%, **3.66x** | 80 ms ±12%, **3.20x** |
| query-core (edited export) | 687 ms ±4% | 202 ms ±19%, **3.41x** | 215 ms ±9%, **3.19x** |
| typescript-5.9 (first run) | 1.21 s ±10% | 444 ms ±9%, **2.72x** | 504 ms ±5%, **2.40x** |
| typescript-5.9 (first run), plain build |  |  | 673 ms ±9%, **1.79x** |
| typescript-5.9 (no edit) | 230 ms ±11% | 88 ms ±8%, **2.61x** | 80 ms ±21%, **2.87x** |
| typescript-5.9 (no edit), plain build |  |  | 92 ms ±13%, **2.50x** |
| typescript-5.9 (edited body) | 305 ms ±11% | 122 ms ±7%, **2.51x** | 128 ms ±14%, **2.38x** |
| typescript-5.9 (edited body), plain build |  |  | 165 ms ±17%, **1.85x** |
| typescript-5.9 (edited export) | 1.37 s ±8% | 504 ms ±19%, **2.71x** | 540 ms ±16%, **2.53x** |
| typescript-5.9 (edited export), plain build |  |  | 674 ms ±12%, **2.03x** |

- tsb against tsc: **faster on** all 20 (2.38x to 5.34x).
- tsb against tsrs: **faster on** zod (no edit), trpc (no edit), hono (no edit), hono (edited body), query-core (no edit) (1.16x to 1.60x); level on zod (edited body), zod (edited export), hono (first run), hono (edited export), query-core (first run), query-core (edited export), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export); **slower on** zod (first run), trpc (first run), trpc (edited body), trpc (edited export), query-core (edited body), typescript-5.9 (first run) (1.10x to 1.30x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.34x on typescript-5.9 (first run), 1.15x on typescript-5.9 (no edit), 1.29x on typescript-5.9 (edited body), 1.25x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** zod (first run), zod (edited export), trpc (first run), trpc (no edit), query-core (first run), query-core (no edit) (1.05x to 1.65x); level on zod (no edit), trpc (edited export), hono (no edit), query-core (edited export), typescript-5.9 (first run); **more on** zod (edited body), trpc (edited body), hono (first run), hono (edited body), hono (edited export), query-core (edited body), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.07x to 1.46x).
- Peak memory of tsb against tsrs: level on trpc (no edit); **more on** zod (first run), zod (no edit), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (no edit), hono (edited body), hono (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.17x to 2.09x).

From `benchmarks/results/20261223T2059Z-incremental-16cpu.json`.

<!-- end incremental, large machine -->

## Building a solution with `-b`

`-b` on TypeScript 5.9's own `src/`: 13 projects that refer to each other and write declarations, declaration maps and
build info. The steps are the same four, and the edited file is in `src/compiler`, on which 11 of the others depend. The
outputs compared are the errors and every file written, build info included.

<!-- begin solution, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `976fde0`, 2026-12-23 21:09 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.38 s ±2% | 990 ms ±5%, **2.41x** | 974 ms ±7%, **2.45x** |
| typescript-5.9 solution (first run), plain build |  |  | 1.17 s ±5%, **2.05x** |
| typescript-5.9 solution (no edit) | 32 ms ±6% | 20 ms ±3%, **1.60x** | 20 ms ±4%, **1.64x** |
| typescript-5.9 solution (no edit), plain build |  |  | 21 ms ±5%, **1.53x** |
| typescript-5.9 solution (edited body) | 439 ms ±10% | 218 ms ±6%, **2.01x** | 152 ms ±12%, **2.89x** |
| typescript-5.9 solution (edited body), plain build |  |  | 166 ms ±7%, **2.65x** |
| typescript-5.9 solution (edited export) | 2.62 s ±7% | 1.12 s ±8%, **2.33x** | 1.05 s ±4%, **2.49x** |
| typescript-5.9 solution (edited export), plain build |  |  | 1.17 s ±11%, **2.24x** |

- tsb against tsc: **faster on** all 4 (1.64x to 2.89x).
- tsb against tsrs: **faster on** typescript-5.9 solution (edited body) (1.44x); level on typescript-5.9 solution (first run), typescript-5.9 solution (no edit), typescript-5.9 solution (edited export).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.20x on typescript-5.9 solution (first run), 1.07x on typescript-5.9 solution (no edit), 1.09x on typescript-5.9 solution (edited body), 1.11x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** typescript-5.9 solution (first run) (1.36x); level on typescript-5.9 solution (no edit), typescript-5.9 solution (edited export); **more on** typescript-5.9 solution (edited body) (1.21x).
- Peak memory of tsb against tsrs: **more on** all 4 (1.26x to 2.18x).

From `benchmarks/results/20261223T2109Z-solution.json`.

<!-- end solution, small machine -->

<!-- begin solution, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `976fde0`, 2026-12-23 21:02 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.57 s ±8% | 1.26 s ±4%, **2.04x** | 1.22 s ±11%, **2.12x** |
| typescript-5.9 solution (first run), plain build |  |  | 1.43 s ±7%, **1.79x** |
| typescript-5.9 solution (no edit) | 45 ms ±9% | 30 ms ±15%, **1.48x** | 27 ms ±7%, **1.64x** |
| typescript-5.9 solution (no edit), plain build |  |  | 29 ms ±9%, **1.54x** |
| typescript-5.9 solution (edited body) | 411 ms ±8% | 241 ms ±21%, **1.70x** | 173 ms ±15%, **2.37x** |
| typescript-5.9 solution (edited body), plain build |  |  | 188 ms ±8%, **2.18x** |
| typescript-5.9 solution (edited export) | 2.69 s ±3% | 1.21 s ±13%, **2.23x** | 1.13 s ±11%, **2.38x** |
| typescript-5.9 solution (edited export), plain build |  |  | 1.30 s ±4%, **2.07x** |

- tsb against tsc: **faster on** all 4 (1.64x to 2.38x).
- tsb against tsrs: **faster on** typescript-5.9 solution (edited body) (1.39x); level on typescript-5.9 solution (first run), typescript-5.9 solution (no edit), typescript-5.9 solution (edited export).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9 solution (first run), 1.06x on typescript-5.9 solution (no edit), 1.09x on typescript-5.9 solution (edited body), 1.15x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.11x to 1.43x).
- Peak memory of tsb against tsrs: **more on** all 4 (1.34x to 2.89x).

From `benchmarks/results/20261223T2102Z-solution-16cpu.json`.

<!-- end solution, large machine -->

## Memory and CPU time

From the same runs as the checking tables. Peak memory is the most the process had resident. CPU time counts all threads.

<!-- begin memory, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `976fde0`, 2026-12-23 20:46 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 MiB / 22 MiB | 15 MiB / 15 MiB | 18 MiB / 23 MiB |
| errors | 27 MiB / 30 MiB | 17 MiB / 19 MiB | 21 MiB / 30 MiB |
| modules | 60 MiB / 65 MiB | 35 MiB / 38 MiB | 52 MiB / 67 MiB |
| types-react | 89 MiB / 106 MiB | 46 MiB / 55 MiB | 75 MiB / 92 MiB |
| types-node | 70 MiB / 83 MiB | 40 MiB / 45 MiB | 60 MiB / 68 MiB |
| openapi-types | 105 MiB / 109 MiB | 59 MiB / 63 MiB | 95 MiB / 114 MiB |
| typescript-5.9 | 233 MiB / 286 MiB | 117 MiB / 139 MiB | 193 MiB / 230 MiB |
| typescript-5.9, plain build |  |  | 197 MiB / 233 MiB |
| hono | 132 MiB / 182 MiB | 74 MiB / 99 MiB | 106 MiB / 145 MiB |
| hono-spec | 348 MiB / 435 MiB | 167 MiB / 211 MiB | 262 MiB / 327 MiB |
| query-core | 263 MiB / 305 MiB | 125 MiB / 144 MiB | 194 MiB / 217 MiB |
| react-query | 244 MiB / 294 MiB | 123 MiB / 144 MiB | 177 MiB / 220 MiB |
| next-commerce | 129 MiB / 154 MiB | 66 MiB / 82 MiB | 102 MiB / 145 MiB |
| zod | 511 MiB / 689 MiB | 193 MiB / 254 MiB | 289 MiB / 373 MiB |
| trpc | 421 MiB / 548 MiB | 209 MiB / 258 MiB | 291 MiB / 380 MiB |
| effect (3 runs) | 1.04 GiB / 1.25 GiB | 525 MiB / 604 MiB | 706 MiB / 732 MiB |
| type-fest (3 runs) | - / 4.96 GiB | - / 1.39 GiB | - / 1.74 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.11x to 1.77x).
- Peak memory of tsb against tsrs: **more on** all 15 (1.19x to 1.66x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** types-react, types-node, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, type-fest (1.06x to 2.85x); level on hello, errors, modules, openapi-types.
- Peak memory of tsb against tsrs: **more on** hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.21x to 1.83x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 28 ms / 32 ms | 11 ms / 17 ms | 11 ms / 16 ms |
| errors | 53 ms / 104 ms | 18 ms / 34 ms | 17 ms / 29 ms |
| modules | 292 ms / 335 ms | 88 ms / 102 ms | 88 ms / 106 ms |
| types-react | 459 ms / 789 ms | 117 ms / 191 ms | 137 ms / 194 ms |
| types-node | 354 ms / 602 ms | 108 ms / 144 ms | 105 ms / 141 ms |
| openapi-types | 512 ms / 715 ms | 159 ms / 173 ms | 162 ms / 180 ms |
| typescript-5.9 | 2.28 s / 3.49 s | 880 ms / 972 ms | 925 ms / 1.11 s |
| typescript-5.9, plain build |  |  | 1.11 s / 1.32 s |
| hono | 743 ms / 1.55 s | 246 ms / 342 ms | 280 ms / 379 ms |
| hono-spec | 2.64 s / 4.98 s | 918 ms / 1.11 s | 1.01 s / 1.31 s |
| query-core | 1.76 s / 3.09 s | 585 ms / 617 ms | 565 ms / 738 ms |
| react-query | 1.59 s / 3.03 s | 544 ms / 677 ms | 616 ms / 832 ms |
| next-commerce | 609 ms / 1.36 s | 198 ms / 298 ms | 214 ms / 340 ms |
| zod | 4.59 s / 7.74 s | 1.32 s / 1.57 s | 1.47 s / 1.70 s |
| trpc | 3.03 s / 5.46 s | 962 ms / 1.27 s | 1.10 s / 1.50 s |
| effect (3 runs) | 11.27 s / 17.50 s | 4.27 s / 4.83 s | 4.25 s / 5.35 s |
| type-fest (3 runs) | - / 47.13 s | - / 7.85 s | - / 10.85 s |

From `benchmarks/results/20261223T2046Z-check.json` and `benchmarks/results/20261223T2110Z-type-fest.json`.

<!-- end memory, small machine -->

<!-- begin memory, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `976fde0`, 2026-12-23 20:48 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 22 MiB / 23 MiB | 15 MiB / 16 MiB | 19 MiB / 40 MiB |
| errors | 27 MiB / 32 MiB | 17 MiB / 20 MiB | 22 MiB / 49 MiB |
| modules | 64 MiB / 66 MiB | 35 MiB / 41 MiB | 53 MiB / 96 MiB |
| types-react | 89 MiB / 105 MiB | 46 MiB / 59 MiB | 75 MiB / 128 MiB |
| types-node | 74 MiB / 83 MiB | 40 MiB / 51 MiB | 59 MiB / 102 MiB |
| openapi-types | 108 MiB / 111 MiB | 59 MiB / 65 MiB | 91 MiB / 150 MiB |
| typescript-5.9 | 250 MiB / 285 MiB | 117 MiB / 154 MiB | 195 MiB / 294 MiB |
| typescript-5.9, plain build |  |  | 199 MiB / 299 MiB |
| hono | 133 MiB / 180 MiB | 74 MiB / 110 MiB | 106 MiB / 198 MiB |
| hono-spec | 339 MiB / 438 MiB | 167 MiB / 226 MiB | 262 MiB / 406 MiB |
| query-core | 255 MiB / 293 MiB | 125 MiB / 159 MiB | 192 MiB / 292 MiB |
| react-query | 234 MiB / 280 MiB | 123 MiB / 159 MiB | 177 MiB / 284 MiB |
| next-commerce | 127 MiB / 159 MiB | 66 MiB / 96 MiB | 100 MiB / 181 MiB |
| zod | 494 MiB / 646 MiB | 193 MiB / 266 MiB | 290 MiB / 448 MiB |
| trpc | 421 MiB / 526 MiB | 209 MiB / 272 MiB | 290 MiB / 478 MiB |
| effect (3 runs) | 1.07 GiB / 1.23 GiB | 523 MiB / 622 MiB | 699 MiB / 954 MiB |
| type-fest (3 runs) | - / 4.50 GiB | - / 1.40 GiB | - / 1.91 GiB |
| vscode (3 runs) | - / 7.32 GiB | - / 2.63 GiB | - / 5.19 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.18x to 1.70x).
- Peak memory of tsb against tsrs: **more on** all 15 (1.21x to 1.67x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hono-spec, zod, trpc, effect, type-fest, vscode (1.08x to 2.36x); level on typescript-5.9, query-core, react-query; **more on** hello, errors, modules, types-react, types-node, openapi-types, hono, next-commerce (1.10x to 1.73x).
- Peak memory of tsb against tsrs: **more on** hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, vscode (1.53x to 2.54x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 34 ms / 39 ms | 12 ms / 28 ms | 12 ms / 26 ms |
| errors | 61 ms / 158 ms | 17 ms / 57 ms | 18 ms / 41 ms |
| modules | 315 ms / 465 ms | 87 ms / 146 ms | 92 ms / 134 ms |
| types-react | 448 ms / 896 ms | 130 ms / 220 ms | 154 ms / 234 ms |
| types-node | 339 ms / 877 ms | 111 ms / 194 ms | 117 ms / 189 ms |
| openapi-types | 609 ms / 868 ms | 190 ms / 231 ms | 186 ms / 241 ms |
| typescript-5.9 | 2.62 s / 4.46 s | 938 ms / 1.18 s | 1.02 s / 1.30 s |
| typescript-5.9, plain build |  |  | 1.23 s / 1.58 s |
| hono | 908 ms / 2.10 s | 281 ms / 438 ms | 307 ms / 460 ms |
| hono-spec | 3.09 s / 6.13 s | 949 ms / 1.14 s | 1.14 s / 1.42 s |
| query-core | 1.80 s / 3.85 s | 560 ms / 709 ms | 605 ms / 843 ms |
| react-query | 1.71 s / 3.63 s | 541 ms / 735 ms | 598 ms / 846 ms |
| next-commerce | 638 ms / 1.87 s | 201 ms / 382 ms | 236 ms / 416 ms |
| zod | 4.99 s / 9.68 s | 1.30 s / 1.82 s | 1.40 s / 2.14 s |
| trpc | 3.24 s / 7.43 s | 1.10 s / 1.54 s | 1.30 s / 1.88 s |
| effect (3 runs) | 12.04 s / 20.80 s | 4.36 s / 5.18 s | 4.47 s / 6.04 s |
| type-fest (3 runs) | - / 51.80 s | - / 11.31 s | - / 13.90 s |
| vscode (3 runs) | - / 154.52 s | - / 37.54 s | - / 45.27 s |

From `benchmarks/results/20261223T2048Z-check-16cpu.json` and `benchmarks/results/20261223T2104Z-type-fest-16cpu.json` and `benchmarks/results/20261223T2105Z-vscode-16cpu.json`.

<!-- end memory, large machine -->

## Stages

`benchmarks/micro.py` times one stage against the reference's Go code for it, on one thread, with files already in
memory. It gives a ratio only when both sides produce the same tokens, or the same tree (kind, start and end of every
node). Both stages match on all 994 files.

Medians of 5 processes, each with the best of 10 rounds, tsb at `976fde0`, on the machine with 4 logical CPUs. This is a
`blood build --release` without a profile. The reference's time includes its garbage collection.

| Stage | Files | tsb | reference | tsb faster by |
| --- | --- | ---: | ---: | ---: |
| lex | TypeScript 5.9 compiler, 9.9 MB | 355 MB/s | 308 MB/s | 1.15x |
| lex | declaration files, 6.8 MB | 712 MB/s | 461 MB/s | 1.55x |
| lex | TSX, 5.0 MB | 273 MB/s | 246 MB/s | 1.11x |
| parse | TypeScript 5.9 compiler, 9.9 MB | 102 MB/s | 61 MB/s | 1.67x |
| parse | declaration files, 6.8 MB | 192 MB/s | 101 MB/s | 1.91x |
| parse | TSX, 5.0 MB | 64 MB/s | 33 MB/s | 1.96x |

From `benchmarks/results/20261223T211513Z-stages.json`.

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
