# Benchmarks

tsb against Microsoft's `tsc` 7.1.2 and tsrs 7.1.0, the Rust port of the same compiler, on pinned versions of real
projects. **tsb was faster than `tsc` in every row on both machines, by 1.47 to 7.85 times. Against tsrs it was ahead in 35 of
119 rows, level in 82 and behind in 2. It needs more memory than tsrs in 101 of them.** A row counts only when the outputs
were the same as `tsc`'s. "Level" means that the lead is at most 5%, or no larger than the "±" of either compiler in that row.

| 4 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.13x to 3.02x as fast | 3, by 1.05x to 1.08x | 12 | none |
| Checking, four checkers, 16 projects | 1.88x to 4.71x as fast | 3, by 1.10x to 1.21x | 12 | none |
| Building, 5 projects | 3.50x to 4.91x as fast | 3, by 1.10x to 1.39x | 2 | none |
| `--incremental`, 5 projects in 4 steps | 3.13x to 7.85x as fast | 8, by 1.12x to 1.65x | 12 | none |
| `-b` on TypeScript 5.9, 4 steps | 1.47x to 3.35x as fast | 3, by 1.20x to 1.82x | 1 | none |

| 16 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.19x to 2.96x as fast | none | 15 | none |
| Checking, four checkers, 16 projects and VS Code | 1.57x to 3.86x as fast | 2, by 1.06x and 1.20x | 13 | 1, by 1.08x |
| Building, 5 projects | 2.60x to 3.66x as fast | 1, by 1.28x | 3 | 1, by 1.14x |
| `--incremental`, 5 projects in 4 steps | 2.62x to 5.68x as fast | 9, by 1.06x to 1.61x | 11 | none |
| `-b` on TypeScript 5.9, 4 steps | 1.78x to 4.05x as fast | 3, by 1.23x to 1.90x | 1 | none |

On type-fest, tsb and tsrs can't be compared, because tsrs created 37% of `tsc`'s types there.

**Many of these verdicts are close.** Checking and building on 4 CPUs were timed twice, because `tsc` and tsrs took unusually
long in the first runs. With those first runs, tsb would be ahead in 31 rows, level in 85 and behind in 3.

Both machines timed the same tsb, which `tools/release.sh` built from `43880c7`. **Its profile was recorded on TypeScript's
own compiler, so TypeScript 5.9 was also timed with the plain build of README.md, which has no profile.** On that project the
plain build was 1.96x to 3.12x as fast as `tsc` when checking and building, 2.20x to 4.29x with `--incremental` and 1.49x to
3.45x with `-b`. Against tsrs the plain build was behind in all 4 rows of checking it, by 1.09x to 1.29x, where the
profile-guided one is ahead in 1 and level in 3. It was also behind in 5 of the 8 rows of `--incremental`, by 1.13x to 1.25x.
The other projects aren't in the profile, and were timed only with the profile-guided build.

## Where tsrs is still ahead

| | CPUs | tsb | tsrs | tsrs faster by |
| --- | ---: | ---: | ---: | ---: |
| Checking `hono-spec`, four checkers | 16 | 443 ms | 412 ms | 1.08x |
| Building tRPC | 16 | 502 ms | 442 ms | 1.14x |

**tsrs also leads by more than 10% in two rows that count as level only because their runs vary so much.** With 4 CPUs it was
1.20x as fast in the first run of `--incremental` on tRPC, and faster in 4 of 5 rounds. With 16 CPUs it was 1.11x as fast when
building Hono, and faster in all 7.

VS Code is level, but tsrs was faster in all 3 rounds: 8.04 s against 8.28. tsrs also had the lower median in all 4 rows of
`hono-spec`, all 4 of `openapi-types` and 10 of the 14 of tRPC.

**Memory is where tsrs leads most clearly:**

| Peak memory of tsb against tsrs | 4 logical CPUs | 16 logical CPUs |
| --- | --- | --- |
| Checking, one thread | less on 2, by 1.08x and 1.11x; more on 13, by 1.06x to 1.34x | less on 2, by 1.08x and 1.13x; more on 13, by 1.09x to 1.34x |
| Checking, four checkers | less on 1, by 1.10x; level on 2; more on 12, by 1.25x to 1.69x | level on 2; more on 14, by 1.13x to 2.29x |
| Building | more on all 5, by 1.09x to 1.28x | more on all 5, by 1.27x to 1.60x |
| `--incremental` | less in 5, by 1.11x to 1.43x; level in 1; more in 14, by 1.18x to 1.55x | level in 1; more in 19, by 1.06x to 1.94x |
| `-b` | level in 1; more in 3, by 1.61x to 1.96x | level in 1; more in 3, by 1.75x to 2.37x |

VS Code takes 4.05 GiB with tsb, 2.64 with tsrs and 7.10 with `tsc`.

**Against `tsc`, tsb loses only on memory, and only with 16 CPUs and several checkers.** There it needs 1.07x to 1.43x as much
when checking 5 small projects, all of them below 180 MiB. It also needs 1.09x to 1.39x as much in 4 of the 20 rows of
`--incremental`, and 1.11x with `-b` after an edited function body. With 4 CPUs it needs less or as much in every row.

## Where tsb is ahead of tsrs, and level

- **`--incremental` when nothing changed: ahead on all 5 projects on both machines**, by 1.19x to 1.65x.
- **`--incremental` after an edited function body: ahead in 5 of 10 rows**, by 1.07x to 1.27x, and level in the other 5. At
  `e49164e` tsb was behind in 2 of the 10. Since `10206e9` it only skims the files that the edit can't reach. That happens when
  one file changed, its declarations stayed the same, and at least 1 MB of declaration files can be left out.
- **`-b` on TypeScript 5.9: ahead in every step but the one without an edit**, by 1.20x to 1.90x. From nothing it takes 769 ms
  against 989 with 4 CPUs, and 636 against 1,206 with 16.
- **Building TypeScript 5.9: ahead by 1.39x and 1.28x**, 555 ms against 772 with 4 CPUs and 628 against 805 with 16. With 4 CPUs,
  tsb is also ahead when building zod, by 1.12x, and Hono, by 1.10x.
- **Checking effect: ahead with four checkers, by 1.13x and 1.06x**, and with one thread on 4 CPUs, by 1.05x. Other leads when
  checking are zod and TypeScript 5.9 with one thread on 4 CPUs, by 1.07x and 1.08x, and `errors` and `hello`, which take less
  than 0.03 seconds.
- **zod after an edited export: ahead by 1.12x and 1.06x.**
- **11 of the 35 leads are on TypeScript 5.9, the project in the profile.** With the plain build, 5 of the 11 are still ahead,
  among them building it on both machines, 5 are level, and checking with one thread on 4 CPUs is behind, by 1.09x.
- **Level: 82 rows.** tsb had the lower median in 43 of them, and tsrs in 39. In 6 of the 82 tsb was ahead by more than 5% and
  faster in all rounds or all but one, and in 5 tsrs was, among them the two rows named above.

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
- **A profile-guided tsb has seen the typescript-5.9 project before.** `tools/release.sh` compiles tsb with a profile of
  an earlier build at work, and it records that profile on TypeScript's compiler and type system tests. 99% of those
  compiler lines are also in typescript-5.9, and most of the solution depends on them, so these two can look better than
  unseen code would. So the row under each of theirs times the plain build that README.md describes, of the same commit.
  It has no profile, and it keeps the frame pointers that `tools/release.sh` leaves out, which cost about 3%. No other
  project here is in the profile.
- `tsc` is the native binary from the npm package, called directly. Its garbage collector runs on other cores even with
  `--singleThreaded`, so its CPU time is higher than its wall time there.
- tsrs runs in its default mode, which follows `tsc`'s order of work. With `--fast` it was up to 1.4x faster still with
  four checkers (`benchmarks/results/20261222T2345Z-baseline.json`).
- With `--singleThreaded`, tsrs also gets `RAYON_NUM_THREADS=1` and tsb gets `BLOOD_THREADS=1`, so their parsers use one
  thread too.
- The machines are virtual and have no hardware counters, so there are no instruction counts. "±" is above 25% in five places,
  all below 0.2 seconds and up to 65% on `hello`. A row with a large "±" counts as level more easily, whoever leads.
- **Four of the eight sets of times are second runs**, because `tsc` or tsrs took much longer in the first than when `e49164e` was
  timed: checking and building with 4 CPUs, checking and `-b` with 16. With 4 CPUs the first runs gave tsb 5 leads and 1 row behind in
  35, and the second ones 9 and none. They are kept as `benchmarks/results/20261224T07*-first-try.json`. With 16 CPUs the first
  runs gave tsb two leads more; they aren't in the repository (`3e79e65`). In the second run of `-b` there, `tsc` and tsrs still
  took 1.3x as long without an edit as at `e49164e`.

## Checking

`--noEmit` on every project: read, parse, bind and check, then report errors. The outputs compared are the errors. VS
Code runs only on the large machine, because it needs 10 GB, and only with four checkers, which is the default.

<!-- begin check, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `43880c7`, 2026-12-24 07:37 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 5.4 ms | 3.9 ms | 3.3 ms |
| Program | 26.8 MB | 35.1 MB | 27.6 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 20 ms ±16% | 10 ms ±4%, **2.07x** | 9 ms ±65%, **2.13x** |
| errors | 36 ms ±2% | 15 ms ±16%, **2.38x** | 15 ms ±8%, **2.48x** |
| modules | 208 ms ±4% | 77 ms ±3%, **2.72x** | 77 ms ±10%, **2.71x** |
| types-react | 325 ms ±6% | 116 ms ±5%, **2.79x** | 116 ms ±4%, **2.80x** |
| types-node | 254 ms ±4% | 102 ms ±12%, **2.49x** | 100 ms ±10%, **2.54x** |
| openapi-types | 379 ms ±4% | 147 ms ±5%, **2.57x** | 149 ms ±9%, **2.54x** |
| typescript-5.9 | 2.00 s ±4% | 906 ms ±6%, **2.21x** | 839 ms ±6%, **2.38x** |
| typescript-5.9, plain build |  |  | 992 ms ±6%, **2.02x** |
| hono | 572 ms ±11% | 255 ms ±10%, **2.24x** | 248 ms ±12%, **2.31x** |
| hono-spec | 2.19 s ±11% | 868 ms ±11%, **2.53x** | 907 ms ±3%, **2.42x** |
| query-core | 1.40 s ±5% | 519 ms ±10%, **2.71x** | 547 ms ±14%, **2.57x** |
| react-query | 1.37 s ±8% | 516 ms ±12%, **2.64x** | 525 ms ±20%, **2.60x** |
| next-commerce | 517 ms ±8% | 199 ms ±18%, **2.60x** | 213 ms ±11%, **2.42x** |
| zod | 3.30 s ±5% | 1.17 s ±5%, **2.83x** | 1.09 s ±5%, **3.02x** |
| trpc | 2.22 s ±5% | 955 ms ±3%, **2.32x** | 962 ms ±6%, **2.31x** |
| effect (3 runs) | 9.19 s ±0% | 4.07 s ±1%, **2.26x** | 3.88 s ±1%, **2.37x** |

- tsb against tsc: **faster on** all 15 (2.13x to 3.02x).
- tsb against tsrs: **faster on** typescript-5.9, zod, effect (1.05x to 1.08x); level on hello, errors, modules, types-react, types-node, openapi-types, hono, hono-spec, query-core, react-query, next-commerce, trpc.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 4 + 9 | 1 + 3 | 3 + 2 |
| errors | 10 + 19 | 4 + 6 | 6 + 8 |
| modules | 49 + 148 | 16 + 50 | 18 + 48 |
| types-react | 76 + 254 | 26 + 91 | 27 + 90 |
| types-node | 75 + 182 | 25 + 63 | 40 + 63 |
| openapi-types | 138 + 241 | 58 + 93 | 49 + 97 |
| typescript-5.9 | 361 + 1585 | 169 + 697 | 177 + 649 |
| typescript-5.9, plain build |  |  | 173 + 774 |
| hono | 156 + 378 | 70 + 153 | 70 + 168 |
| hono-spec | 384 + 1844 | 163 + 700 | 161 + 717 |
| query-core | 329 + 1069 | 128 + 384 | 143 + 372 |
| react-query | 431 + 832 | 159 + 296 | 224 + 418 |
| next-commerce | 217 + 265 | 101 + 92 | 105 + 81 |
| zod | 279 + 2893 | 123 + 1005 | 126 + 944 |
| trpc | 668 + 1453 | 278 + 585 | 290 + 618 |
| effect (3 runs) | 981 + 8187 | 455 + 3510 | 415 + 3332 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 20 ms ±6% | 12 ms ±4%, **1.72x** | 11 ms ±6%, **1.88x** |
| errors | 35 ms ±4% | 15 ms ±4%, **2.33x** | 13 ms ±5%, **2.82x** |
| modules | 192 ms ±6% | 73 ms ±3%, **2.62x** | 73 ms ±7%, **2.62x** |
| types-react | 280 ms ±8% | 84 ms ±9%, **3.34x** | 78 ms ±15%, **3.58x** |
| types-node | 176 ms ±4% | 50 ms ±10%, **3.50x** | 49 ms ±21%, **3.62x** |
| openapi-types | 321 ms ±5% | 94 ms ±13%, **3.39x** | 101 ms ±15%, **3.17x** |
| typescript-5.9 | 1.15 s ±5% | 382 ms ±3%, **3.00x** | 372 ms ±8%, **3.08x** |
| typescript-5.9, plain build |  |  | 438 ms ±8%, **2.62x** |
| hono | 523 ms ±5% | 146 ms ±12%, **3.59x** | 138 ms ±13%, **3.80x** |
| hono-spec | 1.44 s ±3% | 388 ms ±10%, **3.72x** | 405 ms ±5%, **3.56x** |
| query-core | 837 ms ±6% | 199 ms ±12%, **4.20x** | 198 ms ±15%, **4.22x** |
| react-query | 830 ms ±4% | 193 ms ±5%, **4.31x** | 203 ms ±11%, **4.09x** |
| next-commerce | 467 ms ±5% | 140 ms ±7%, **3.33x** | 126 ms ±16%, **3.69x** |
| zod | 2.07 s ±2% | 448 ms ±3%, **4.61x** | 439 ms ±9%, **4.71x** |
| trpc | 1.62 s ±3% | 407 ms ±5%, **3.98x** | 428 ms ±9%, **3.78x** |
| effect (3 runs) | 5.16 s ±2% | 1.63 s ±5%, **3.16x** | 1.45 s ±7%, **3.56x** |
| type-fest (3 runs) | 13.73 s ±5% | 2.64 s ±3%, not comparable | 3.20 s ±1%, **4.29x** |

- tsb against tsc: **faster on** all 16 (1.88x to 4.71x).
- tsb against tsrs: **faster on** hello, errors, effect (1.10x to 1.21x); level on modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 4 + 9 | 2 + 3 | 4 + 2 |
| errors | 11 + 17 | 4 + 5 | 5 + 3 |
| modules | 48 + 133 | 16 + 48 | 19 + 47 |
| types-react | 62 + 192 | 18 + 51 | 21 + 54 |
| types-node | 52 + 115 | 13 + 29 | 16 + 27 |
| openapi-types | 147 + 165 | 35 + 50 | 41 + 49 |
| typescript-5.9 | 255 + 927 | 61 + 332 | 65 + 305 |
| typescript-5.9, plain build |  |  | 68 + 381 |
| hono | 140 + 294 | 33 + 89 | 33 + 98 |
| hono-spec | 270 + 1186 | 55 + 341 | 62 + 322 |
| query-core | 239 + 463 | 45 + 120 | 53 + 123 |
| react-query | 306 + 482 | 55 + 114 | 63 + 127 |
| next-commerce | 161 + 268 | 40 + 78 | 48 + 69 |
| zod | 216 + 1801 | 37 + 386 | 45 + 364 |
| trpc | 457 + 941 | 85 + 324 | 106 + 320 |
| effect (3 runs) | 667 + 4459 | 138 + 1481 | 134 + 1319 |
| type-fest (3 runs) | 235 + 13107 | 35 + 2407 | 48 + 3232 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261224T0737Z-check.json` and `benchmarks/results/20261224T0733Z-type-fest.json`.

<!-- end check, small machine -->

<!-- begin check, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `43880c7`, 2026-12-24 07:37 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 7.0 ms | 4.7 ms | 3.8 ms |
| Program | 26.8 MB | 35.1 MB | 27.6 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 27 ms ±10% | 13 ms ±11%, **2.02x** | 12 ms ±18%, **2.19x** |
| errors | 46 ms ±16% | 20 ms ±15%, **2.34x** | 18 ms ±32%, **2.61x** |
| modules | 249 ms ±7% | 91 ms ±12%, **2.74x** | 92 ms ±16%, **2.70x** |
| types-react | 373 ms ±6% | 137 ms ±10%, **2.71x** | 151 ms ±11%, **2.47x** |
| types-node | 307 ms ±9% | 118 ms ±15%, **2.59x** | 111 ms ±10%, **2.77x** |
| openapi-types | 418 ms ±6% | 175 ms ±18%, **2.39x** | 176 ms ±17%, **2.37x** |
| typescript-5.9 | 2.16 s ±7% | 917 ms ±10%, **2.36x** | 894 ms ±9%, **2.42x** |
| typescript-5.9, plain build |  |  | 1.10 s ±11%, **1.96x** |
| hono | 622 ms ±7% | 270 ms ±7%, **2.30x** | 278 ms ±11%, **2.23x** |
| hono-spec | 2.37 s ±11% | 975 ms ±15%, **2.43x** | 1.02 s ±11%, **2.32x** |
| query-core | 1.58 s ±6% | 609 ms ±11%, **2.59x** | 609 ms ±9%, **2.59x** |
| react-query | 1.39 s ±5% | 581 ms ±9%, **2.40x** | 581 ms ±8%, **2.39x** |
| next-commerce | 587 ms ±11% | 235 ms ±9%, **2.50x** | 235 ms ±6%, **2.49x** |
| zod | 3.75 s ±7% | 1.34 s ±10%, **2.80x** | 1.27 s ±9%, **2.96x** |
| trpc | 2.56 s ±4% | 1.15 s ±8%, **2.22x** | 1.17 s ±19%, **2.20x** |
| effect (3 runs) | 11.43 s ±6% | 4.62 s ±11%, **2.47x** | 4.62 s ±1%, **2.47x** |

- tsb against tsc: **faster on** all 15 (2.19x to 2.96x).
- tsb against tsrs: level on hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.23x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 4 + 14 | 2 + 4 | 3 + 3 |
| errors | 14 + 25 | 6 + 8 | 6 + 7 |
| modules | 50 + 167 | 27 + 73 | 20 + 67 |
| types-react | 87 + 303 | 33 + 109 | 33 + 115 |
| types-node | 74 + 193 | 33 + 70 | 47 + 83 |
| openapi-types | 150 + 273 | 50 + 97 | 57 + 111 |
| typescript-5.9 | 357 + 1905 | 164 + 868 | 201 + 913 |
| typescript-5.9, plain build |  |  | 197 + 970 |
| hono | 180 + 423 | 85 + 176 | 81 + 225 |
| hono-spec | 356 + 2177 | 164 + 852 | 174 + 900 |
| query-core | 309 + 1093 | 158 + 388 | 133 + 385 |
| react-query | 434 + 879 | 172 + 355 | 193 + 385 |
| next-commerce | 271 + 295 | 127 + 115 | 143 + 99 |
| zod | 338 + 3517 | 159 + 1317 | 127 + 1170 |
| trpc | 735 + 1747 | 370 + 733 | 389 + 822 |
| effect (3 runs) | 956 + 9245 | 498 + 4303 | 452 + 3916 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 27 ms ±8% | 19 ms ±17%, **1.47x** | 17 ms ±11%, **1.57x** |
| errors | 45 ms ±6% | 24 ms ±8%, **1.84x** | 20 ms ±8%, **2.20x** |
| modules | 224 ms ±9% | 108 ms ±22%, **2.08x** | 97 ms ±23%, **2.31x** |
| types-react | 315 ms ±3% | 116 ms ±26%, **2.72x** | 112 ms ±14%, **2.80x** |
| types-node | 182 ms ±6% | 70 ms ±12%, **2.62x** | 72 ms ±18%, **2.53x** |
| openapi-types | 371 ms ±7% | 125 ms ±26%, **2.97x** | 129 ms ±17%, **2.87x** |
| typescript-5.9 | 1.19 s ±4% | 460 ms ±10%, **2.60x** | 450 ms ±7%, **2.65x** |
| typescript-5.9, plain build |  |  | 592 ms ±10%, **2.02x** |
| hono | 456 ms ±3% | 150 ms ±5%, **3.03x** | 155 ms ±6%, **2.93x** |
| hono-spec | 1.35 s ±3% | 412 ms ±5%, **3.27x** | 443 ms ±5%, **3.04x** |
| query-core | 727 ms ±7% | 220 ms ±17%, **3.30x** | 198 ms ±16%, **3.67x** |
| react-query | 731 ms ±12% | 236 ms ±8%, **3.09x** | 227 ms ±10%, **3.22x** |
| next-commerce | 429 ms ±6% | 135 ms ±4%, **3.19x** | 129 ms ±16%, **3.32x** |
| zod | 2.06 s ±6% | 558 ms ±13%, **3.69x** | 532 ms ±7%, **3.86x** |
| trpc | 1.43 s ±5% | 411 ms ±7%, **3.49x** | 431 ms ±21%, **3.33x** |
| effect (3 runs) | 5.29 s ±4% | 1.75 s ±5%, **3.02x** | 1.65 s ±6%, **3.21x** |
| type-fest (3 runs) | 10.16 s ±3% | 2.95 s ±1%, not comparable | 3.55 s ±3%, **2.86x** |
| vscode (3 runs) | 26.31 s ±1% | 8.04 s ±2%, **3.27x** | 8.28 s ±1%, **3.18x** |

- tsb against tsc: **faster on** all 17 (1.57x to 3.86x).
- tsb against tsrs: **faster on** errors, effect (1.06x to 1.20x); level on hello, modules, types-react, types-node, openapi-types, typescript-5.9, hono, query-core, react-query, next-commerce, zod, trpc, vscode; **slower on** hono-spec (1.08x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.31x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 8 + 12 | 4 + 5 | 10 + 3 |
| errors | 18 + 17 | 7 + 4 | 9 + 4 |
| modules | 79 + 152 | 23 + 54 | 28 + 86 |
| types-react | 74 + 216 | 22 + 65 | 42 + 76 |
| types-node | 44 + 140 | 15 + 32 | 24 + 33 |
| openapi-types | 139 + 208 | 44 + 68 | 53 + 49 |
| typescript-5.9 | 203 + 938 | 59 + 377 | 83 + 345 |
| typescript-5.9, plain build |  |  | 98 + 448 |
| hono | 99 + 298 | 34 + 95 | 38 + 109 |
| hono-spec | 151 + 1136 | 54 + 320 | 49 + 422 |
| query-core | 193 + 519 | 41 + 145 | 47 + 137 |
| react-query | 186 + 417 | 45 + 142 | 46 + 138 |
| next-commerce | 104 + 292 | 32 + 111 | 54 + 75 |
| zod | 152 + 1687 | 45 + 520 | 43 + 426 |
| trpc | 284 + 1101 | 62 + 337 | 64 + 371 |
| effect (3 runs) | 381 + 4900 | 113 + 1651 | 82 + 1694 |
| type-fest (3 runs) | 153 + 9608 | 57 + 2992 | 43 + 3704 |
| vscode (3 runs) | 3322 + 22240 | 425 + 7010 | 595 + 7334 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261224T0737Z-check-16cpu.json` and `benchmarks/results/20261224T0731Z-type-fest-16cpu.json` and `benchmarks/results/20261224T0732Z-vscode-16cpu.json`.

<!-- end check, large machine -->

## Building with declarations and maps

The same with files written: JavaScript, `.d.ts`, and source maps for both, with four checkers. The outputs compared are the errors and every
file written.

<!-- begin build, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `43880c7`, 2026-12-24 07:35 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.28 s ±3% | 520 ms ±3%, **4.38x** | 464 ms ±5%, **4.91x** |
| trpc | 1.66 s ±4% | 445 ms ±6%, **3.74x** | 475 ms ±7%, **3.50x** |
| hono | 532 ms ±4% | 158 ms ±5%, **3.36x** | 144 ms ±9%, **3.70x** |
| query-core | 814 ms ±2% | 185 ms ±4%, **4.40x** | 188 ms ±8%, **4.32x** |
| typescript-5.9 | 2.02 s ±4% | 772 ms ±5%, **2.62x** | 555 ms ±6%, **3.65x** |
| typescript-5.9, plain build |  |  | 648 ms ±5%, **3.12x** |

- tsb against tsc: **faster on** all 5 (3.50x to 4.91x).
- tsb against tsrs: **faster on** zod, hono, typescript-5.9 (1.10x to 1.39x); level on trpc, query-core.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.17x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** all 5 (1.48x to 2.40x).
- Peak memory of tsb against tsrs: **more on** all 5 (1.09x to 1.28x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 195 + 1781 + 198 | 52 + 395 + 78 | 47 + 373 + 22 |
| trpc | 432 + 1070 + 151 | 83 + 292 + 71 | 103 + 325 + 39 |
| hono | 127 + 322 + 62 | 36 + 87 + 37 | 27 + 98 + 17 |
| query-core | 217 + 522 + 69 | 36 + 102 + 30 | 50 + 104 + 12 |
| typescript-5.9 | 261 + 899 + 942 | 63 + 317 + 402 | 60 + 278 + 192 |
| typescript-5.9, plain build |  |  | 66 + 352 + 204 |

From `benchmarks/results/20261224T0735Z-build.json`.

<!-- end build, small machine -->

<!-- begin build, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `43880c7`, 2026-12-24 07:25 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.11 s ±2% | 571 ms ±7%, **3.69x** | 576 ms ±7%, **3.66x** |
| trpc | 1.41 s ±4% | 442 ms ±6%, **3.18x** | 502 ms ±8%, **2.80x** |
| hono | 489 ms ±6% | 170 ms ±8%, **2.87x** | 188 ms ±13%, **2.60x** |
| query-core | 725 ms ±6% | 201 ms ±10%, **3.60x** | 211 ms ±9%, **3.43x** |
| typescript-5.9 | 1.85 s ±2% | 805 ms ±8%, **2.30x** | 628 ms ±15%, **2.95x** |
| typescript-5.9, plain build |  |  | 742 ms ±6%, **2.50x** |

- tsb against tsc: **faster on** all 5 (2.60x to 3.66x).
- tsb against tsrs: **faster on** typescript-5.9 (1.28x); level on zod, hono, query-core; **slower on** trpc (1.14x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** all 5 (1.09x to 1.79x).
- Peak memory of tsb against tsrs: **more on** all 5 (1.27x to 1.60x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 139 + 1750 + 89 | 42 + 499 + 46 | 43 + 469 + 37 |
| trpc | 280 + 998 + 113 | 56 + 298 + 43 | 64 + 327 + 60 |
| hono | 97 + 319 + 51 | 36 + 87 + 23 | 36 + 106 + 25 |
| query-core | 165 + 448 + 51 | 34 + 122 + 38 | 54 + 143 + 19 |
| typescript-5.9 | 183 + 846 + 733 | 56 + 319 + 430 | 108 + 342 + 210 |
| typescript-5.9, plain build |  |  | 84 + 399 + 233 |

From `benchmarks/results/20261224T0725Z-build-16cpu.json`.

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

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `43880c7`, 2026-12-24 07:29 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.23 s ±2% | 493 ms ±4%, **4.53x** | 460 ms ±9%, **4.86x** |
| zod (no edit) | 275 ms ±3% | 57 ms ±12%, **4.79x** | 36 ms ±6%, **7.54x** |
| zod (edited body) | 308 ms ±6% | 73 ms ±7%, **4.20x** | 71 ms ±22%, **4.36x** |
| zod (edited export) | 1.98 s ±5% | 506 ms ±11%, **3.91x** | 450 ms ±8%, **4.40x** |
| trpc (first run) | 1.97 s ±7% | 459 ms ±22%, **4.28x** | 551 ms ±12%, **3.57x** |
| trpc (no edit) | 623 ms ±5% | 126 ms ±9%, **4.94x** | 85 ms ±7%, **7.31x** |
| trpc (edited body) | 726 ms ±7% | 148 ms ±11%, **4.91x** | 132 ms ±10%, **5.52x** |
| trpc (edited export) | 1.84 s ±6% | 470 ms ±15%, **3.91x** | 503 ms ±9%, **3.65x** |
| hono (first run) | 520 ms ±5% | 143 ms ±9%, **3.64x** | 150 ms ±10%, **3.46x** |
| hono (no edit) | 152 ms ±3% | 45 ms ±4%, **3.35x** | 27 ms ±17%, **5.54x** |
| hono (edited body) | 169 ms ±5% | 52 ms ±9%, **3.24x** | 41 ms ±26%, **4.13x** |
| hono (edited export) | 439 ms ±9% | 124 ms ±12%, **3.56x** | 124 ms ±12%, **3.55x** |
| query-core (first run) | 828 ms ±17% | 187 ms ±14%, **4.44x** | 180 ms ±10%, **4.59x** |
| query-core (no edit) | 327 ms ±12% | 59 ms ±5%, **5.55x** | 42 ms ±21%, **7.85x** |
| query-core (edited body) | 296 ms ±6% | 66 ms ±14%, **4.50x** | 60 ms ±7%, **4.92x** |
| query-core (edited export) | 741 ms ±6% | 198 ms ±12%, **3.73x** | 175 ms ±17%, **4.24x** |
| typescript-5.9 (first run) | 1.22 s ±6% | 409 ms ±5%, **2.99x** | 390 ms ±5%, **3.13x** |
| typescript-5.9 (first run), plain build |  |  | 471 ms ±6%, **2.59x** |
| typescript-5.9 (no edit) | 275 ms ±3% | 72 ms ±6%, **3.81x** | 51 ms ±16%, **5.39x** |
| typescript-5.9 (no edit), plain build |  |  | 64 ms ±15%, **4.29x** |
| typescript-5.9 (edited body) | 365 ms ±7% | 101 ms ±12%, **3.60x** | 98 ms ±8%, **3.71x** |
| typescript-5.9 (edited body), plain build |  |  | 106 ms ±23%, **3.45x** |
| typescript-5.9 (edited export) | 1.25 s ±7% | 407 ms ±10%, **3.07x** | 376 ms ±8%, **3.31x** |
| typescript-5.9 (edited export), plain build |  |  | 470 ms ±9%, **2.65x** |

- tsb against tsc: **faster on** all 20 (3.13x to 7.85x).
- tsb against tsrs: **faster on** zod (no edit), zod (edited export), trpc (no edit), trpc (edited body), hono (no edit), hono (edited body), query-core (no edit), typescript-5.9 (no edit) (1.12x to 1.65x); level on zod (first run), zod (edited body), trpc (first run), trpc (edited export), hono (first run), hono (edited export), query-core (first run), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited body), typescript-5.9 (edited export).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.21x on typescript-5.9 (first run), 1.25x on typescript-5.9 (no edit), 1.07x on typescript-5.9 (edited body), 1.25x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** zod (first run), zod (no edit), zod (edited body), zod (edited export), trpc (first run), trpc (no edit), trpc (edited body), trpc (edited export), hono (first run), hono (no edit), hono (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.11x to 2.65x); level on hono (edited body).
- Peak memory of tsb against tsrs: **less on** zod (no edit), trpc (no edit), trpc (edited body), hono (no edit), query-core (no edit) (1.11x to 1.43x); level on query-core (edited body); **more on** zod (first run), zod (edited body), zod (edited export), trpc (first run), trpc (edited export), hono (first run), hono (edited body), hono (edited export), query-core (first run), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.18x to 1.55x).

From `benchmarks/results/20261224T0729Z-incremental.json`.

<!-- end incremental, small machine -->

<!-- begin incremental, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `43880c7`, 2026-12-24 07:27 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 1.95 s ±2% | 501 ms ±4%, **3.89x** | 519 ms ±5%, **3.75x** |
| zod (no edit) | 189 ms ±3% | 58 ms ±6%, **3.28x** | 36 ms ±8%, **5.28x** |
| zod (edited body) | 223 ms ±5% | 76 ms ±7%, **2.95x** | 69 ms ±5%, **3.26x** |
| zod (edited export) | 1.75 s ±4% | 463 ms ±3%, **3.77x** | 438 ms ±2%, **3.99x** |
| trpc (first run) | 1.47 s ±3% | 462 ms ±7%, **3.19x** | 467 ms ±16%, **3.16x** |
| trpc (no edit) | 384 ms ±5% | 84 ms ±3%, **4.57x** | 67 ms ±10%, **5.68x** |
| trpc (edited body) | 429 ms ±6% | 92 ms ±5%, **4.65x** | 87 ms ±10%, **4.91x** |
| trpc (edited export) | 1.54 s ±3% | 422 ms ±7%, **3.66x** | 453 ms ±9%, **3.40x** |
| hono (first run) | 472 ms ±2% | 160 ms ±14%, **2.96x** | 168 ms ±8%, **2.81x** |
| hono (no edit) | 131 ms ±10% | 53 ms ±6%, **2.50x** | 35 ms ±12%, **3.75x** |
| hono (edited body) | 142 ms ±14% | 60 ms ±2%, **2.38x** | 53 ms ±9%, **2.68x** |
| hono (edited export) | 396 ms ±6% | 127 ms ±9%, **3.11x** | 137 ms ±7%, **2.88x** |
| query-core (first run) | 673 ms ±2% | 181 ms ±13%, **3.72x** | 181 ms ±6%, **3.72x** |
| query-core (no edit) | 192 ms ±5% | 52 ms ±10%, **3.71x** | 40 ms ±6%, **4.80x** |
| query-core (edited body) | 202 ms ±11% | 59 ms ±4%, **3.41x** | 56 ms ±4%, **3.64x** |
| query-core (edited export) | 633 ms ±5% | 183 ms ±9%, **3.46x** | 179 ms ±14%, **3.54x** |
| typescript-5.9 (first run) | 1.11 s ±1% | 401 ms ±2%, **2.78x** | 414 ms ±6%, **2.69x** |
| typescript-5.9 (first run), plain build |  |  | 499 ms ±5%, **2.23x** |
| typescript-5.9 (no edit) | 212 ms ±9% | 72 ms ±13%, **2.94x** | 61 ms ±13%, **3.50x** |
| typescript-5.9 (no edit), plain build |  |  | 67 ms ±7%, **3.15x** |
| typescript-5.9 (edited body) | 273 ms ±5% | 104 ms ±5%, **2.62x** | 101 ms ±14%, **2.69x** |
| typescript-5.9 (edited body), plain build |  |  | 118 ms ±4%, **2.31x** |
| typescript-5.9 (edited export) | 1.17 s ±6% | 455 ms ±5%, **2.56x** | 445 ms ±6%, **2.62x** |
| typescript-5.9 (edited export), plain build |  |  | 530 ms ±2%, **2.20x** |

- tsb against tsc: **faster on** all 20 (2.62x to 5.68x).
- tsb against tsrs: **faster on** zod (no edit), zod (edited body), zod (edited export), trpc (no edit), hono (no edit), hono (edited body), query-core (no edit), query-core (edited body), typescript-5.9 (no edit) (1.06x to 1.61x); level on zod (first run), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (edited export), query-core (first run), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited body), typescript-5.9 (edited export).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.21x on typescript-5.9 (first run), 1.11x on typescript-5.9 (no edit), 1.17x on typescript-5.9 (edited body), 1.19x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** zod (first run), zod (no edit), zod (edited export), trpc (first run), trpc (no edit), trpc (edited body), trpc (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited export) (1.08x to 1.70x); level on hono (first run), hono (no edit), hono (edited export); **more on** zod (edited body), hono (edited body), typescript-5.9 (no edit), typescript-5.9 (edited body) (1.09x to 1.39x).
- Peak memory of tsb against tsrs: level on trpc (no edit); **more on** zod (first run), zod (no edit), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (no edit), hono (edited body), hono (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.06x to 1.94x).

From `benchmarks/results/20261224T0727Z-incremental-16cpu.json`.

<!-- end incremental, large machine -->

## Building a solution with `-b`

`-b` on TypeScript 5.9's own `src/`: 13 projects that refer to each other and write declarations, declaration maps and
build info. The steps are the same four, and the edited file is in `src/compiler`, on which 11 of the others depend. The
outputs compared are the errors and every file written, build info included.

<!-- begin solution, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `43880c7`, 2026-12-24 07:31 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.37 s ±4% | 989 ms ±4%, **2.40x** | 769 ms ±8%, **3.09x** |
| typescript-5.9 solution (first run), plain build |  |  | 905 ms ±10%, **2.62x** |
| typescript-5.9 solution (no edit) | 33 ms ±11% | 24 ms ±13%, **1.37x** | 23 ms ±12%, **1.47x** |
| typescript-5.9 solution (no edit), plain build |  |  | 23 ms ±8%, **1.49x** |
| typescript-5.9 solution (edited body) | 366 ms ±4% | 199 ms ±3%, **1.84x** | 109 ms ±7%, **3.35x** |
| typescript-5.9 solution (edited body), plain build |  |  | 124 ms ±5%, **2.95x** |
| typescript-5.9 solution (edited export) | 2.46 s ±4% | 1.02 s ±7%, **2.42x** | 847 ms ±8%, **2.91x** |
| typescript-5.9 solution (edited export), plain build |  |  | 1.01 s ±5%, **2.43x** |

- tsb against tsc: **faster on** all 4 (1.47x to 3.35x).
- tsb against tsrs: **faster on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.20x to 1.82x); level on typescript-5.9 solution (no edit).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9 solution (first run), 0.99x on typescript-5.9 solution (no edit), 1.14x on typescript-5.9 solution (edited body), 1.20x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** all 4 (1.11x to 1.54x).
- Peak memory of tsb against tsrs: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.61x to 1.96x).

From `benchmarks/results/20261224T0731Z-solution.json`.

<!-- end solution, small machine -->

<!-- begin solution, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `43880c7`, 2026-12-24 07:47 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.58 s ±8% | 1.21 s ±13%, **2.14x** | 636 ms ±8%, **4.05x** |
| typescript-5.9 solution (first run), plain build |  |  | 746 ms ±11%, **3.45x** |
| typescript-5.9 solution (no edit) | 48 ms ±11% | 27 ms ±5%, **1.75x** | 27 ms ±14%, **1.78x** |
| typescript-5.9 solution (no edit), plain build |  |  | 23 ms ±12%, **2.07x** |
| typescript-5.9 solution (edited body) | 332 ms ±8% | 214 ms ±6%, **1.55x** | 142 ms ±10%, **2.33x** |
| typescript-5.9 solution (edited body), plain build |  |  | 169 ms ±13%, **1.97x** |
| typescript-5.9 solution (edited export) | 2.52 s ±7% | 1.25 s ±6%, **2.00x** | 1.02 s ±7%, **2.46x** |
| typescript-5.9 solution (edited export), plain build |  |  | 1.16 s ±11%, **2.17x** |

- tsb against tsc: **faster on** all 4 (1.78x to 4.05x).
- tsb against tsrs: **faster on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.23x to 1.90x); level on typescript-5.9 solution (no edit).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.17x on typescript-5.9 solution (first run), 0.86x on typescript-5.9 solution (no edit), 1.19x on typescript-5.9 solution (edited body), 1.14x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** typescript-5.9 solution (no edit), typescript-5.9 solution (edited export) (1.35x to 1.49x); level on typescript-5.9 solution (first run); **more on** typescript-5.9 solution (edited body) (1.11x).
- Peak memory of tsb against tsrs: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.75x to 2.37x).

From `benchmarks/results/20261224T0747Z-solution-16cpu.json`.

<!-- end solution, large machine -->

## Memory and CPU time

From the same runs as the checking tables. Peak memory is the most the process had resident. CPU time counts all threads.

<!-- begin memory, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `43880c7`, 2026-12-24 07:37 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 MiB / 22 MiB | 15 MiB / 15 MiB | 14 MiB / 14 MiB |
| errors | 27 MiB / 30 MiB | 17 MiB / 19 MiB | 16 MiB / 17 MiB |
| modules | 60 MiB / 65 MiB | 35 MiB / 38 MiB | 40 MiB / 64 MiB |
| types-react | 88 MiB / 105 MiB | 46 MiB / 56 MiB | 60 MiB / 87 MiB |
| types-node | 71 MiB / 83 MiB | 40 MiB / 45 MiB | 49 MiB / 63 MiB |
| openapi-types | 105 MiB / 109 MiB | 59 MiB / 63 MiB | 77 MiB / 90 MiB |
| typescript-5.9 | 236 MiB / 286 MiB | 117 MiB / 139 MiB | 156 MiB / 190 MiB |
| typescript-5.9, plain build |  |  | 159 MiB / 193 MiB |
| hono | 132 MiB / 181 MiB | 74 MiB / 99 MiB | 88 MiB / 131 MiB |
| hono-spec | 348 MiB / 435 MiB | 167 MiB / 211 MiB | 217 MiB / 279 MiB |
| query-core | 263 MiB / 309 MiB | 125 MiB / 144 MiB | 159 MiB / 189 MiB |
| react-query | 244 MiB / 293 MiB | 123 MiB / 144 MiB | 153 MiB / 183 MiB |
| next-commerce | 129 MiB / 156 MiB | 66 MiB / 82 MiB | 88 MiB / 126 MiB |
| zod | 505 MiB / 686 MiB | 193 MiB / 254 MiB | 236 MiB / 317 MiB |
| trpc | 407 MiB / 540 MiB | 209 MiB / 256 MiB | 257 MiB / 319 MiB |
| effect (3 runs) | 1.06 GiB / 1.25 GiB | 531 MiB / 602 MiB | 565 MiB / 605 MiB |
| type-fest (3 runs) | - / 4.72 GiB | - / 1.39 GiB | - / 1.43 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.35x to 2.14x).
- Peak memory of tsb against tsrs: **less on** hello, errors (1.08x to 1.11x); **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.06x to 1.34x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hello, errors, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, type-fest (1.20x to 3.29x); level on modules.
- Peak memory of tsb against tsrs: **less on** errors (1.10x); level on hello, effect; **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc (1.25x to 1.69x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 26 ms / 29 ms | 10 ms / 15 ms | 10 ms / 13 ms |
| errors | 48 ms / 95 ms | 16 ms / 29 ms | 15 ms / 24 ms |
| modules | 268 ms / 344 ms | 77 ms / 95 ms | 77 ms / 95 ms |
| types-react | 424 ms / 754 ms | 117 ms / 175 ms | 116 ms / 171 ms |
| types-node | 344 ms / 598 ms | 102 ms / 134 ms | 99 ms / 137 ms |
| openapi-types | 484 ms / 713 ms | 148 ms / 164 ms | 149 ms / 180 ms |
| typescript-5.9 | 2.30 s / 3.37 s | 893 ms / 935 ms | 834 ms / 968 ms |
| typescript-5.9, plain build |  |  | 985 ms / 1.15 s |
| hono | 714 ms / 1.64 s | 255 ms / 348 ms | 247 ms / 364 ms |
| hono-spec | 2.65 s / 4.70 s | 868 ms / 1.05 s | 905 ms / 1.14 s |
| query-core | 1.68 s / 3.10 s | 517 ms / 653 ms | 538 ms / 667 ms |
| react-query | 1.59 s / 2.84 s | 513 ms / 594 ms | 524 ms / 647 ms |
| next-commerce | 656 ms / 1.32 s | 199 ms / 307 ms | 214 ms / 314 ms |
| zod | 4.20 s / 6.96 s | 1.17 s / 1.39 s | 1.08 s / 1.40 s |
| trpc | 2.81 s / 5.49 s | 953 ms / 1.18 s | 961 ms / 1.28 s |
| effect (3 runs) | 11.30 s / 16.90 s | 4.07 s / 4.75 s | 3.86 s / 4.44 s |
| type-fest (3 runs) | - / 48.43 s | - / 8.02 s | - / 9.58 s |

From `benchmarks/results/20261224T0737Z-check.json` and `benchmarks/results/20261224T0733Z-type-fest.json`.

<!-- end memory, small machine -->

<!-- begin memory, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `43880c7`, 2026-12-24 07:37 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 22 MiB / 23 MiB | 15 MiB / 16 MiB | 14 MiB / 16 MiB |
| errors | 27 MiB / 32 MiB | 17 MiB / 21 MiB | 16 MiB / 20 MiB |
| modules | 64 MiB / 66 MiB | 35 MiB / 41 MiB | 40 MiB / 94 MiB |
| types-react | 89 MiB / 100 MiB | 46 MiB / 59 MiB | 60 MiB / 118 MiB |
| types-node | 74 MiB / 83 MiB | 40 MiB / 51 MiB | 49 MiB / 89 MiB |
| openapi-types | 108 MiB / 111 MiB | 59 MiB / 66 MiB | 77 MiB / 140 MiB |
| typescript-5.9 | 240 MiB / 284 MiB | 117 MiB / 154 MiB | 156 MiB / 247 MiB |
| typescript-5.9, plain build |  |  | 160 MiB / 243 MiB |
| hono | 132 MiB / 180 MiB | 74 MiB / 110 MiB | 89 MiB / 178 MiB |
| hono-spec | 341 MiB / 433 MiB | 167 MiB / 227 MiB | 213 MiB / 328 MiB |
| query-core | 254 MiB / 290 MiB | 125 MiB / 159 MiB | 156 MiB / 245 MiB |
| react-query | 237 MiB / 282 MiB | 123 MiB / 160 MiB | 153 MiB / 228 MiB |
| next-commerce | 128 MiB / 159 MiB | 66 MiB / 95 MiB | 88 MiB / 172 MiB |
| zod | 489 MiB / 634 MiB | 193 MiB / 266 MiB | 234 MiB / 387 MiB |
| trpc | 425 MiB / 528 MiB | 209 MiB / 271 MiB | 257 MiB / 374 MiB |
| effect (3 runs) | 1.06 GiB / 1.24 GiB | 518 MiB / 625 MiB | 565 MiB / 706 MiB |
| type-fest (3 runs) | - / 4.33 GiB | - / 1.40 GiB | - / 1.61 GiB |
| vscode (3 runs) | - / 7.10 GiB | - / 2.64 GiB | - / 4.05 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.39x to 2.09x).
- Peak memory of tsb against tsrs: **less on** hello, errors (1.08x to 1.13x); **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.09x to 1.34x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hello, errors, typescript-5.9, hono-spec, query-core, react-query, zod, trpc, effect, type-fest, vscode (1.15x to 2.69x); level on hono; **more on** modules, types-react, types-node, openapi-types, next-commerce (1.07x to 1.43x).
- Peak memory of tsb against tsrs: level on hello, errors; **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, vscode (1.13x to 2.29x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 36 ms / 43 ms | 13 ms / 30 ms | 12 ms / 28 ms |
| errors | 65 ms / 167 ms | 20 ms / 62 ms | 18 ms / 44 ms |
| modules | 364 ms / 462 ms | 91 ms / 158 ms | 92 ms / 132 ms |
| types-react | 476 ms / 1.02 s | 137 ms / 243 ms | 151 ms / 226 ms |
| types-node | 432 ms / 968 ms | 119 ms / 217 ms | 111 ms / 226 ms |
| openapi-types | 587 ms / 880 ms | 175 ms / 245 ms | 177 ms / 235 ms |
| typescript-5.9 | 2.58 s / 4.40 s | 916 ms / 1.22 s | 894 ms / 1.28 s |
| typescript-5.9, plain build |  |  | 1.10 s / 1.55 s |
| hono | 849 ms / 2.00 s | 270 ms / 404 ms | 278 ms / 455 ms |
| hono-spec | 3.20 s / 6.05 s | 975 ms / 1.20 s | 1.02 s / 1.36 s |
| query-core | 1.99 s / 4.10 s | 609 ms / 805 ms | 610 ms / 786 ms |
| react-query | 1.77 s / 4.14 s | 581 ms / 825 ms | 582 ms / 905 ms |
| next-commerce | 751 ms / 1.87 s | 235 ms / 384 ms | 236 ms / 406 ms |
| zod | 5.02 s / 9.50 s | 1.34 s / 1.75 s | 1.26 s / 1.83 s |
| trpc | 3.29 s / 8.04 s | 1.15 s / 1.46 s | 1.17 s / 1.56 s |
| effect (3 runs) | 14.17 s / 21.89 s | 4.62 s / 5.25 s | 4.61 s / 5.51 s |
| type-fest (3 runs) | - / 47.74 s | - / 9.49 s | - / 11.30 s |
| vscode (3 runs) | - / 139.58 s | - / 34.32 s | - / 36.48 s |

From `benchmarks/results/20261224T0737Z-check-16cpu.json` and `benchmarks/results/20261224T0731Z-type-fest-16cpu.json` and `benchmarks/results/20261224T0732Z-vscode-16cpu.json`.

<!-- end memory, large machine -->

## Stages

`benchmarks/micro.py` times one stage against the reference's Go code for it, on one thread, with files already in
memory. It gives a ratio only when both sides produce the same tokens, or the same tree (kind, start and end of every
node). Both stages match on all 994 files.

Medians of 5 processes, each with the best of 10 rounds, tsb at `43880c7`, on the machine with 4 logical CPUs. This is a
`blood build --release` without a profile. The reference's time includes its garbage collection.

| Stage | Files | tsb | reference | tsb faster by |
| --- | --- | ---: | ---: | ---: |
| lex | TypeScript 5.9 compiler, 9.9 MB | 349 MB/s | 313 MB/s | 1.11x |
| lex | declaration files, 6.8 MB | 701 MB/s | 453 MB/s | 1.55x |
| lex | TSX, 5.0 MB | 266 MB/s | 252 MB/s | 1.05x |
| parse | TypeScript 5.9 compiler, 9.9 MB | 100 MB/s | 60 MB/s | 1.66x |
| parse | declaration files, 6.8 MB | 190 MB/s | 105 MB/s | 1.81x |
| parse | TSX, 5.0 MB | 63 MB/s | 33 MB/s | 1.94x |

The lexer is 8% to 17% slower here than at `e49164e`, though its source is the same. It lost that speed with `0ec00c2`, which only
changes how a program loads its files, so the compiler must translate or place the same code differently. Parsing, which
includes lexing, kept its speed.

From `benchmarks/results/20261224T074759Z-stages.json`.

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
