# Benchmarks

tsb against Microsoft's `tsc` 7.1.2 and tsrs 7.1.0, the Rust port of the same compiler, on pinned versions of real
projects. **tsb was faster than `tsc` in every row on both machines, by 1.57 to 7.42 times. Against tsrs it was ahead in 28 of
119 rows, level in 87 and behind in 4. It needs more memory than tsrs in 101 of them.** A row counts only when the outputs
were the same as `tsc`'s. "Level" means that the lead is at most 5%, or no larger than the "±" of either compiler in that row.

| 4 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.29x to 3.03x as fast | 2, by 1.05x and 1.08x | 11 | 2, by 1.10x and 1.12x |
| Checking, four checkers, 16 projects | 2.29x to 4.57x as fast | 1, by 1.11x | 13 | 1, by 1.12x |
| Building, 5 projects | 3.50x to 5.08x as fast | 2, by 1.13x and 1.43x | 3 | none |
| `--incremental`, 5 projects in 4 steps | 3.03x to 7.42x as fast | 8, by 1.09x to 1.65x | 11 | 1, by 1.14x |
| `-b` on TypeScript 5.9, 4 steps | 1.57x to 3.30x as fast | 3, by 1.19x to 1.60x | 1 | none |

| 16 logical CPUs | tsb against `tsc` | ahead of tsrs | level with tsrs | behind tsrs |
| --- | --- | --- | --- | --- |
| Checking, one thread, 15 projects | 2.20x to 2.92x as fast | none | 15 | none |
| Checking, four checkers, 16 projects and VS Code | 1.65x to 3.96x as fast | none | 16 | none |
| Building, 5 projects | 2.85x to 4.01x as fast | 1, by 1.26x | 4 | none |
| `--incremental`, 5 projects in 4 steps | 2.56x to 5.72x as fast | 8, by 1.08x to 1.61x | 12 | none |
| `-b` on TypeScript 5.9, 4 steps | 1.71x to 3.90x as fast | 3, by 1.27x to 1.77x | 1 | none |

On type-fest, tsb and tsrs can't be compared, because tsrs created 37% of `tsc`'s types there.

**Many of these verdicts are close, and change from one run to the next.** Checking with 4 CPUs and `--incremental` with 16 were
timed twice. With the runs that don't count, tsb would be ahead in 27 rows, level in 90 and behind in 2. At `43880c7` it was
ahead in 35, level in 82 and behind in 2, and the parser, the binder and the checker are the same since then. On average over the
projects, tsb and tsrs were within 4% of each other in every column of checking, then and now (geometric means).

Both machines timed the same tsb, which `tools/release.sh` built from `146c8fb`. **Its profile was recorded on TypeScript's
own compiler, so TypeScript 5.9 was also timed with the plain build of README.md, which has no profile.** On that project the
plain build was 1.91x to 3.05x as fast as `tsc` when checking and building, 1.99x to 4.82x with `--incremental` and 1.45x to
3.41x with `-b`. Against tsrs the plain build was behind in all 4 rows of checking it, by 1.13x to 1.28x, where the
profile-guided one is ahead in 1 and level in 3. It was also behind in 4 of the 8 rows of `--incremental`, by 1.17x to 1.25x.
The other projects aren't in the profile, and were timed only with the profile-guided build.

## Where tsrs is still ahead

| | CPUs | tsb | tsrs | tsrs faster by |
| --- | ---: | ---: | ---: | ---: |
| Checking `types-react`, one thread | 4 | 136 ms | 123 ms | 1.10x |
| Checking `next-commerce`, one thread | 4 | 210 ms | 187 ms | 1.12x |
| Checking `openapi-types`, four checkers | 4 | 108 ms | 97 ms | 1.12x |
| `--incremental`, first run on tRPC | 4 | 475 ms | 417 ms | 1.14x |

The three rows of checking were level in the run that doesn't count, where tsrs led by 1.01x, 1.07x and 1.03x. The row of tRPC is
surer: tsrs was faster in all 5 rounds.

No level row has tsrs ahead by more than 1.08x. VS Code is level, but tsrs was faster in all 3 rounds: 8.08 s against 8.45. tsrs
also had the lower median in all 4 rows of `hono-spec`, 3 of the 4 of `openapi-types` and 9 of the 14 of tRPC.

**Memory is where tsrs leads most clearly:**

| Peak memory of tsb against tsrs | 4 logical CPUs | 16 logical CPUs |
| --- | --- | --- |
| Checking, one thread | less on 2, by 1.09x and 1.11x; more on 13, by 1.06x to 1.34x | less on 2, by 1.09x and 1.11x; more on 13, by 1.05x to 1.33x |
| Checking, four checkers | less on 1, by 1.10x; level on 2; more on 12, by 1.25x to 1.76x | level on 2; more on 14, by 1.10x to 2.22x |
| Building | more on all 5, by 1.08x to 1.25x | more on all 5, by 1.28x to 1.62x |
| `--incremental` | less in 5, by 1.08x to 1.40x; level in 1; more in 14, by 1.18x to 1.51x | level in 1; more in 19, by 1.07x to 1.89x |
| `-b` | level in 1; more in 3, by 1.63x to 1.88x | level in 1; more in 3, by 1.77x to 2.42x |

VS Code takes 4.04 GiB with tsb, 2.64 with tsrs and 7.30 with `tsc`.

**Against `tsc`, tsb loses only on memory, and only with 16 CPUs and several checkers.** There it needs 1.07x to 1.37x as much
when checking 5 small projects, all of them below 180 MiB. It also needs 1.08x to 1.39x as much in 4 of the 20 rows of
`--incremental`, and with `-b` 1.16x from nothing and 1.09x after an edited function body. With 4 CPUs it needs less or as much in
every row.

## Where tsb is ahead of tsrs, and level

- **Building with 16 CPUs got faster since `43880c7`.** On average over the 5 projects tsb is now 1.07x as fast as tsrs, where the
  two were level (geometric means). tRPC was behind by 1.14x and is level. `146c8fb` sends transformed files to the threads that
  print them in groups, because each sending wakes all of these threads. With 4 CPUs the average stayed the same, 1.11x against
  1.10x.
- **Building TypeScript 5.9: ahead by 1.43x and 1.26x**, 563 ms against 804 with 4 CPUs and 731 against 918 with 16. With 4 CPUs,
  tsb is also ahead when building zod, by 1.13x.
- **`--incremental` when nothing changed: ahead in 9 of 10 rows**, by 1.08x to 1.65x. On tRPC with 16 CPUs it is level, because the
  runs vary by 26%; tsb was faster there in all 5 rounds, by 1.19x.
- **`--incremental` after an edited function body: ahead in 7 of 10 rows**, by 1.09x to 1.26x, and level in the other 3. tsb only
  skims the files that the edit can't reach. That happens when one file changed, its declarations stayed the same, and at least
  1 MB of declaration files can be left out.
- **`-b` on TypeScript 5.9: ahead in every step but the one without an edit**, by 1.19x to 1.77x. From nothing it takes 721 ms
  against 995 with 4 CPUs, and 594 against 1,052 with 16.
- **Checking: ahead in 3 of 61 rows, all with 4 CPUs.** They are effect with one thread, by 1.08x, and with four checkers, by
  1.11x, and TypeScript 5.9 with one thread, by 1.05x.
- **11 of the 28 leads are on TypeScript 5.9, the project in the profile.** With the plain build, 6 of the 11 are still ahead,
  among them `-b` from nothing on both machines, 4 are level, and checking with one thread on 4 CPUs is behind, by 1.14x.
- **Level: 87 rows.** tsb had the lower median in 44 of them, and tsrs in 43. In 10 of the 87 tsb was ahead by more than 5% and
  faster in all rounds or all but one, and in 4 tsrs was.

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
- The machines are virtual and have no hardware counters, so there are no instruction counts. "±" is above 25% in 11 places,
  all below 0.1 seconds, and at most 42%. A row with a large "±" counts as level more easily, whoever leads.
- **Three sets of times were taken twice**, because several times of `tsc` or tsrs were over 1.2x their best in earlier rounds. The run
  with fewer such times counts, whatever tsb did in it. The other one is kept in `benchmarks/results/`:
  - Checking with 4 CPUs: 4 of 60 in the first run and 9 in the second, so the first counts. It has tsb ahead in 3 rows, level in 24
    and behind in 3; the second, `20261224T1759Z-check-second-try.json`, in 4, 26 and none.
  - `--incremental` with 16 CPUs: 11 of 40 in the first run and 6 in the second, so the second counts. It has tsb ahead in 8 rows,
    level in 12 and behind in none; the first, `20261224T1750Z-incremental-16cpu-first-try.json`, in 6, 13 and 1. That one is Hono
    after an edited export, by 1.23x.
  - type-fest with 4 CPUs: 1 of 2 in the first run and none in the second, so the second counts. The first is
    `20261224T1756Z-type-fest-first-try.json`.

## Checking

`--noEmit` on every project: read, parse, bind and check, then report errors. The outputs compared are the errors. VS
Code runs only on the large machine, because it needs 10 GB, and only with four checkers, which is the default.

<!-- begin check, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `146c8fb`, 2026-12-24 17:42 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 6.6 ms | 4.6 ms | 4.1 ms |
| Program | 26.8 MB | 35.1 MB | 27.8 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 26 ms ±29% | 12 ms ±31%, **2.16x** | 12 ms ±22%, **2.29x** |
| errors | 44 ms ±17% | 18 ms ±23%, **2.49x** | 16 ms ±17%, **2.77x** |
| modules | 223 ms ±14% | 82 ms ±11%, **2.72x** | 82 ms ±7%, **2.72x** |
| types-react | 344 ms ±11% | 123 ms ±8%, **2.79x** | 136 ms ±9%, **2.52x** |
| types-node | 250 ms ±5% | 92 ms ±8%, **2.71x** | 95 ms ±12%, **2.63x** |
| openapi-types | 387 ms ±6% | 152 ms ±10%, **2.55x** | 146 ms ±10%, **2.66x** |
| typescript-5.9 | 1.92 s ±3% | 836 ms ±5%, **2.30x** | 792 ms ±4%, **2.43x** |
| typescript-5.9, plain build |  |  | 956 ms ±5%, **2.01x** |
| hono | 590 ms ±5% | 241 ms ±7%, **2.44x** | 249 ms ±3%, **2.37x** |
| hono-spec | 2.18 s ±4% | 870 ms ±4%, **2.51x** | 913 ms ±8%, **2.39x** |
| query-core | 1.36 s ±5% | 512 ms ±14%, **2.67x** | 517 ms ±8%, **2.64x** |
| react-query | 1.23 s ±4% | 492 ms ±8%, **2.50x** | 511 ms ±7%, **2.41x** |
| next-commerce | 480 ms ±5% | 187 ms ±11%, **2.57x** | 210 ms ±9%, **2.29x** |
| zod | 3.41 s ±3% | 1.17 s ±3%, **2.91x** | 1.13 s ±7%, **3.03x** |
| trpc | 2.30 s ±5% | 946 ms ±5%, **2.43x** | 974 ms ±5%, **2.36x** |
| effect (3 runs) | 9.24 s ±1% | 4.09 s ±3%, **2.26x** | 3.78 s ±2%, **2.44x** |

- tsb against tsc: **faster on** all 15 (2.29x to 3.03x).
- tsb against tsrs: **faster on** typescript-5.9, effect (1.05x to 1.08x); level on hello, errors, modules, types-node, openapi-types, hono, hono-spec, query-core, react-query, zod, trpc; **slower on** types-react, next-commerce (1.10x to 1.12x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.21x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 7 + 14 | 2 + 3 | 3 + 3 |
| errors | 10 + 18 | 4 + 6 | 5 + 6 |
| modules | 49 + 153 | 16 + 50 | 24 + 49 |
| types-react | 74 + 262 | 26 + 102 | 28 + 89 |
| types-node | 77 + 165 | 25 + 58 | 40 + 60 |
| openapi-types | 138 + 230 | 48 + 98 | 49 + 94 |
| typescript-5.9 | 334 + 1544 | 168 + 664 | 153 + 636 |
| typescript-5.9, plain build |  |  | 175 + 746 |
| hono | 171 + 341 | 66 + 146 | 68 + 168 |
| hono-spec | 353 + 1800 | 168 + 701 | 157 + 720 |
| query-core | 348 + 961 | 153 + 354 | 142 + 362 |
| react-query | 408 + 776 | 172 + 317 | 173 + 317 |
| next-commerce | 220 + 233 | 108 + 89 | 105 + 89 |
| zod | 304 + 3125 | 119 + 1042 | 116 + 922 |
| trpc | 710 + 1519 | 278 + 597 | 305 + 702 |
| effect (3 runs) | 995 + 8055 | 445 + 3516 | 420 + 3218 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 26 ms ±12% | 13 ms ±21%, **1.94x** | 11 ms ±20%, **2.29x** |
| errors | 39 ms ±8% | 16 ms ±27%, **2.34x** | 13 ms ±11%, **2.93x** |
| modules | 219 ms ±17% | 81 ms ±18%, **2.71x** | 85 ms ±14%, **2.59x** |
| types-react | 281 ms ±6% | 83 ms ±23%, **3.37x** | 80 ms ±5%, **3.50x** |
| types-node | 176 ms ±4% | 51 ms ±10%, **3.48x** | 50 ms ±19%, **3.49x** |
| openapi-types | 327 ms ±3% | 97 ms ±6%, **3.38x** | 108 ms ±11%, **3.02x** |
| typescript-5.9 | 1.14 s ±3% | 387 ms ±7%, **2.96x** | 372 ms ±5%, **3.07x** |
| typescript-5.9, plain build |  |  | 439 ms ±11%, **2.61x** |
| hono | 478 ms ±7% | 148 ms ±10%, **3.24x** | 142 ms ±15%, **3.36x** |
| hono-spec | 1.45 s ±4% | 389 ms ±6%, **3.73x** | 401 ms ±5%, **3.61x** |
| query-core | 810 ms ±5% | 171 ms ±6%, **4.75x** | 177 ms ±10%, **4.57x** |
| react-query | 805 ms ±4% | 193 ms ±7%, **4.17x** | 196 ms ±13%, **4.10x** |
| next-commerce | 445 ms ±5% | 124 ms ±17%, **3.60x** | 128 ms ±9%, **3.47x** |
| zod | 2.08 s ±2% | 490 ms ±8%, **4.24x** | 460 ms ±11%, **4.52x** |
| trpc | 1.62 s ±3% | 416 ms ±5%, **3.90x** | 429 ms ±4%, **3.78x** |
| effect (3 runs) | 5.07 s ±1% | 1.59 s ±5%, **3.19x** | 1.44 s ±3%, **3.53x** |
| type-fest (3 runs) | 14.10 s ±2% | 2.97 s ±2%, not comparable | 3.70 s ±2%, **3.81x** |

- tsb against tsc: **faster on** all 16 (2.29x to 4.57x).
- tsb against tsrs: **faster on** effect (1.11x); level on hello, errors, modules, types-react, types-node, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc; **slower on** openapi-types (1.12x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 6 + 10 | 2 + 4 | 4 + 3 |
| errors | 11 + 15 | 4 + 4 | 5 + 4 |
| modules | 59 + 141 | 18 + 48 | 18 + 48 |
| types-react | 65 + 199 | 25 + 54 | 20 + 46 |
| types-node | 55 + 112 | 11 + 28 | 16 + 26 |
| openapi-types | 138 + 158 | 39 + 61 | 48 + 44 |
| typescript-5.9 | 255 + 870 | 57 + 292 | 58 + 293 |
| typescript-5.9, plain build |  |  | 67 + 350 |
| hono | 124 + 318 | 41 + 110 | 28 + 100 |
| hono-spec | 263 + 1139 | 59 + 301 | 52 + 314 |
| query-core | 236 + 495 | 41 + 112 | 52 + 137 |
| react-query | 289 + 411 | 45 + 105 | 57 + 107 |
| next-commerce | 158 + 302 | 39 + 85 | 43 + 66 |
| zod | 223 + 1804 | 44 + 396 | 44 + 400 |
| trpc | 444 + 958 | 88 + 280 | 110 + 301 |
| effect (3 runs) | 636 + 4476 | 143 + 1389 | 157 + 1251 |
| type-fest (3 runs) | 283 + 13079 | 50 + 2482 | 51 + 3297 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261224T1742Z-check.json` and `benchmarks/results/20261224T1809Z-type-fest.json`.

<!-- end check, small machine -->

<!-- begin check, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `146c8fb`, 2026-12-24 17:39 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Startup and size:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| `--version` | 8.4 ms | 5.3 ms | 4.7 ms |
| Program | 26.8 MB | 35.1 MB | 27.8 MB |
| Library files beside it | 3.9 MB | 3.9 MB | 0.0 MB |

Wall time, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 30 ms ±23% | 13 ms ±38%, **2.35x** | 14 ms ±25%, **2.20x** |
| errors | 45 ms ±17% | 17 ms ±31%, **2.62x** | 16 ms ±27%, **2.78x** |
| modules | 237 ms ±12% | 83 ms ±23%, **2.84x** | 85 ms ±5%, **2.78x** |
| types-react | 371 ms ±13% | 134 ms ±7%, **2.77x** | 134 ms ±6%, **2.77x** |
| types-node | 259 ms ±7% | 97 ms ±7%, **2.68x** | 103 ms ±13%, **2.53x** |
| openapi-types | 428 ms ±9% | 163 ms ±8%, **2.63x** | 169 ms ±8%, **2.54x** |
| typescript-5.9 | 2.19 s ±5% | 897 ms ±8%, **2.44x** | 925 ms ±6%, **2.36x** |
| typescript-5.9, plain build |  |  | 1.15 s ±7%, **1.91x** |
| hono | 598 ms ±8% | 247 ms ±9%, **2.42x** | 266 ms ±8%, **2.25x** |
| hono-spec | 2.27 s ±5% | 885 ms ±8%, **2.56x** | 919 ms ±4%, **2.47x** |
| query-core | 1.43 s ±4% | 548 ms ±8%, **2.60x** | 548 ms ±8%, **2.60x** |
| react-query | 1.29 s ±4% | 525 ms ±7%, **2.46x** | 545 ms ±9%, **2.37x** |
| next-commerce | 497 ms ±3% | 189 ms ±6%, **2.63x** | 202 ms ±7%, **2.46x** |
| zod | 3.61 s ±3% | 1.27 s ±9%, **2.84x** | 1.24 s ±12%, **2.92x** |
| trpc | 2.41 s ±3% | 1.00 s ±9%, **2.40x** | 1.03 s ±3%, **2.34x** |
| effect (3 runs) | 9.85 s ±3% | 4.20 s ±6%, **2.34x** | 4.13 s ±1%, **2.39x** |

- tsb against tsc: **faster on** all 15 (2.20x to 2.92x).
- tsb against tsrs: level on hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.24x on typescript-5.9.

Milliseconds for parse and bind + check, one thread (`--singleThreaded`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 6 + 16 | 2 + 4 | 3 + 4 |
| errors | 12 + 20 | 5 + 6 | 5 + 6 |
| modules | 50 + 156 | 16 + 56 | 19 + 55 |
| types-react | 75 + 245 | 24 + 89 | 27 + 95 |
| types-node | 68 + 173 | 26 + 70 | 30 + 68 |
| openapi-types | 137 + 248 | 53 + 109 | 60 + 108 |
| typescript-5.9 | 343 + 1687 | 152 + 704 | 164 + 700 |
| typescript-5.9, plain build |  |  | 233 + 898 |
| hono | 147 + 356 | 64 + 148 | 71 + 183 |
| hono-spec | 351 + 1943 | 190 + 764 | 153 + 789 |
| query-core | 317 + 982 | 153 + 367 | 138 + 395 |
| react-query | 402 + 877 | 173 + 308 | 175 + 350 |
| next-commerce | 208 + 258 | 105 + 97 | 122 + 98 |
| zod | 285 + 3255 | 140 + 1182 | 134 + 1041 |
| trpc | 654 + 1542 | 290 + 608 | 296 + 648 |
| effect (3 runs) | 952 + 9396 | 468 + 3749 | 432 + 3551 |

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 25 ms ±8% | 17 ms ±8%, **1.45x** | 15 ms ±19%, **1.65x** |
| errors | 46 ms ±10% | 23 ms ±25%, **1.97x** | 19 ms ±7%, **2.39x** |
| modules | 214 ms ±9% | 86 ms ±24%, **2.50x** | 87 ms ±17%, **2.46x** |
| types-react | 287 ms ±10% | 97 ms ±23%, **2.95x** | 104 ms ±19%, **2.75x** |
| types-node | 169 ms ±11% | 57 ms ±24%, **2.96x** | 60 ms ±22%, **2.82x** |
| openapi-types | 357 ms ±8% | 117 ms ±16%, **3.05x** | 120 ms ±7%, **2.97x** |
| typescript-5.9 | 1.10 s ±3% | 418 ms ±9%, **2.64x** | 419 ms ±7%, **2.63x** |
| typescript-5.9, plain build |  |  | 517 ms ±3%, **2.13x** |
| hono | 437 ms ±5% | 150 ms ±4%, **2.91x** | 152 ms ±11%, **2.88x** |
| hono-spec | 1.37 s ±9% | 425 ms ±12%, **3.22x** | 434 ms ±9%, **3.16x** |
| query-core | 665 ms ±3% | 193 ms ±10%, **3.45x** | 181 ms ±11%, **3.68x** |
| react-query | 663 ms ±6% | 202 ms ±7%, **3.29x** | 197 ms ±10%, **3.36x** |
| next-commerce | 421 ms ±6% | 132 ms ±8%, **3.19x** | 126 ms ±8%, **3.33x** |
| zod | 1.95 s ±4% | 508 ms ±6%, **3.84x** | 493 ms ±8%, **3.96x** |
| trpc | 1.35 s ±6% | 411 ms ±7%, **3.29x** | 429 ms ±7%, **3.16x** |
| effect (3 runs) | 5.01 s ±7% | 1.67 s ±3%, **3.00x** | 1.63 s ±4%, **3.07x** |
| type-fest (3 runs) | 11.27 s ±1% | 3.55 s ±14%, not comparable | 4.21 s ±1%, **2.68x** |
| vscode (3 runs) | 27.04 s ±0% | 8.08 s ±2%, **3.34x** | 8.45 s ±0%, **3.20x** |

- tsb against tsc: **faster on** all 17 (1.65x to 3.96x).
- tsb against tsrs: level on hello, errors, modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, vscode.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.23x on typescript-5.9.

Milliseconds for parse and bind + check, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 5 + 10 | 2 + 3 | 13 + 5 |
| errors | 17 + 15 | 6 + 4 | 8 + 3 |
| modules | 50 + 166 | 30 + 52 | 32 + 59 |
| types-react | 62 + 203 | 22 + 54 | 30 + 61 |
| types-node | 48 + 105 | 13 + 31 | 24 + 49 |
| openapi-types | 145 + 191 | 53 + 57 | 54 + 65 |
| typescript-5.9 | 164 + 865 | 71 + 337 | 95 + 352 |
| typescript-5.9, plain build |  |  | 90 + 442 |
| hono | 95 + 298 | 35 + 94 | 40 + 132 |
| hono-spec | 162 + 1125 | 47 + 341 | 38 + 372 |
| query-core | 143 + 442 | 33 + 114 | 40 + 107 |
| react-query | 174 + 442 | 51 + 122 | 61 + 155 |
| next-commerce | 142 + 279 | 40 + 99 | 43 + 120 |
| zod | 160 + 1710 | 35 + 453 | 44 + 431 |
| trpc | 270 + 997 | 72 + 338 | 73 + 439 |
| effect (3 runs) | 354 + 4394 | 98 + 1552 | 69 + 1463 |
| type-fest (3 runs) | 188 + 10695 | 59 + 3168 | 55 + 3465 |
| vscode (3 runs) | 3650 + 23558 | 590 + 7875 | 778 + 8299 |

- type-fest, parallel, tsrs: not comparable (Types 3388646, expected 9227455).

From `benchmarks/results/20261224T1739Z-check-16cpu.json` and `benchmarks/results/20261224T1754Z-type-fest-16cpu.json` and `benchmarks/results/20261224T1756Z-vscode-16cpu.json`.

<!-- end check, large machine -->

## Building with declarations and maps

The same with files written: JavaScript, `.d.ts`, and source maps for both, with four checkers. The outputs compared are the errors and every
file written.

<!-- begin build, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `146c8fb`, 2026-12-24 17:50 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.39 s ±6% | 531 ms ±5%, **4.50x** | 470 ms ±7%, **5.08x** |
| trpc | 1.73 s ±4% | 466 ms ±17%, **3.72x** | 495 ms ±9%, **3.50x** |
| hono | 569 ms ±9% | 160 ms ±10%, **3.56x** | 148 ms ±9%, **3.84x** |
| query-core | 831 ms ±3% | 193 ms ±17%, **4.31x** | 189 ms ±15%, **4.39x** |
| typescript-5.9 | 2.03 s ±4% | 804 ms ±5%, **2.52x** | 563 ms ±4%, **3.60x** |
| typescript-5.9, plain build |  |  | 665 ms ±6%, **3.05x** |

- tsb against tsc: **faster on** all 5 (3.50x to 5.08x).
- tsb against tsrs: **faster on** zod, typescript-5.9 (1.13x to 1.43x); level on trpc, hono, query-core.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.18x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** all 5 (1.55x to 2.34x).
- Peak memory of tsb against tsrs: **more on** all 5 (1.08x to 1.25x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 206 + 1809 + 304 | 40 + 380 + 76 | 42 + 412 + 23 |
| trpc | 483 + 1103 + 150 | 85 + 306 + 82 | 106 + 309 + 37 |
| hono | 127 + 321 + 73 | 32 + 83 + 30 | 26 + 89 + 16 |
| query-core | 225 + 491 + 79 | 44 + 122 + 32 | 55 + 131 + 13 |
| typescript-5.9 | 245 + 868 + 908 | 63 + 316 + 411 | 59 + 300 + 178 |
| typescript-5.9, plain build |  |  | 63 + 343 + 208 |

From `benchmarks/results/20261224T1750Z-build.json`.

<!-- end build, small machine -->

<!-- begin build, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `146c8fb`, 2026-12-24 17:48 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 2.25 s ±4% | 614 ms ±22%, **3.67x** | 562 ms ±18%, **4.01x** |
| trpc | 1.51 s ±5% | 481 ms ±7%, **3.15x** | 474 ms ±15%, **3.19x** |
| hono | 503 ms ±3% | 171 ms ±21%, **2.94x** | 176 ms ±16%, **2.86x** |
| query-core | 766 ms ±10% | 210 ms ±17%, **3.65x** | 206 ms ±18%, **3.72x** |
| typescript-5.9 | 2.08 s ±8% | 918 ms ±12%, **2.27x** | 731 ms ±8%, **2.85x** |
| typescript-5.9, plain build |  |  | 836 ms ±11%, **2.49x** |

- tsb against tsc: **faster on** all 5 (2.85x to 4.01x).
- tsb against tsrs: **faster on** typescript-5.9 (1.26x); level on zod, trpc, hono, query-core.
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.14x on typescript-5.9.
- Peak memory of tsb against tsc: **less on** all 5 (1.07x to 1.87x).
- Peak memory of tsb against tsrs: **more on** all 5 (1.28x to 1.62x).

Milliseconds for parse and bind + check + emit, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod | 125 + 1670 + 116 | 41 + 439 + 51 | 38 + 456 + 27 |
| trpc | 267 + 997 + 118 | 56 + 299 + 47 | 61 + 325 + 39 |
| hono | 106 + 337 + 60 | 38 + 117 + 24 | 41 + 102 + 17 |
| query-core | 168 + 484 + 72 | 43 + 180 + 30 | 65 + 170 + 18 |
| typescript-5.9 | 212 + 989 + 938 | 71 + 419 + 452 | 99 + 412 + 228 |
| typescript-5.9, plain build |  |  | 92 + 593 + 263 |

From `benchmarks/results/20261224T1748Z-build-16cpu.json`.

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

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `146c8fb`, 2026-12-24 17:52 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.13 s ±2% | 464 ms ±4%, **4.59x** | 454 ms ±8%, **4.69x** |
| zod (no edit) | 264 ms ±3% | 56 ms ±9%, **4.67x** | 36 ms ±7%, **7.40x** |
| zod (edited body) | 299 ms ±6% | 70 ms ±7%, **4.24x** | 64 ms ±4%, **4.64x** |
| zod (edited export) | 1.84 s ±5% | 427 ms ±7%, **4.32x** | 423 ms ±5%, **4.36x** |
| trpc (first run) | 1.68 s ±4% | 417 ms ±3%, **4.03x** | 475 ms ±13%, **3.54x** |
| trpc (no edit) | 585 ms ±2% | 112 ms ±3%, **5.24x** | 80 ms ±16%, **7.29x** |
| trpc (edited body) | 622 ms ±3% | 127 ms ±8%, **4.89x** | 109 ms ±5%, **5.72x** |
| trpc (edited export) | 1.72 s ±3% | 450 ms ±7%, **3.81x** | 452 ms ±9%, **3.80x** |
| hono (first run) | 527 ms ±12% | 148 ms ±5%, **3.56x** | 142 ms ±8%, **3.72x** |
| hono (no edit) | 144 ms ±5% | 44 ms ±4%, **3.30x** | 26 ms ±14%, **5.44x** |
| hono (edited body) | 165 ms ±10% | 51 ms ±5%, **3.26x** | 41 ms ±8%, **4.02x** |
| hono (edited export) | 419 ms ±4% | 121 ms ±5%, **3.48x** | 119 ms ±10%, **3.53x** |
| query-core (first run) | 817 ms ±4% | 182 ms ±11%, **4.50x** | 183 ms ±14%, **4.47x** |
| query-core (no edit) | 279 ms ±9% | 53 ms ±5%, **5.29x** | 38 ms ±5%, **7.42x** |
| query-core (edited body) | 285 ms ±4% | 61 ms ±3%, **4.65x** | 58 ms ±42%, **4.95x** |
| query-core (edited export) | 737 ms ±2% | 173 ms ±6%, **4.26x** | 174 ms ±8%, **4.24x** |
| typescript-5.9 (first run) | 1.14 s ±3% | 383 ms ±8%, **2.98x** | 376 ms ±5%, **3.03x** |
| typescript-5.9 (first run), plain build |  |  | 449 ms ±5%, **2.54x** |
| typescript-5.9 (no edit) | 274 ms ±4% | 68 ms ±8%, **4.05x** | 54 ms ±7%, **5.07x** |
| typescript-5.9 (no edit), plain build |  |  | 57 ms ±4%, **4.82x** |
| typescript-5.9 (edited body) | 365 ms ±6% | 103 ms ±5%, **3.55x** | 92 ms ±14%, **3.98x** |
| typescript-5.9 (edited body), plain build |  |  | 112 ms ±21%, **3.25x** |
| typescript-5.9 (edited export) | 1.19 s ±7% | 381 ms ±14%, **3.12x** | 383 ms ±9%, **3.10x** |
| typescript-5.9 (edited export), plain build |  |  | 473 ms ±9%, **2.51x** |

- tsb against tsc: **faster on** all 20 (3.03x to 7.42x).
- tsb against tsrs: **faster on** zod (no edit), zod (edited body), trpc (no edit), trpc (edited body), hono (no edit), hono (edited body), query-core (no edit), typescript-5.9 (no edit) (1.09x to 1.65x); level on zod (first run), zod (edited export), trpc (edited export), hono (first run), hono (edited export), query-core (first run), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited body), typescript-5.9 (edited export); **slower on** trpc (first run) (1.14x).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.19x on typescript-5.9 (first run), 1.05x on typescript-5.9 (no edit), 1.22x on typescript-5.9 (edited body), 1.23x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** all 20 (1.05x to 2.61x).
- Peak memory of tsb against tsrs: **less on** zod (no edit), trpc (no edit), trpc (edited body), hono (no edit), query-core (no edit) (1.08x to 1.40x); level on query-core (edited body); **more on** zod (first run), zod (edited body), zod (edited export), trpc (first run), trpc (edited export), hono (first run), hono (edited body), hono (edited export), query-core (first run), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.18x to 1.51x).

From `benchmarks/results/20261224T1752Z-incremental.json`.

<!-- end incremental, small machine -->

<!-- begin incremental, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `146c8fb`, 2026-12-24 18:01 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| zod (first run) | 2.13 s ±3% | 589 ms ±25%, **3.61x** | 587 ms ±11%, **3.63x** |
| zod (no edit) | 227 ms ±22% | 71 ms ±31%, **3.18x** | 44 ms ±9%, **5.13x** |
| zod (edited body) | 230 ms ±6% | 77 ms ±11%, **2.97x** | 68 ms ±8%, **3.37x** |
| zod (edited export) | 1.83 s ±4% | 489 ms ±9%, **3.74x** | 456 ms ±12%, **4.01x** |
| trpc (first run) | 1.43 s ±3% | 406 ms ±4%, **3.52x** | 439 ms ±8%, **3.26x** |
| trpc (no edit) | 385 ms ±8% | 80 ms ±13%, **4.79x** | 67 ms ±26%, **5.72x** |
| trpc (edited body) | 445 ms ±5% | 111 ms ±6%, **4.03x** | 88 ms ±5%, **5.07x** |
| trpc (edited export) | 1.71 s ±3% | 474 ms ±5%, **3.60x** | 511 ms ±15%, **3.34x** |
| hono (first run) | 504 ms ±6% | 172 ms ±11%, **2.94x** | 174 ms ±16%, **2.90x** |
| hono (no edit) | 142 ms ±3% | 56 ms ±8%, **2.53x** | 35 ms ±5%, **4.03x** |
| hono (edited body) | 162 ms ±8% | 73 ms ±11%, **2.22x** | 62 ms ±6%, **2.60x** |
| hono (edited export) | 476 ms ±12% | 141 ms ±18%, **3.37x** | 151 ms ±10%, **3.15x** |
| query-core (first run) | 703 ms ±6% | 195 ms ±9%, **3.59x** | 203 ms ±7%, **3.46x** |
| query-core (no edit) | 198 ms ±4% | 58 ms ±7%, **3.39x** | 40 ms ±4%, **4.99x** |
| query-core (edited body) | 227 ms ±13% | 68 ms ±10%, **3.36x** | 58 ms ±7%, **3.88x** |
| query-core (edited export) | 719 ms ±8% | 221 ms ±9%, **3.25x** | 204 ms ±14%, **3.53x** |
| typescript-5.9 (first run) | 1.20 s ±7% | 481 ms ±6%, **2.49x** | 468 ms ±6%, **2.56x** |
| typescript-5.9 (first run), plain build |  |  | 600 ms ±8%, **1.99x** |
| typescript-5.9 (no edit) | 225 ms ±11% | 84 ms ±5%, **2.68x** | 78 ms ±7%, **2.89x** |
| typescript-5.9 (no edit), plain build |  |  | 80 ms ±7%, **2.83x** |
| typescript-5.9 (edited body) | 363 ms ±5% | 152 ms ±18%, **2.39x** | 139 ms ±20%, **2.62x** |
| typescript-5.9 (edited body), plain build |  |  | 168 ms ±16%, **2.16x** |
| typescript-5.9 (edited export) | 1.20 s ±4% | 428 ms ±6%, **2.80x** | 405 ms ±7%, **2.97x** |
| typescript-5.9 (edited export), plain build |  |  | 528 ms ±7%, **2.28x** |

- tsb against tsc: **faster on** all 20 (2.56x to 5.72x).
- tsb against tsrs: **faster on** zod (no edit), zod (edited body), trpc (edited body), hono (no edit), hono (edited body), query-core (no edit), query-core (edited body), typescript-5.9 (no edit) (1.08x to 1.61x); level on zod (first run), zod (edited export), trpc (first run), trpc (no edit), trpc (edited export), hono (first run), hono (edited export), query-core (first run), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited body), typescript-5.9 (edited export).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.28x on typescript-5.9 (first run), 1.02x on typescript-5.9 (no edit), 1.21x on typescript-5.9 (edited body), 1.30x on typescript-5.9 (edited export).
- Peak memory of tsb against tsc: **less on** zod (first run), zod (no edit), zod (edited export), trpc (first run), trpc (no edit), trpc (edited body), trpc (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (edited export) (1.08x to 1.73x); level on hono (first run), hono (no edit), hono (edited export); **more on** zod (edited body), hono (edited body), typescript-5.9 (no edit), typescript-5.9 (edited body) (1.08x to 1.39x).
- Peak memory of tsb against tsrs: level on trpc (no edit); **more on** zod (first run), zod (no edit), zod (edited body), zod (edited export), trpc (first run), trpc (edited body), trpc (edited export), hono (first run), hono (no edit), hono (edited body), hono (edited export), query-core (first run), query-core (no edit), query-core (edited body), query-core (edited export), typescript-5.9 (first run), typescript-5.9 (no edit), typescript-5.9 (edited body), typescript-5.9 (edited export) (1.07x to 1.89x).

From `benchmarks/results/20261224T1801Z-incremental-16cpu.json`.

<!-- end incremental, large machine -->

## Building a solution with `-b`

`-b` on TypeScript 5.9's own `src/`: 13 projects that refer to each other and write declarations, declaration maps and
build info. The steps are the same four, and the edited file is in `src/compiler`, on which 11 of the others depend. The
outputs compared are the errors and every file written, build info included.

<!-- begin solution, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `146c8fb`, 2026-12-24 17:55 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.32 s ±2% | 995 ms ±4%, **2.33x** | 721 ms ±6%, **3.22x** |
| typescript-5.9 solution (first run), plain build |  |  | 837 ms ±2%, **2.77x** |
| typescript-5.9 solution (no edit) | 31 ms ±3% | 20 ms ±11%, **1.53x** | 20 ms ±4%, **1.57x** |
| typescript-5.9 solution (no edit), plain build |  |  | 21 ms ±15%, **1.45x** |
| typescript-5.9 solution (edited body) | 393 ms ±5% | 190 ms ±6%, **2.06x** | 119 ms ±6%, **3.30x** |
| typescript-5.9 solution (edited body), plain build |  |  | 125 ms ±4%, **3.14x** |
| typescript-5.9 solution (edited export) | 2.47 s ±6% | 1000 ms ±1%, **2.47x** | 839 ms ±4%, **2.94x** |
| typescript-5.9 solution (edited export), plain build |  |  | 983 ms ±3%, **2.51x** |

- tsb against tsc: **faster on** all 4 (1.57x to 3.30x).
- tsb against tsrs: **faster on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.19x to 1.60x); level on typescript-5.9 solution (no edit).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.16x on typescript-5.9 solution (first run), 1.08x on typescript-5.9 solution (no edit), 1.05x on typescript-5.9 solution (edited body), 1.17x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** typescript-5.9 solution (first run), typescript-5.9 solution (no edit), typescript-5.9 solution (edited body) (1.09x to 1.29x); level on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsrs: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.63x to 1.88x).

From `benchmarks/results/20261224T1755Z-solution.json`.

<!-- end solution, small machine -->

<!-- begin solution, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `146c8fb`, 2026-12-24 17:53 UTC, medians of 5 runs. Build: profile-guided, trained on typescript-5.9.

Wall time, four checkers (`--checkers 4`):

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| typescript-5.9 solution (first run) | 2.32 s ±4% | 1.05 s ±6%, **2.20x** | 594 ms ±4%, **3.90x** |
| typescript-5.9 solution (first run), plain build |  |  | 681 ms ±10%, **3.41x** |
| typescript-5.9 solution (no edit) | 37 ms ±10% | 22 ms ±11%, **1.69x** | 22 ms ±14%, **1.71x** |
| typescript-5.9 solution (no edit), plain build |  |  | 22 ms ±18%, **1.72x** |
| typescript-5.9 solution (edited body) | 324 ms ±10% | 202 ms ±5%, **1.60x** | 144 ms ±4%, **2.24x** |
| typescript-5.9 solution (edited body), plain build |  |  | 162 ms ±19%, **2.00x** |
| typescript-5.9 solution (edited export) | 2.55 s ±9% | 1.15 s ±8%, **2.21x** | 908 ms ±13%, **2.80x** |
| typescript-5.9 solution (edited export), plain build |  |  | 1.28 s ±19%, **1.99x** |

- tsb against tsc: **faster on** all 4 (1.71x to 3.90x).
- tsb against tsrs: **faster on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.27x to 1.77x); level on typescript-5.9 solution (no edit).
- What `tools/release.sh` adds to the plain build, on the source that its profile was recorded on: 1.15x on typescript-5.9 solution (first run), 0.99x on typescript-5.9 solution (no edit), 1.12x on typescript-5.9 solution (edited body), 1.41x on typescript-5.9 solution (edited export).
- Peak memory of tsb against tsc: **less on** typescript-5.9 solution (no edit), typescript-5.9 solution (edited export) (1.30x to 1.43x); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body) (1.09x to 1.16x).
- Peak memory of tsb against tsrs: level on typescript-5.9 solution (no edit); **more on** typescript-5.9 solution (first run), typescript-5.9 solution (edited body), typescript-5.9 solution (edited export) (1.77x to 2.42x).

From `benchmarks/results/20261224T1753Z-solution-16cpu.json`.

<!-- end solution, large machine -->

## Memory and CPU time

From the same runs as the checking tables. Peak memory is the most the process had resident. CPU time counts all threads.

<!-- begin memory, small machine -->

**4 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 8 GiB. tsb at `146c8fb`, 2026-12-24 17:42 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 21 MiB / 22 MiB | 15 MiB / 15 MiB | 14 MiB / 14 MiB |
| errors | 27 MiB / 30 MiB | 17 MiB / 19 MiB | 16 MiB / 17 MiB |
| modules | 61 MiB / 65 MiB | 35 MiB / 38 MiB | 40 MiB / 59 MiB |
| types-react | 87 MiB / 105 MiB | 46 MiB / 55 MiB | 60 MiB / 87 MiB |
| types-node | 72 MiB / 83 MiB | 40 MiB / 45 MiB | 49 MiB / 63 MiB |
| openapi-types | 105 MiB / 109 MiB | 59 MiB / 63 MiB | 78 MiB / 110 MiB |
| typescript-5.9 | 233 MiB / 286 MiB | 117 MiB / 139 MiB | 156 MiB / 188 MiB |
| typescript-5.9, plain build |  |  | 159 MiB / 193 MiB |
| hono | 132 MiB / 186 MiB | 74 MiB / 99 MiB | 89 MiB / 134 MiB |
| hono-spec | 348 MiB / 447 MiB | 167 MiB / 211 MiB | 213 MiB / 280 MiB |
| query-core | 259 MiB / 302 MiB | 125 MiB / 144 MiB | 156 MiB / 191 MiB |
| react-query | 246 MiB / 288 MiB | 123 MiB / 143 MiB | 153 MiB / 184 MiB |
| next-commerce | 129 MiB / 155 MiB | 66 MiB / 82 MiB | 87 MiB / 126 MiB |
| zod | 502 MiB / 688 MiB | 193 MiB / 255 MiB | 229 MiB / 323 MiB |
| trpc | 405 MiB / 539 MiB | 209 MiB / 257 MiB | 259 MiB / 322 MiB |
| effect (3 runs) | 1.07 GiB / 1.25 GiB | 531 MiB / 604 MiB | 562 MiB / 605 MiB |
| type-fest (3 runs) | - / 4.91 GiB | - / 1.39 GiB | - / 1.42 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.34x to 2.19x).
- Peak memory of tsb against tsrs: **less on** hello, errors (1.09x to 1.11x); **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.06x to 1.34x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hello, errors, modules, types-react, types-node, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, type-fest (1.11x to 3.46x); level on openapi-types.
- Peak memory of tsb against tsrs: **less on** errors (1.10x); level on hello, effect; **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc (1.25x to 1.76x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 35 ms / 37 ms | 13 ms / 17 ms | 12 ms / 14 ms |
| errors | 57 ms / 102 ms | 18 ms / 31 ms | 16 ms / 27 ms |
| modules | 287 ms / 373 ms | 82 ms / 104 ms | 81 ms / 109 ms |
| types-react | 448 ms / 761 ms | 123 ms / 181 ms | 136 ms / 176 ms |
| types-node | 334 ms / 592 ms | 92 ms / 134 ms | 96 ms / 147 ms |
| openapi-types | 499 ms / 680 ms | 152 ms / 164 ms | 146 ms / 179 ms |
| typescript-5.9 | 2.21 s / 3.31 s | 835 ms / 953 ms | 792 ms / 983 ms |
| typescript-5.9, plain build |  |  | 956 ms / 1.19 s |
| hono | 745 ms / 1.52 s | 241 ms / 338 ms | 249 ms / 369 ms |
| hono-spec | 2.63 s / 4.59 s | 870 ms / 1.02 s | 912 ms / 1.11 s |
| query-core | 1.77 s / 2.93 s | 512 ms / 595 ms | 517 ms / 610 ms |
| react-query | 1.47 s / 2.82 s | 492 ms / 602 ms | 511 ms / 646 ms |
| next-commerce | 584 ms / 1.27 s | 186 ms / 286 ms | 210 ms / 308 ms |
| zod | 4.31 s / 7.03 s | 1.17 s / 1.49 s | 1.13 s / 1.41 s |
| trpc | 3.01 s / 5.47 s | 946 ms / 1.23 s | 974 ms / 1.28 s |
| effect (3 runs) | 10.65 s / 16.53 s | 4.09 s / 4.60 s | 3.78 s / 4.42 s |
| type-fest (3 runs) | - / 48.53 s | - / 9.21 s | - / 11.15 s |

From `benchmarks/results/20261224T1742Z-check.json` and `benchmarks/results/20261224T1809Z-type-fest.json`.

<!-- end memory, small machine -->

<!-- begin memory, large machine -->

**16 logical CPUs**, Intel(R) Xeon(R) Processor @ 2.60GHz, 31 GiB. tsb at `146c8fb`, 2026-12-24 17:39 UTC, medians of 7 runs. Build: profile-guided, trained on typescript-5.9.

Peak memory, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 22 MiB / 23 MiB | 15 MiB / 16 MiB | 14 MiB / 16 MiB |
| errors | 27 MiB / 32 MiB | 17 MiB / 21 MiB | 15 MiB / 20 MiB |
| modules | 64 MiB / 66 MiB | 35 MiB / 41 MiB | 40 MiB / 90 MiB |
| types-react | 89 MiB / 102 MiB | 46 MiB / 59 MiB | 60 MiB / 123 MiB |
| types-node | 74 MiB / 84 MiB | 40 MiB / 50 MiB | 49 MiB / 90 MiB |
| openapi-types | 108 MiB / 111 MiB | 59 MiB / 66 MiB | 78 MiB / 141 MiB |
| typescript-5.9 | 248 MiB / 289 MiB | 117 MiB / 155 MiB | 155 MiB / 244 MiB |
| typescript-5.9, plain build |  |  | 159 MiB / 248 MiB |
| hono | 132 MiB / 180 MiB | 74 MiB / 110 MiB | 89 MiB / 178 MiB |
| hono-spec | 342 MiB / 435 MiB | 167 MiB / 223 MiB | 214 MiB / 335 MiB |
| query-core | 255 MiB / 292 MiB | 125 MiB / 159 MiB | 156 MiB / 247 MiB |
| react-query | 235 MiB / 278 MiB | 123 MiB / 158 MiB | 153 MiB / 230 MiB |
| next-commerce | 128 MiB / 158 MiB | 66 MiB / 96 MiB | 87 MiB / 176 MiB |
| zod | 503 MiB / 632 MiB | 193 MiB / 264 MiB | 231 MiB / 388 MiB |
| trpc | 424 MiB / 528 MiB | 209 MiB / 272 MiB | 258 MiB / 372 MiB |
| effect (3 runs) | 1.07 GiB / 1.23 GiB | 531 MiB / 620 MiB | 560 MiB / 684 MiB |
| type-fest (3 runs) | - / 4.44 GiB | - / 1.40 GiB | - / 1.59 GiB |
| vscode (3 runs) | - / 7.30 GiB | - / 2.64 GiB | - / 4.04 GiB |

With one thread (`--singleThreaded`):

- Peak memory of tsb against tsc: **less on** all 15 (1.38x to 2.18x).
- Peak memory of tsb against tsrs: **less on** hello, errors (1.09x to 1.11x); **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect (1.05x to 1.33x).

With four checkers (`--checkers 4`):

- Peak memory of tsb against tsc: **less on** hello, errors, typescript-5.9, hono-spec, query-core, react-query, zod, trpc, effect, type-fest, vscode (1.18x to 2.79x); level on hono; **more on** modules, types-react, types-node, openapi-types, next-commerce (1.07x to 1.37x).
- Peak memory of tsb against tsrs: level on hello, errors; **more on** modules, types-react, types-node, openapi-types, typescript-5.9, hono, hono-spec, query-core, react-query, next-commerce, zod, trpc, effect, vscode (1.10x to 2.22x).

CPU time, one thread / four checkers:

| | tsc | tsrs | tsb |
| --- | ---: | ---: | ---: |
| hello | 42 ms / 38 ms | 13 ms / 29 ms | 14 ms / 26 ms |
| errors | 63 ms / 157 ms | 18 ms / 58 ms | 16 ms / 41 ms |
| modules | 330 ms / 434 ms | 84 ms / 132 ms | 85 ms / 121 ms |
| types-react | 486 ms / 932 ms | 134 ms / 226 ms | 134 ms / 213 ms |
| types-node | 368 ms / 890 ms | 97 ms / 181 ms | 103 ms / 204 ms |
| openapi-types | 599 ms / 860 ms | 163 ms / 225 ms | 169 ms / 221 ms |
| typescript-5.9 | 2.66 s / 4.09 s | 891 ms / 1.08 s | 925 ms / 1.14 s |
| typescript-5.9, plain build |  |  | 1.15 s / 1.38 s |
| hono | 804 ms / 2.00 s | 247 ms / 424 ms | 266 ms / 415 ms |
| hono-spec | 2.94 s / 6.31 s | 884 ms / 1.22 s | 919 ms / 1.32 s |
| query-core | 1.77 s / 3.78 s | 547 ms / 711 ms | 548 ms / 732 ms |
| react-query | 1.64 s / 3.70 s | 525 ms / 714 ms | 546 ms / 746 ms |
| next-commerce | 653 ms / 1.84 s | 189 ms / 371 ms | 203 ms / 371 ms |
| zod | 4.82 s / 9.18 s | 1.27 s / 1.63 s | 1.24 s / 1.65 s |
| trpc | 3.01 s / 7.30 s | 1.00 s / 1.37 s | 1.03 s / 1.52 s |
| effect (3 runs) | 11.68 s / 21.02 s | 4.20 s / 5.28 s | 4.13 s / 5.67 s |
| type-fest (3 runs) | - / 50.81 s | - / 11.39 s | - / 12.76 s |
| vscode (3 runs) | - / 143.30 s | - / 34.89 s | - / 37.35 s |

From `benchmarks/results/20261224T1739Z-check-16cpu.json` and `benchmarks/results/20261224T1754Z-type-fest-16cpu.json` and `benchmarks/results/20261224T1756Z-vscode-16cpu.json`.

<!-- end memory, large machine -->

## Stages

`benchmarks/micro.py` times one stage against the reference's Go code for it, on one thread, with files already in
memory. It gives a ratio only when both sides produce the same tokens, or the same tree (kind, start and end of every
node). Both stages match on all 994 files.

Medians of 5 processes, each with the best of 10 rounds, tsb at `146c8fb`, on the machine with 4 logical CPUs. This is a
`blood build --release` without a profile. The reference's time includes its garbage collection.

| Stage | Files | tsb | reference | tsb faster by |
| --- | --- | ---: | ---: | ---: |
| lex | TypeScript 5.9 compiler, 9.9 MB | 350 MB/s | 305 MB/s | 1.15x |
| lex | declaration files, 6.8 MB | 686 MB/s | 455 MB/s | 1.51x |
| lex | TSX, 5.0 MB | 268 MB/s | 250 MB/s | 1.07x |
| parse | TypeScript 5.9 compiler, 9.9 MB | 97 MB/s | 59 MB/s | 1.65x |
| parse | declaration files, 6.8 MB | 187 MB/s | 100 MB/s | 1.88x |
| parse | TSX, 5.0 MB | 60 MB/s | 32 MB/s | 1.88x |

The lexer is 8% to 17% slower here than at `e49164e`, though its source is the same. It lost that speed with `0ec00c2`, which only
changes how a program loads its files, so the compiler must translate or place the same code differently. Parsing, which
includes lexing, is at most 5% slower.

From `benchmarks/results/20261224T181257Z-stages.json`.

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
