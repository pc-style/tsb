# Benchmarks

tsb against Microsoft's `tsc` 7.1.2 and tsrs 7.1.0, the Rust port of the same compiler, on pinned versions of real
projects. **tsb was faster than `tsc` in every row on both machines, by 1.6 to 7.8 times. Against tsrs it was ahead in 27 of
119 rows, level in 84 and behind in 8. It needs more memory than tsrs in 103 of them.** A row counts only when the outputs
were the same as `tsc`'s. "Level" means that the lead is at most 5%, or no larger than the "±" of either compiler in that row.

| 4 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.23x to 3.01x as fast | 1, by 1.12x | 14 | none |
| Checking, four checkers, 16 projects | 1.97x to 4.80x as fast | 2, by 1.13x and 1.22x | 12 | 1, by 1.06x |
| Building, 5 projects | 3.51x to 4.81x as fast | 1, by 1.45x | 4 | none |
| `--incremental`, 5 projects in 4 steps | 3.00x to 7.82x as fast | 7, by 1.09x to 1.65x | 10 | 3, by 1.10x to 1.17x |
| `-b` on TypeScript 5.9, 4 steps | 1.72x to 3.13x as fast | 3, by 1.21x to 1.66x | 1 | none |

| 16 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.21x to 3.43x as fast | none | 14 | 1, by 1.12x |
| Checking, four checkers, 16 projects and VS Code | 1.61x to 4.02x as fast | 2, by 1.17x and 1.19x | 13 | 1, by 1.07x |
| Building, 5 projects | 2.43x to 3.81x as fast | 1, by 1.31x | 3 | 1, by 1.15x |
| `--incremental`, 5 projects in 4 steps | 2.37x to 5.69x as fast | 7, by 1.12x to 1.73x | 12 | 1, by 1.09x |
| `-b` on TypeScript 5.9, 4 steps | 1.73x to 3.98x as fast | 3, by 1.22x to 1.82x | 1 | none |

On type-fest, tsb and tsrs can't be compared, because tsrs created 37% of `tsc`'s types there.

Both machines timed the same tsb, which `tools/release.sh` built from `e49164e`. **Its profile was recorded on TypeScript's
own compiler, so TypeScript 5.9 was also timed with the plain build of README.md, which has no profile.** On that project the
plain build was 1.95x to 3.05x as fast as `tsc` when checking and building, 2.09x to 5.03x with `--incremental` and 1.71x to
3.72x with `-b`. Against tsrs the plain build was behind when checking it, by 1.17x to 1.29x, where the profile-guided one is
level. It was also behind in 4 of the 8 rows of `--incremental`, by 1.19x to 1.22x. The other projects aren't in the profile,
and were timed only with the profile-guided build.

## Where tsrs is still ahead

| | CPUs | tsb | tsrs | tsrs faster by |
| --- | ---: | ---: | ---: | ---: |
| Checking VS Code, four checkers | 16 | 8.59 s | 8.03 s | 1.07x |
| Checking `hono-spec`, one thread | 16 | 1.10 s | 986 ms | 1.12x |
| Checking tRPC, four checkers | 4 | 423 ms | 399 ms | 1.06x |
| Building tRPC | 16 | 554 ms | 483 ms | 1.15x |
| `--incremental`, tRPC after an edited function body | 4 | 143 ms | 122 ms | 1.17x |
| `--incremental`, tRPC after an edited export | 4 | 486 ms | 441 ms | 1.10x |
| `--incremental`, tRPC after an edited export | 16 | 524 ms | 480 ms | 1.09x |
| `--incremental`, `query-core` after an edited function body | 4 | 78 ms | 68 ms | 1.15x |

**tsrs also leads by more than 10% in three rows that count as level only because their runs vary so much.**
These are checking `hono-spec` with four checkers, by 1.11x with 4 CPUs and 1.14x with 16, and building Hono with 16 CPUs, by
1.12x. tsrs was faster in at least 6 of the 7 rounds of each.

**Memory is where tsrs leads most clearly:**

| Peak memory of tsb against tsrs | 4 logical CPUs | 16 logical CPUs |
| --- | --- | --- |
| Checking, one thread | less on 2, by 1.09x and 1.12x; more on 13, by 1.07x to 1.33x | less on 2, by 1.09x and 1.12x; more on 13, by 1.09x to 1.34x |
| Checking, four checkers | less on 1, by 1.09x; level on 2; more on 12, by 1.23x to 1.65x | level on 2; more on 14, by 1.11x to 2.29x |
| Building | more on all 5, by 1.09x to 1.27x | more on all 5, by 1.30x to 1.64x |
| `--incremental` | less in 4, by 1.17x to 1.44x; more in 16, by 1.17x to 1.55x | level in 1; more in 19, by 1.08x to 1.89x |
| `-b` | level in 1; more in 3, by 1.60x to 1.92x | level in 1; more in 3, by 1.76x to 2.40x |

VS Code takes 4.03 GiB with tsb, 2.64 with tsrs and 7.29 with `tsc`.

**Against `tsc`, tsb loses only on memory, and only with 16 CPUs and several checkers.** There it needs 1.06x to 1.42x as much
when checking 5 small projects, all of them below 180 MiB. It also needs up to 1.41x as much in 5 of the 20 rows of
`--incremental`, and 1.10x with `-b` after an edited function body. With 4 CPUs it needs less or as much in every row.

## Where tsb is ahead of tsrs, and level

- **`--incremental` when nothing changed: ahead on all 5 projects on both machines**, by 1.29x to 1.73x.
- **`-b` on TypeScript 5.9: ahead in every step but the one without an edit**, by 1.21x to 1.82x. From nothing it takes 823 ms
  against 998 with 4 CPUs, and 573 against 1,045 with 16.
- **Building TypeScript 5.9: ahead by 1.45x and 1.31x**, 554 ms against 803 with 4 CPUs and 766 against 1,001 with 16.
- **Checking effect with four checkers: ahead by 1.13x and 1.17x.** With one thread it is level. When checking, tsb is also
  ahead on `errors`, which takes less than 0.03 seconds.
- **Four other rows of `--incremental` are ahead**, by 1.09x to 1.19x: zod after an edited body and TypeScript 5.9 after an edited
  export with 4 CPUs, `query-core` from nothing and after an edited export with 16.
- **11 of the 27 leads are on TypeScript 5.9, the project in the profile.** With the plain build, 6 of the 11 are still ahead,
  among them `-b` from nothing on both machines, and 5 are level.
- **Level: 84 rows.** tsb had the lower median in 51 of them, and tsrs in 33. In 11 of the 84 tsb was ahead by more than 5% and
  faster in all rounds or all but one, and in 8 tsrs was, among them the three rows named above.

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
- The machines are virtual and have no hardware counters, so there are no instruction counts. "±" reaches 27% on the smallest
  projects, and a row with a large "±" counts as level more easily, whoever leads.
- On the machine with 16 CPUs, a few small commands such as git ran during the checking tables. `tsc` and tsrs took up to 1.44x
  as long there on the smallest projects as when `976fde0` was timed. The compilers take turns, so this slows all three, but
  the rows below 0.4 seconds are less certain than the others.

## Checking

`--noEmit` on every project: read, parse, bind and check, then report errors. The outputs compared are the errors. VS
Code runs only on the large machine, because it needs 10 GB, and only with four checkers, which is the default.

<!-- begin check, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `e49164e`, 2026-12-24 01:31 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 5.8 ms | 4.0 ms | 3.4 ms |
| Program | 26.8 MB | 35.1 MB | 26.9 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 23 ms ±6% | 11 ms ±21%, **2.10x** | 10 ms ±17%, **2.31x** |
| errors | 37 ms ±10% | 16 ms ±10%, **2.27x** | 15 ms ±4%, **2.53x** |
| modules | 212 ms ±6% | 88 ms ±12%, **2.41x** | 86 ms ±15%, **2.48x** |
| types-react | 333 ms ±7% | 124 ms ±6%, **2.70x** | 123 ms ±8%, **2.71x** |
| types-node | 252 ms ±4% | 97 ms ±6%, **2.59x** | 95 ms ±27%, **2.64x** |
| openapi-types | 382 ms ±3% | 146 ms ±4%, **2.61x** | 147 ms ±11%, **2.60x** |
| typescript-5.9 | 1.92 s ±2% | 845 ms ±13%, **2.27x** | 822 ms ±5%, **2.34x** |
| typescript-5.9, plain build |  |  | 987 ms ±8%, **1.95x** |
| hono | 564 ms ±4% | 238 ms ±7%, **2.37x** | 252 ms ±11%, **2.23x** |
| hono-spec | 2.05 s ±2% | 841 ms ±5%, **2.44x** | 870 ms ±4%, **2.36x** |
| query-core | 1.35 s ±4% | 516 ms ±8%, **2.62x** | 497 ms ±8%, **2.72x** |
| react-query | 1.23 s ±5% | 521 ms ±8%, **2.35x** | 501 ms ±22%, **2.45x** |
| next-commerce | 469 ms ±2% | 196 ms ±10%, **2.39x** | 192 ms ±14%, **2.44x** |
| zod | 3.26 s ±3% | 1.12 s ±8%, **2.91x** | 1.08 s ±5%, **3.01x** |
| trpc | 2.26 s ±7% | 921 ms ±4%, **2.45x** | 963 ms ±11%, **2.34x** |
| effect (3 runs) | 8.98 s ±1% | 3.90 s ±2%, **2.30x** | 3.78 s ±1%, **2.38x** |

- tsb against tsc: **faster on** all 15 (2.23x to 3.01x).
- tsb against tsrs: **faster on** errors (1.12x); level on hello, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.20x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 5 + 12 | 1 + 3 | 3 + 2 |
| errors | 10 + 19 | 5 + 6 | 5 + 6 |
| modules | 47 + 159 | 19 + 60 | 18 + 51 |
| types-react | 71 + 241 | 23 + 84 | 28 + 96 |
| types-node | 98 + 194 | 28 + 65 | 28 + 57 |
| openapi-types | 139 + 220 | 53 + 90 | 55 + 101 |
| typescript-5.9 | 328 + 1563 | 162 + 688 | 151 + 667 |
| typescript-5.9, plain build |  |  | 183 + 799 |
| hono | 159 + 357 | 69 + 156 | 65 + 174 |
| hono-spec | 366 + 1767 | 174 + 662 | 152 + 817 |
| query-core | 316 + 939 | 152 + 363 | 129 + 351 |
| react-query | 362 + 741 | 153 + 302 | 164 + 298 |
| next-commerce | 214 + 233 | 89 + 82 | 96 + 80 |
| zod | 269 + 2891 | 120 + 965 | 111 + 901 |
| trpc | 678 + 1480 | 284 + 628 | 298 + 631 |
| effect (3 runs) | 922 + 7881 | 435 + 3467 | 398 + 3206 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 ms ±16% | 13 ms ±15%, **1.67x** | 11 ms ±19%, **1.97x** |
| errors | 36 ms ±6% | 16 ms ±4%, **2.32x** | 13 ms ±4%, **2.82x** |
| modules | 201 ms ±11% | 76 ms ±6%, **2.65x** | 78 ms ±10%, **2.57x** |
| types-react | 278 ms ±3% | 85 ms ±16%, **3.26x** | 80 ms ±6%, **3.47x** |
| types-node | 181 ms ±5% | 52 ms ±5%, **3.50x** | 49 ms ±7%, **3.65x** |
| openapi-types | 325 ms ±8% | 100 ms ±9%, **3.23x** | 103 ms ±21%, **3.17x** |
| typescript-5.9 | 1.12 s ±2% | 368 ms ±3%, **3.05x** | 370 ms ±5%, **3.03x** |
| typescript-5.9, plain build |  |  | 449 ms ±5%, **2.50x** |
| hono | 474 ms ±6% | 133 ms ±5%, **3.57x** | 137 ms ±8%, **3.47x** |
| hono-spec | 1.39 s ±2% | 351 ms ±4%, **3.96x** | 389 ms ±11%, **3.57x** |
| query-core | 800 ms ±5% | 180 ms ±7%, **4.44x** | 183 ms ±6%, **4.36x** |
| react-query | 784 ms ±2% | 195 ms ±8%, **4.02x** | 204 ms ±14%, **3.85x** |
| next-commerce | 450 ms ±4% | 122 ms ±1%, **3.68x** | 120 ms ±8%, **3.74x** |
| zod | 1.99 s ±2% | 432 ms ±2%, **4.61x** | 414 ms ±7%, **4.80x** |
| trpc | 1.60 s ±4% | 399 ms ±3%, **4.01x** | 423 ms ±3%, **3.78x** |
| effect (3 runs) | 5.04 s ±1% | 1.54 s ±4%, **3.27x** | 1.36 s ±3%, **3.70x** |
| type-fest (3 runs) | 12.79 s ±4% | 2.60 s ±3%, not comparable | 3.33 s ±2%, **3.84x** |

- tsb against tsc: **faster on** all 16 (1.97x to 4.80x).
- tsb against tsrs: **faster on** errors, effect (1.13x to 1.22x); level on hello, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod; **slower on** trpc (1.06x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.21x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 6 + 8 | 2 + 3 | 4 + 3 |
| errors | 11 + 16 | 4 + 4 | 5 + 4 |
| modules | 61 + 131 | 19 + 51 | 19 + 48 |
| types-react | 67 + 197 | 21 + 51 | 24 + 49 |
| types-node | 55 + 116 | 12 + 28 | 15 + 26 |
| openapi-types | 144 + 169 | 37 + 49 | 46 + 49 |
| typescript-5.9 | 259 + 839 | 63 + 299 | 63 + 289 |
| typescript-5.9, plain build |  |  | 67 + 352 |
| hono | 127 + 291 | 32 + 87 | 27 + 101 |
| hono-spec | 229 + 1082 | 57 + 293 | 52 + 316 |
| query-core | 242 + 548 | 47 + 115 | 50 + 120 |
| react-query | 289 + 428 | 47 + 120 | 61 + 129 |
| next-commerce | 148 + 291 | 44 + 77 | 39 + 66 |
| zod | 193 + 1714 | 35 + 377 | 40 + 363 |
| trpc | 438 + 1026 | 82 + 280 | 104 + 311 |
| effect (3 runs) | 627 + 4389 | 144 + 1432 | 137 + 1259 |
| type-fest (3 runs) | 256 + 13108 | 39 + 2364 | 45 + 3056 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261224T0131Z-check.json` and `benchmarks/results/20261224T0146Z-type-fest.json`.

<!-- end check, small machine -->

<!-- begin check, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `e49164e`, 2026-12-24 01:41 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 7.8 ms | 5.4 ms | 4.4 ms |
| Program | 26.8 MB | 35.1 MB | 26.9 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 30 ms ±16% | 13 ms ±16%, **2.29x** | 11 ms ±20%, **2.68x** |
| errors | 62 ms ±13% | 20 ms ±15%, **3.14x** | 18 ms ±27%, **3.43x** |
| modules | 291 ms ±10% | 125 ms ±24%, **2.33x** | 131 ms ±24%, **2.22x** |
| types-react | 396 ms ±13% | 178 ms ±21%, **2.23x** | 160 ms ±9%, **2.48x** |
| types-node | 352 ms ±14% | 137 ms ±22%, **2.56x** | 122 ms ±14%, **2.89x** |
| openapi-types | 461 ms ±8% | 179 ms ±17%, **2.58x** | 188 ms ±10%, **2.45x** |
| typescript-5.9 | 2.41 s ±7% | 1.03 s ±7%, **2.33x** | 1.05 s ±8%, **2.29x** |
| typescript-5.9, plain build |  |  | 1.24 s ±6%, **1.95x** |
| hono | 734 ms ±10% | 291 ms ±8%, **2.53x** | 303 ms ±14%, **2.42x** |
| hono-spec | 2.44 s ±7% | 986 ms ±8%, **2.47x** | 1.10 s ±7%, **2.21x** |
| query-core | 1.50 s ±4% | 592 ms ±5%, **2.53x** | 608 ms ±5%, **2.46x** |
| react-query | 1.37 s ±5% | 564 ms ±5%, **2.44x** | 599 ms ±7%, **2.29x** |
| next-commerce | 521 ms ±4% | 211 ms ±14%, **2.47x** | 209 ms ±9%, **2.50x** |
| zod | 3.73 s ±5% | 1.34 s ±7%, **2.78x** | 1.31 s ±9%, **2.85x** |
| trpc | 2.88 s ±9% | 1.20 s ±13%, **2.40x** | 1.18 s ±12%, **2.45x** |
| effect (3 runs) | 10.25 s ±4% | 4.67 s ±8%, **2.19x** | 4.45 s ±3%, **2.30x** |

- tsb against tsc: **faster on** all 15 (2.21x to 3.43x).
- tsb against tsrs: level on hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, query-core, react-query, next-commerce, zod, trpc, effect; **slower on** hono-spec (1.12x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 6 + 17 | 2 + 4 | 4 + 4 |
| errors | 19 + 35 | 9 + 13 | 9 + 12 |
| modules | 66 + 255 | 27 + 82 | 27 + 83 |
| types-react | 80 + 263 | 44 + 104 | 46 + 143 |
| types-node | 86 + 203 | 28 + 74 | 47 + 100 |
| openapi-types | 153 + 304 | 56 + 105 | 66 + 123 |
| typescript-5.9 | 422 + 1930 | 201 + 831 | 201 + 862 |
| typescript-5.9, plain build |  |  | 215 + 1083 |
| hono | 181 + 417 | 71 + 172 | 113 + 205 |
| hono-spec | 388 + 2114 | 172 + 878 | 174 + 1010 |
| query-core | 323 + 1109 | 153 + 443 | 147 + 449 |
| react-query | 454 + 878 | 156 + 327 | 176 + 381 |
| next-commerce | 237 + 286 | 117 + 109 | 107 + 97 |
| zod | 310 + 3788 | 146 + 1406 | 143 + 1243 |
| trpc | 1050 + 1994 | 406 + 871 | 382 + 912 |
| effect (3 runs) | 956 + 9287 | 474 + 3972 | 438 + 3847 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 29 ms ±19% | 21 ms ±7%, **1.40x** | 18 ms ±16%, **1.61x** |
| errors | 58 ms ±10% | 30 ms ±13%, **1.92x** | 25 ms ±9%, **2.28x** |
| modules | 258 ms ±9% | 105 ms ±4%, **2.46x** | 107 ms ±17%, **2.42x** |
| types-react | 336 ms ±7% | 118 ms ±8%, **2.85x** | 126 ms ±13%, **2.67x** |
| types-node | 214 ms ±5% | 82 ms ±10%, **2.60x** | 76 ms ±11%, **2.82x** |
| openapi-types | 450 ms ±19% | 168 ms ±17%, **2.69x** | 160 ms ±16%, **2.82x** |
| typescript-5.9 | 1.27 s ±4% | 472 ms ±13%, **2.69x** | 471 ms ±6%, **2.70x** |
| typescript-5.9, plain build |  |  | 611 ms ±11%, **2.08x** |
| hono | 492 ms ±10% | 166 ms ±7%, **2.97x** | 174 ms ±13%, **2.83x** |
| hono-spec | 1.51 s ±5% | 456 ms ±16%, **3.32x** | 521 ms ±11%, **2.91x** |
| query-core | 704 ms ±6% | 211 ms ±16%, **3.34x** | 214 ms ±10%, **3.28x** |
| react-query | 710 ms ±5% | 211 ms ±9%, **3.36x** | 196 ms ±5%, **3.62x** |
| next-commerce | 444 ms ±6% | 140 ms ±19%, **3.17x** | 131 ms ±10%, **3.39x** |
| zod | 2.25 s ±7% | 593 ms ±9%, **3.80x** | 560 ms ±9%, **4.02x** |
| trpc | 1.71 s ±7% | 524 ms ±22%, **3.26x** | 546 ms ±7%, **3.12x** |
| effect (3 runs) | 5.18 s ±2% | 1.88 s ±7%, **2.76x** | 1.60 s ±3%, **3.24x** |
| type-fest (3 runs) | 10.54 s ±5% | 2.91 s ±2%, not comparable | 3.54 s ±2%, **2.98x** |
| vscode (3 runs) | 27.45 s ±3% | 8.03 s ±2%, **3.42x** | 8.59 s ±4%, **3.19x** |

- tsb against tsc: **faster on** all 17 (1.61x to 4.02x).
- tsb against tsrs: **faster on** errors, effect (1.17x to 1.19x); level on hello, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc; **slower on** vscode (1.07x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.30x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 8 + 12 | 2 + 3 | 9 + 4 |
| errors | 21 + 24 | 9 + 6 | 11 + 5 |
| modules | 65 + 187 | 31 + 93 | 39 + 78 |
| types-react | 69 + 225 | 31 + 65 | 38 + 58 |
| types-node | 56 + 128 | 17 + 32 | 25 + 37 |
| openapi-types | 190 + 247 | 61 + 68 | 56 + 59 |
| typescript-5.9 | 217 + 1049 | 70 + 396 | 103 + 450 |
| typescript-5.9, plain build |  |  | 111 + 468 |
| hono | 111 + 341 | 45 + 91 | 44 + 125 |
| hono-spec | 171 + 1199 | 48 + 329 | 52 + 401 |
| query-core | 175 + 488 | 43 + 143 | 46 + 185 |
| react-query | 183 + 425 | 44 + 118 | 47 + 146 |
| next-commerce | 130 + 306 | 36 + 85 | 41 + 74 |
| zod | 168 + 2117 | 47 + 562 | 61 + 522 |
| trpc | 325 + 1163 | 70 + 386 | 79 + 384 |
| effect (3 runs) | 466 + 4891 | 129 + 1694 | 91 + 1578 |
| type-fest (3 runs) | 153 + 9790 | 51 + 2949 | 45 + 3333 |
| vscode (3 runs) | 3427 + 23387 | 552 + 7973 | 715 + 8552 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261224T0141Z-check-16cpu.json` and `benchmarks/results/20261224T0157Z-type-fest-16cpu.json` and `benchmarks/results/20261224T0159Z-vscode-16cpu.json`.

<!-- end check, large machine -->

## Building with declarations and maps

The same with files written: JavaScript, `.d.ts`, and source maps for both, with four checkers. The outputs compared are the errors and every
file written.

<!-- begin build, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `e49164e`, 2026-12-24 01:40 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.40 s ±7% | 572 ms ±12%, **4.19x** | 499 ms ±18%, **4.81x** |
| trpc | 1.71 s ±6% | 460 ms ±6%, **3.72x** | 488 ms ±6%, **3.51x** |
| hono | 549 ms ±6% | 163 ms ±12%, **3.37x** | 146 ms ±8%, **3.77x** |
| query-core | 845 ms ±3% | 191 ms ±6%, **4.42x** | 190 ms ±9%, **4.44x** |
| typescript-5.9 | 2.07 s ±3% | 803 ms ±6%, **2.57x** | 554 ms ±8%, **3.73x** |
| typescript-5.9, plain build |  |  | 677 ms ±8%, **3.05x** |

- tsb against tsc: **faster on** all 5 (3.51x to 4.81x).
- tsb against tsrs: **faster on** typescript-5.9 (1.45x); level on zod, trpc, hono, query-core.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.22x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** all 5 (1.50x to 2.36x).
- Peak memory of tsb against tsrs: **more on** all 5 (1.09x to 1.27x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 201 + 1760 + 299 | 34 + 370 + 77 | 41 + 417 + 22 |
| trpc | 457 + 1081 + 182 | 88 + 334 + 78 | 112 + 338 + 40 |
| hono | 122 + 321 + 68 | 34 + 90 + 33 | 30 + 95 + 17 |
| query-core | 217 + 518 + 67 | 47 + 128 + 34 | 55 + 116 + 13 |
| typescript-5.9 | 246 + 894 + 919 | 71 + 319 + 396 | 63 + 302 + 194 |
| typescript-5.9, plain build |  |  | 68 + 388 + 247 |

From `benchmarks/results/20261224T0140Z-build.json`.

<!-- end build, small machine -->

<!-- begin build, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `e49164e`, 2026-12-24 01:51 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.39 s ±4% | 630 ms ±23%, **3.80x** | 627 ms ±12%, **3.81x** |
| trpc | 1.63 s ±5% | 483 ms ±11%, **3.38x** | 554 ms ±8%, **2.95x** |
| hono | 564 ms ±7% | 207 ms ±10%, **2.72x** | 232 ms ±15%, **2.43x** |
| query-core | 762 ms ±5% | 237 ms ±12%, **3.22x** | 230 ms ±14%, **3.32x** |
| typescript-5.9 | 2.21 s ±7% | 1.00 s ±13%, **2.21x** | 766 ms ±11%, **2.89x** |
| typescript-5.9, plain build |  |  | 912 ms ±8%, **2.42x** |

- tsb against tsc: **faster on** all 5 (2.43x to 3.81x).
- tsb against tsrs: **faster on** typescript-5.9 (1.31x); level on zod, hono, query-core; **slower on** trpc (1.15x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.19x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** zod, trpc, query-core, typescript-5.9 (1.24x to 1.84x); level on hono.
- Peak memory of tsb against tsrs: **more on** all 5 (1.30x to 1.64x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 154 + 2052 + 135 | 48 + 509 + 51 | 55 + 635 + 43 |
| trpc | 286 + 1039 + 164 | 73 + 352 + 53 | 81 + 406 + 71 |
| hono | 110 + 357 + 60 | 55 + 103 + 25 | 41 + 111 + 27 |
| query-core | 171 + 529 + 63 | 39 + 155 + 28 | 49 + 174 + 19 |
| typescript-5.9 | 185 + 1075 + 939 | 80 + 418 + 563 | 99 + 396 + 254 |
| typescript-5.9, plain build |  |  | 112 + 494 + 250 |

From `benchmarks/results/20261224T0151Z-build-16cpu.json`.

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

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `e49164e`, 2026-12-24 01:42 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.12 s ±3% | 496 ms ±3%, **4.27x** | 511 ms ±9%, **4.14x** |
| zod (no edit) | 274 ms ±3% | 58 ms ±14%, **4.73x** | 35 ms ±6%, **7.82x** |
| zod (edited body) | 300 ms ±7% | 68 ms ±3%, **4.38x** | 63 ms ±2%, **4.79x** |
| zod (edited export) | 1.88 s ±2% | 429 ms ±6%, **4.38x** | 403 ms ±9%, **4.67x** |
| trpc (first run) | 1.67 s ±2% | 412 ms ±3%, **4.04x** | 448 ms ±11%, **3.72x** |
| trpc (no edit) | 579 ms ±3% | 113 ms ±9%, **5.12x** | 79 ms ±13%, **7.36x** |
| trpc (edited body) | 658 ms ±6% | 122 ms ±4%, **5.38x** | 143 ms ±8%, **4.60x** |
| trpc (edited export) | 1.75 s ±7% | 441 ms ±4%, **3.97x** | 486 ms ±8%, **3.60x** |
| hono (first run) | 526 ms ±2% | 147 ms ±14%, **3.58x** | 141 ms ±6%, **3.72x** |
| hono (no edit) | 156 ms ±7% | 46 ms ±5%, **3.35x** | 30 ms ±11%, **5.22x** |
| hono (edited body) | 187 ms ±6% | 55 ms ±12%, **3.43x** | 54 ms ±31%, **3.48x** |
| hono (edited export) | 459 ms ±6% | 125 ms ±3%, **3.66x** | 127 ms ±18%, **3.63x** |
| query-core (first run) | 824 ms ±5% | 176 ms ±8%, **4.68x** | 176 ms ±6%, **4.70x** |
| query-core (no edit) | 289 ms ±5% | 57 ms ±13%, **5.06x** | 43 ms ±9%, **6.65x** |
| query-core (edited body) | 310 ms ±6% | 68 ms ±9%, **4.56x** | 78 ms ±8%, **3.98x** |
| query-core (edited export) | 772 ms ±4% | 200 ms ±10%, **3.87x** | 183 ms ±11%, **4.22x** |
| typescript-5.9 (first run) | 1.15 s ±5% | 383 ms ±10%, **3.00x** | 383 ms ±9%, **3.00x** |
| typescript-5.9 (first run), plain build |  |  | 457 ms ±4%, **2.51x** |
| typescript-5.9 (no edit) | 285 ms ±5% | 69 ms ±6%, **4.14x** | 53 ms ±7%, **5.33x** |
| typescript-5.9 (no edit), plain build |  |  | 57 ms ±13%, **5.03x** |
| typescript-5.9 (edited body) | 351 ms ±9% | 97 ms ±5%, **3.62x** | 93 ms ±7%, **3.79x** |
| typescript-5.9 (edited body), plain build |  |  | 111 ms ±32%, **3.17x** |
| typescript-5.9 (edited export) | 1.25 s ±4% | 470 ms ±9%, **2.66x** | 396 ms ±15%, **3.16x** |
| typescript-5.9 (edited export), plain build |  |  | 485 ms ±10%, **2.58x** |

- tsb against tsc: **faster on** all 20 (3.00x to 7.82x).
- tsb against tsrs: **faster on** zod (no edit), zod (edited body), trpc (no edit), hono (no edit), query-core (no edit), typescript-5.9 (no edit), typescript-5.9 (edited export) (1.09x to 1.65x); level on zod (first run), zod (edited export), trpc (first run), hono (first run), hono (edited body), hono (edited export), query-core (first run), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited body); **slower on** trpc (edited body), trpc (edited export), query-core (edited body) (1.10x to 1.17x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.19x on typescript-5.9 (first run), 1.06x on typescript-5.9 (no edit), 1.20x on typescript-5.9 (edited body), 1.23x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** all 20 (1.11x to 2.65x).
- Peak memory of tsb against tsrs: **less on** zod (no edit), trpc (no edit), hono (no edit), query-core (no edit) (1.17x to 1.44x); **more on** zod (first run), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (edited body), hono (edited export), query-core (first run), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.17x to 1.55x).

From `benchmarks/results/20261224T0142Z-incremental.json`.

<!-- end incremental, small machine -->

<!-- begin incremental, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `e49164e`, 2026-12-24 01:53 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.20 s ±9% | 647 ms ±13%, **3.40x** | 603 ms ±7%, **3.65x** |
| zod (no edit) | 210 ms ±11% | 70 ms ±7%, **3.00x** | 40 ms ±13%, **5.20x** |
| zod (edited body) | 290 ms ±12% | 98 ms ±14%, **2.96x** | 92 ms ±18%, **3.16x** |
| zod (edited export) | 2.04 s ±7% | 543 ms ±23%, **3.76x** | 524 ms ±12%, **3.90x** |
| trpc (first run) | 1.57 s ±6% | 485 ms ±13%, **3.24x** | 500 ms ±12%, **3.14x** |
| trpc (no edit) | 434 ms ±11% | 100 ms ±5%, **4.32x** | 76 ms ±16%, **5.69x** |
| trpc (edited body) | 459 ms ±7% | 106 ms ±9%, **4.32x** | 101 ms ±10%, **4.55x** |
| trpc (edited export) | 1.70 s ±7% | 480 ms ±8%, **3.53x** | 524 ms ±9%, **3.24x** |
| hono (first run) | 546 ms ±7% | 166 ms ±12%, **3.29x** | 178 ms ±14%, **3.07x** |
| hono (no edit) | 132 ms ±6% | 55 ms ±8%, **2.43x** | 37 ms ±7%, **3.58x** |
| hono (edited body) | 172 ms ±13% | 71 ms ±10%, **2.44x** | 65 ms ±9%, **2.63x** |
| hono (edited export) | 424 ms ±3% | 144 ms ±15%, **2.94x** | 154 ms ±13%, **2.74x** |
| query-core (first run) | 727 ms ±5% | 241 ms ±16%, **3.01x** | 205 ms ±8%, **3.54x** |
| query-core (no edit) | 214 ms ±8% | 60 ms ±6%, **3.55x** | 46 ms ±15%, **4.63x** |
| query-core (edited body) | 227 ms ±10% | 67 ms ±18%, **3.37x** | 66 ms ±8%, **3.41x** |
| query-core (edited export) | 660 ms ±5% | 198 ms ±10%, **3.34x** | 176 ms ±9%, **3.75x** |
| typescript-5.9 (first run) | 1.14 s ±2% | 449 ms ±12%, **2.54x** | 446 ms ±9%, **2.56x** |
| typescript-5.9 (first run), plain build |  |  | 533 ms ±4%, **2.14x** |
| typescript-5.9 (no edit) | 206 ms ±12% | 83 ms ±4%, **2.48x** | 64 ms ±27%, **3.22x** |
| typescript-5.9 (no edit), plain build |  |  | 75 ms ±11%, **2.73x** |
| typescript-5.9 (edited body) | 302 ms ±2% | 118 ms ±11%, **2.55x** | 127 ms ±6%, **2.37x** |
| typescript-5.9 (edited body), plain build |  |  | 144 ms ±10%, **2.09x** |
| typescript-5.9 (edited export) | 1.17 s ±2% | 436 ms ±8%, **2.69x** | 425 ms ±10%, **2.76x** |
| typescript-5.9 (edited export), plain build |  |  | 523 ms ±4%, **2.24x** |

- tsb against tsc: **faster on** all 20 (2.37x to 5.69x).
- tsb against tsrs: **faster on** zod (no edit), trpc (no edit), hono (no edit), query-core (first run), query-core (no edit), query-core (edited export), typescript-5.9 (no edit) (1.12x to 1.73x); level on zod (first run), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), hono (first run), hono (edited body), hono (edited export), query-core (edited body), typescript-5.9 (first run), typescript-5.9 (edited body), typescript-5.9 (edited export); **slower on** trpc (edited export) (1.09x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.19x on typescript-5.9 (first run), 1.18x on typescript-5.9 (no edit), 1.13x on typescript-5.9 (edited body), 1.23x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** zod (first run), zod (no edit), zod (edited export), trpc (first run), trpc (no edit), trpc (edited body), trpc (edited export), query-core (first run), query-core (no edit), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited export) (1.07x to 1.71x); level on hono (first run), hono (no edit), hono (edited export); **more on** zod (edited body), hono (edited body), query-core (edited body), typescript-5.9 (no edit), typescript-5.9 (edited body) (1.08x to 1.41x).
- Peak memory of tsb against tsrs: level on trpc (no edit); **more on** zod (first run), zod (no edit), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (no edit), hono (edited body), hono (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.08x to 1.89x).

From `benchmarks/results/20261224T0153Z-incremental-16cpu.json`.

<!-- end incremental, large machine -->

## Building a solution with `-b`

`-b` on TypeScript 5.9's own `src/`: 13 projects that refer to each other and write declarations, declaration maps and
build info. The steps are the same four, and the edited file is in `src/compiler`, on which 11 of the others depend. The
outputs compared are the errors and every file written, build info included.

<!-- begin solution, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `e49164e`, 2026-12-24 01:45 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.46 s ±3% | 998 ms ±9%, **2.46x** | 823 ms ±5%, **2.99x** |
| typescript-5.9 solution (first run), plain build |  |  | 893 ms ±6%, **2.75x** |
| typescript-5.9 solution (no edit) | 35 ms ±4% | 20 ms ±7%, **1.76x** | 21 ms ±5%, **1.72x** |
| typescript-5.9 solution (no edit), plain build |  |  | 20 ms ±3%, **1.77x** |
| typescript-5.9 solution (edited body) | 361 ms ±4% | 192 ms ±4%, **1.88x** | 115 ms ±11%, **3.13x** |
| typescript-5.9 solution (edited body), plain build |  |  | 133 ms ±11%, **2.72x** |
| typescript-5.9 solution (edited export) | 2.36 s ±3% | 1.00 s ±3%, **2.36x** | 830 ms ±4%, **2.85x** |
| typescript-5.9 solution (edited export), plain build |  |  | 996 ms ±5%, **2.37x** |

- tsb against tsc: **faster on** all 4 (1.72x to 3.13x).
- tsb against tsrs: **faster on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.21x to 1.66x); level on typescript-5.9 solution (no edit).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.09x on typescript-5.9 solution (first run), 0.98x on typescript-5.9 solution (no edit), 1.15x on typescript-5.9 solution (edited body), 1.20x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** all 4 (1.12x to 1.37x).
- Peak memory of tsb against tsrs: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.60x to 1.92x).

From `benchmarks/results/20261224T0145Z-solution.json`.

<!-- end solution, small machine -->

<!-- begin solution, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `e49164e`, 2026-12-24 01:56 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.28 s ±2% | 1.05 s ±6%, **2.18x** | 573 ms ±7%, **3.98x** |
| typescript-5.9 solution (first run), plain build |  |  | 612 ms ±10%, **3.72x** |
| typescript-5.9 solution (no edit) | 36 ms ±8% | 21 ms ±13%, **1.72x** | 21 ms ±5%, **1.73x** |
| typescript-5.9 solution (no edit), plain build |  |  | 21 ms ±9%, **1.71x** |
| typescript-5.9 solution (edited body) | 309 ms ±4% | 196 ms ±6%, **1.58x** | 129 ms ±7%, **2.39x** |
| typescript-5.9 solution (edited body), plain build |  |  | 148 ms ±8%, **2.09x** |
| typescript-5.9 solution (edited export) | 2.38 s ±6% | 1.16 s ±6%, **2.05x** | 951 ms ±4%, **2.51x** |
| typescript-5.9 solution (edited export), plain build |  |  | 1.11 s ±4%, **2.14x** |

- tsb against tsc: **faster on** all 4 (1.73x to 3.98x).
- tsb against tsrs: **faster on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.22x to 1.82x); level on typescript-5.9 solution (no edit).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.07x on typescript-5.9 solution (first run), 1.01x on typescript-5.9 solution (no edit), 1.14x on typescript-5.9 solution (edited body), 1.17x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** typescript-5.9 solution (no edit), typescript-5.9 solution (edited export) (1.19x to 1.31x); level on typescript-5.9 solution (first run); **more on** typescript-5.9 solution (edited body) (1.10x).
- Peak memory of tsb against tsrs: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.76x to 2.40x).

From `benchmarks/results/20261224T0156Z-solution-16cpu.json`.

<!-- end solution, large machine -->

## Memory and CPU time

From the same runs as the checking tables. Peak memory is the most the process had resident. CPU time counts all threads.

<!-- begin memory, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `e49164e`, 2026-12-24 01:31 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 MiB / 22 MiB | 15 MiB / 15 MiB | 14 MiB / 14 MiB |
| errors | 27 MiB / 30 MiB | 17 MiB / 19 MiB | 16 MiB / 17 MiB |
| modules | 61 MiB / 65 MiB | 35 MiB / 38 MiB | 40 MiB / 61 MiB |
| types-react | 88 MiB / 105 MiB | 46 MiB / 55 MiB | 60 MiB / 82 MiB |
| types-node | 72 MiB / 83 MiB | 40 MiB / 45 MiB | 48 MiB / 63 MiB |
| openapi-types | 105 MiB / 109 MiB | 59 MiB / 62 MiB | 78 MiB / 103 MiB |
| typescript-5.9 | 236 MiB / 281 MiB | 117 MiB / 139 MiB | 156 MiB / 189 MiB |
| typescript-5.9, plain build |  |  | 159 MiB / 191 MiB |
| hono | 132 MiB / 179 MiB | 74 MiB / 99 MiB | 89 MiB / 133 MiB |
| hono-spec | 347 MiB / 434 MiB | 167 MiB / 211 MiB | 213 MiB / 279 MiB |
| query-core | 261 MiB / 306 MiB | 125 MiB / 144 MiB | 157 MiB / 190 MiB |
| react-query | 245 MiB / 288 MiB | 123 MiB / 144 MiB | 152 MiB / 183 MiB |
| next-commerce | 130 MiB / 155 MiB | 66 MiB / 82 MiB | 87 MiB / 125 MiB |
| zod | 509 MiB / 683 MiB | 193 MiB / 255 MiB | 239 MiB / 329 MiB |
| trpc | 432 MiB / 543 MiB | 209 MiB / 256 MiB | 257 MiB / 315 MiB |
| effect (3 runs) | 1.04 GiB / 1.25 GiB | 531 MiB / 602 MiB | 567 MiB / 586 MiB |
| type-fest (3 runs) | - / 4.76 GiB | - / 1.40 GiB | - / 1.42 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.35x to 2.13x).
- Peak memory of tsb against tsrs: **less on** hello, errors (1.09x to 1.12x); **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.07x to 1.33x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hello, errors, types-react, types-node, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, type-fest (1.24x to 3.36x); level on modules, openapi-types.
- Peak memory of tsb against tsrs: **less on** errors (1.09x); level on hello, effect; **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc (1.23x to 1.65x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 29 ms / 30 ms | 11 ms / 16 ms | 10 ms / 13 ms |
| errors | 52 ms / 98 ms | 17 ms / 30 ms | 15 ms / 25 ms |
| modules | 271 ms / 362 ms | 88 ms / 97 ms | 86 ms / 103 ms |
| types-react | 442 ms / 734 ms | 124 ms / 177 ms | 123 ms / 173 ms |
| types-node | 337 ms / 599 ms | 98 ms / 134 ms | 96 ms / 138 ms |
| openapi-types | 480 ms / 717 ms | 147 ms / 172 ms | 147 ms / 178 ms |
| typescript-5.9 | 2.18 s / 3.31 s | 844 ms / 902 ms | 822 ms / 946 ms |
| typescript-5.9, plain build |  |  | 988 ms / 1.15 s |
| hono | 709 ms / 1.51 s | 236 ms / 324 ms | 253 ms / 341 ms |
| hono-spec | 2.48 s / 4.55 s | 837 ms / 955 ms | 865 ms / 1.06 s |
| query-core | 1.71 s / 3.03 s | 516 ms / 597 ms | 497 ms / 603 ms |
| react-query | 1.47 s / 2.73 s | 521 ms / 605 ms | 501 ms / 642 ms |
| next-commerce | 572 ms / 1.31 s | 196 ms / 275 ms | 192 ms / 295 ms |
| zod | 3.98 s / 6.78 s | 1.12 s / 1.35 s | 1.08 s / 1.36 s |
| trpc | 2.89 s / 5.44 s | 921 ms / 1.19 s | 963 ms / 1.27 s |
| effect (3 runs) | 10.96 s / 16.41 s | 3.90 s / 4.58 s | 3.77 s / 4.26 s |
| type-fest (3 runs) | - / 44.97 s | - / 7.99 s | - / 10.01 s |

From `benchmarks/results/20261224T0131Z-check.json` and `benchmarks/results/20261224T0146Z-type-fest.json`.

<!-- end memory, small machine -->

<!-- begin memory, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `e49164e`, 2026-12-24 01:41 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 22 MiB / 23 MiB | 15 MiB / 16 MiB | 14 MiB / 16 MiB |
| errors | 27 MiB / 32 MiB | 17 MiB / 21 MiB | 15 MiB / 20 MiB |
| modules | 64 MiB / 66 MiB | 35 MiB / 41 MiB | 40 MiB / 94 MiB |
| types-react | 89 MiB / 105 MiB | 46 MiB / 59 MiB | 60 MiB / 119 MiB |
| types-node | 74 MiB / 84 MiB | 40 MiB / 52 MiB | 48 MiB / 89 MiB |
| openapi-types | 107 MiB / 111 MiB | 59 MiB / 66 MiB | 78 MiB / 142 MiB |
| typescript-5.9 | 242 MiB / 284 MiB | 117 MiB / 155 MiB | 156 MiB / 243 MiB |
| typescript-5.9, plain build |  |  | 159 MiB / 247 MiB |
| hono | 131 MiB / 180 MiB | 74 MiB / 107 MiB | 89 MiB / 178 MiB |
| hono-spec | 339 MiB / 429 MiB | 167 MiB / 224 MiB | 214 MiB / 326 MiB |
| query-core | 251 MiB / 290 MiB | 125 MiB / 160 MiB | 158 MiB / 244 MiB |
| react-query | 240 MiB / 281 MiB | 123 MiB / 159 MiB | 153 MiB / 229 MiB |
| next-commerce | 127 MiB / 158 MiB | 66 MiB / 96 MiB | 88 MiB / 172 MiB |
| zod | 491 MiB / 641 MiB | 193 MiB / 265 MiB | 237 MiB / 384 MiB |
| trpc | 426 MiB / 525 MiB | 209 MiB / 273 MiB | 260 MiB / 375 MiB |
| effect (3 runs) | 1.06 GiB / 1.19 GiB | 519 MiB / 623 MiB | 567 MiB / 692 MiB |
| type-fest (3 runs) | - / 4.45 GiB | - / 1.40 GiB | - / 1.63 GiB |
| vscode (3 runs) | - / 7.29 GiB | - / 2.64 GiB | - / 4.03 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.38x to 2.07x).
- Peak memory of tsb against tsrs: **less on** hello, errors (1.09x to 1.12x); **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.09x to 1.34x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hello, errors, typescript-5.9, hono-spec, query-core, react-query, zod, trpc, effect, type-fest, vscode (1.17x to 2.73x); level on hono; **more on** modules, types-react, types-node, openapi-types, next-commerce (1.06x to 1.42x).
- Peak memory of tsb against tsrs: level on hello, errors; **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, vscode (1.11x to 2.29x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 41 ms / 46 ms | 14 ms / 31 ms | 11 ms / 29 ms |
| errors | 82 ms / 200 ms | 20 ms / 76 ms | 18 ms / 52 ms |
| modules | 393 ms / 506 ms | 125 ms / 160 ms | 131 ms / 150 ms |
| types-react | 498 ms / 1.06 s | 178 ms / 270 ms | 160 ms / 260 ms |
| types-node | 449 ms / 1.06 s | 138 ms / 235 ms | 122 ms / 249 ms |
| openapi-types | 658 ms / 1.05 s | 179 ms / 315 ms | 188 ms / 283 ms |
| typescript-5.9 | 2.92 s / 4.71 s | 1.03 s / 1.28 s | 1.05 s / 1.31 s |
| typescript-5.9, plain build |  |  | 1.24 s / 1.59 s |
| hono | 1.00 s / 2.25 s | 291 ms / 469 ms | 303 ms / 486 ms |
| hono-spec | 3.19 s / 6.85 s | 984 ms / 1.33 s | 1.10 s / 1.53 s |
| query-core | 1.94 s / 4.11 s | 592 ms / 773 ms | 609 ms / 819 ms |
| react-query | 1.77 s / 3.87 s | 562 ms / 769 ms | 600 ms / 800 ms |
| next-commerce | 676 ms / 1.97 s | 211 ms / 397 ms | 209 ms / 402 ms |
| zod | 5.02 s / 10.41 s | 1.34 s / 1.95 s | 1.31 s / 1.89 s |
| trpc | 3.63 s / 9.11 s | 1.20 s / 1.73 s | 1.18 s / 2.05 s |
| effect (3 runs) | 12.44 s / 22.39 s | 4.67 s / 5.72 s | 4.45 s / 5.33 s |
| type-fest (3 runs) | - / 48.97 s | - / 9.45 s | - / 11.00 s |
| vscode (3 runs) | - / 148.39 s | - / 34.77 s | - / 38.61 s |

From `benchmarks/results/20261224T0141Z-check-16cpu.json` and `benchmarks/results/20261224T0157Z-type-fest-16cpu.json` and `benchmarks/results/20261224T0159Z-vscode-16cpu.json`.

<!-- end memory, large machine -->

## Stages

`benchmarks/micro.py` times one stage against the reference's Go code for it, on one thread, with files already in
memory. It gives a ratio only when both sides produce the same tokens, or the same tree (kind, start and end of every
node). Both stages match on all 994 files.

Medians of 5 processes, each with the best of 10 rounds, tsb at `e49164e`, on the machine with 4 logical CPUs. This is a
`blood build --release` without a profile. The reference's time includes its garbage collection.

| Stage | Files | tsb | reference | tsb faster by |
| --- | --- | ---: | ---: | ---: |
| lex | TypeScript 5.9 compiler, 9.9 MB | 381 MB/s | 306 MB/s | 1.25x |
| lex | declaration files, 6.8 MB | 783 MB/s | 451 MB/s | 1.74x |
| lex | TSX, 5.0 MB | 322 MB/s | 247 MB/s | 1.30x |
| parse | TypeScript 5.9 compiler, 9.9 MB | 101 MB/s | 60 MB/s | 1.69x |
| parse | declaration files, 6.8 MB | 190 MB/s | 99 MB/s | 1.92x |
| parse | TSX, 5.0 MB | 63 MB/s | 33 MB/s | 1.95x |

From `benchmarks/results/20261224T014922Z-stages.json`.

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
