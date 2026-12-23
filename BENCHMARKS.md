# Benchmarks

tsb against Microsoft's `tsc` 7.1.2 and tsrs 7.1.0, the Rust port of the same compiler, on pinned versions of real
projects. **The final tables are due on December 23 at about 06:00 UTC.** Until then this is what an earlier run showed
(7 runs, 4 logical CPUs, tsb at `df0c1ac`, `benchmarks/results/20261223T0310Z-check.json`):

- Checking on one thread, tsb was 1.00x to 1.43x as fast as `tsc` on 15 projects. It was slower on none, and level on
  TypeScript 5.9, Hono and next-commerce.
- tsrs was 1.45x to 2.55x faster than tsb on every project.

## Where tsb is slower

- **Than tsrs: everywhere so far**, in checking, building and rebuilding. tsb also uses up
  to 2.2x its memory, and less only on the two smallest projects.
- **Than `tsc`: `--incremental` and `-b` with several checkers**, whenever much has to be checked. tsb uses one checker
  there whatever `--checkers` says, at `d8c1eab`. On one thread tsb is ahead in both.

Each section below lists, under its tables, the projects on which tsb is faster, level and slower.

## What counts as a result

A speed ratio appears only when both compilers did the same work:

- They exit with the same code and report the same errors at the same positions.
- Where files are written, every file of every timed run has the same bytes as `tsc`'s.
- When only checking, they also load the same number of files and lines, and create at least 80% of `tsc`'s types.
  Otherwise a project without errors would reward skipping checks.

Anything else is labeled "not comparable", with the reason under the table, and gets no ratio.

Every compiler gets the same project and flags and runs in the same directory. Runs are interleaved, and the order
rotates each round. One run of each compiler comes first and isn't counted. Times are medians of 7 runs, or of the number
that the table or the row names; the largest projects get 3. "±" is half the distance between the fastest and slowest run. A bold ratio
is how many times faster than `tsc` that compiler is; below 1.00x it is slower. Files go to memory, not to a disk, except
for `-b`.

- Each table names the commit and the kind of build of the tsb it timed. `tsc` and tsrs are the binaries that their npm
  packages contain.
- **A profile-guided tsb has seen the typescript-5.9 project before.** `tools/release.sh` compiles tsb twice, the second
  time with a profile of the first one at work, and it records that profile on TypeScript's compiler and type system
  tests. 99% of those compiler lines are also in typescript-5.9, and most of the solution depends on them, so these two
  can look better than unseen code would. So the row under each of theirs times the same commit built without the profile
  and with the same other flags. No other project here is in the profile.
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

Not run yet.

<!-- end check, small machine -->

<!-- begin check, large machine -->

Not run yet.

<!-- end check, large machine -->

## Building with declarations and maps

The same with files written: JavaScript, `.d.ts`, and source maps for both, with four checkers. The outputs compared are the errors and every
file written.

<!-- begin build, small machine -->

Not run yet.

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

Not run yet.

<!-- end incremental, small machine -->

<!-- begin incremental, large machine -->

Not run yet.

<!-- end incremental, large machine -->

## Building a solution with `-b`

`-b` on TypeScript 5.9's own `src/`: 13 projects that refer to each other and write declarations, declaration maps and
build info. The steps are the same four, and the edited file is in `src/compiler`, on which 11 of the others depend. The
outputs compared are the errors and every file written, build info included.

<!-- begin solution, small machine -->

Not run yet.

<!-- end solution, small machine -->

<!-- begin solution, large machine -->

Not run yet.

<!-- end solution, large machine -->

## Memory and CPU time

From the same runs as the checking tables. Peak memory is the most the process had resident. CPU time counts all threads.

<!-- begin memory, small machine -->

Not run yet.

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

Two projects are too big for a small machine and are skipped unless named. `type-fest` creates 6.4 million types and takes
`tsc` 5 GB with four checkers. `vscode` is VS Code's `src`: 12,834 files and 5.1 million lines, and 10 GB. It reports
errors about Electron, whose types its own build downloads and this setup doesn't. It has no recorded result yet.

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
