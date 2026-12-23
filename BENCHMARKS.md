# Benchmarks

**tsb has no comparable result yet: it can't check these projects.** The tables below are the numbers it has to beat:
Microsoft's `tsc` 7.1.2, and tsrs 7.1.0, the Rust port of the same compiler.

## What counts as a result

A speed ratio appears only when both compilers did the same work. Before any timing, each one runs once and must load the
same number of files and lines, exit with the same code, and report the same errors at the same positions. A compiler
that creates fewer than 80% of `tsc`'s types also fails, because a project without errors would otherwise reward skipping
checks. Anything else is labeled "not comparable", with the reason, and gets no ratio.

Every compiler gets the same project and the same flags, and runs in the same directory: `--noEmit --incremental false
--composite false --pretty false`, plus `--singleThreaded` or `--checkers 4`. Runs are interleaved and the order rotates
each round. "±" is half the distance between the fastest and slowest run. A bold ratio is how many times faster than
`tsc` that compiler is.

- `tsc` is the native binary from the npm package, called directly. Its garbage collector runs on other cores even with
  `--singleThreaded`, so its CPU time is higher than its wall time there.
- `tsrs` runs in its default mode, which follows `tsc`'s order of work. `tsrs-fast` adds `--fast`: extra caches and its
  own scheduling.
- With `--singleThreaded`, tsrs also gets `RAYON_NUM_THREADS=1` and tsb gets `BLOOD_THREADS=1`, so their parsers use one
  thread too.

## Results

The machine is a virtual one with 4 logical CPUs on 2 cores. It has no hardware counters, so there are no instruction
counts. Treat differences below 5% as noise.

<!-- begin baseline -->

From `benchmarks/results/20261222T2345Z-baseline.json`.

**One thread (`--singleThreaded`): wall time**

| Project | tsc | tsrs | tsrs-fast |
| --- | ---: | ---: | ---: |
| hello | 21 ms ±13% | 11 ms ±20%, **1.9x** | 11 ms ±19%, **1.9x** |
| errors | 40 ms ±20% | 17 ms ±80%, **2.4x** | 17 ms ±19%, **2.3x** |
| modules | 236 ms ±12% | 84 ms ±13%, **2.8x** | 83 ms ±7%, **2.8x** |
| types-react | 339 ms ±11% | 121 ms ±32%, **2.8x** | 129 ms ±11%, **2.6x** |
| types-node | 306 ms ±11% | 101 ms ±23%, **3.0x** | 96 ms ±18%, **3.2x** |
| openapi-types | 491 ms ±18% | 175 ms ±28%, **2.8x** | 154 ms ±13%, **3.2x** |
| typescript-5.9 | 1.88 s ±3% | 815 ms ±4%, **2.3x** | 820 ms ±7%, **2.3x** |
| hono | 552 ms ±6% | 236 ms ±5%, **2.3x** | 237 ms ±7%, **2.3x** |
| hono-spec | 2.11 s ±4% | 836 ms ±5%, **2.5x** | 816 ms ±4%, **2.6x** |
| query-core | 1.34 s ±4% | 491 ms ±4%, **2.7x** | 495 ms ±15%, **2.7x** |
| react-query | 1.29 s ±8% | 509 ms ±7%, **2.5x** | 524 ms ±13%, **2.5x** |
| next-commerce | 493 ms ±6% | 191 ms ±10%, **2.6x** | 207 ms ±12%, **2.4x** |
| zod | 3.26 s ±5% | 1.09 s ±4%, **3.0x** | 1.07 s ±4%, **3.0x** |
| trpc | 2.29 s ±2% | 955 ms ±3%, **2.4x** | 945 ms ±7%, **2.4x** |
| effect | 9.32 s ±7% | 4.08 s ±7%, **2.3x** | 3.93 s ±2%, **2.4x** |

**One thread (`--singleThreaded`): CPU time and peak memory**

| Project | tsc | tsrs | tsrs-fast |
| --- | ---: | ---: | ---: |
| hello | 27 ms, 21 MiB | 11 ms, 15 MiB | 11 ms, 15 MiB |
| errors | 52 ms, 27 MiB | 17 ms, 17 MiB | 17 ms, 17 MiB |
| modules | 299 ms, 60 MiB | 84 ms, 35 MiB | 83 ms, 35 MiB |
| types-react | 468 ms, 89 MiB | 122 ms, 46 MiB | 130 ms, 46 MiB |
| types-node | 416 ms, 71 MiB | 101 ms, 39 MiB | 96 ms, 40 MiB |
| openapi-types | 635 ms, 105 MiB | 174 ms, 59 MiB | 154 ms, 59 MiB |
| typescript-5.9 | 2.14 s, 230 MiB | 816 ms, 117 MiB | 821 ms, 115 MiB |
| hono | 683 ms, 132 MiB | 236 ms, 74 MiB | 237 ms, 70 MiB |
| hono-spec | 2.53 s, 346 MiB | 836 ms, 167 MiB | 814 ms, 161 MiB |
| query-core | 1.66 s, 260 MiB | 491 ms, 125 MiB | 496 ms, 115 MiB |
| react-query | 1.52 s, 245 MiB | 508 ms, 123 MiB | 525 ms, 113 MiB |
| next-commerce | 596 ms, 130 MiB | 191 ms, 66 MiB | 207 ms, 62 MiB |
| zod | 4.02 s, 505 MiB | 1.09 s, 193 MiB | 1.07 s, 185 MiB |
| trpc | 2.90 s, 410 MiB | 954 ms, 209 MiB | 945 ms, 189 MiB |
| effect | 11.24 s, 1.06 GiB | 4.08 s, 531 MiB | 3.92 s, 522 MiB |

**Four checkers (`--checkers 4`): wall time**

| Project | tsc | tsrs | tsrs-fast |
| --- | ---: | ---: | ---: |
| hello | 21 ms ±5% | 13 ms ±9%, **1.6x** | 14 ms ±8%, **1.5x** |
| errors | 39 ms ±8% | 18 ms ±11%, **2.2x** | 19 ms ±9%, **2.0x** |
| modules | 222 ms ±9% | 82 ms ±29%, **2.7x** | 70 ms ±11%, **3.2x** |
| types-react | 289 ms ±9% | 84 ms ±12%, **3.5x** | 70 ms ±14%, **4.1x** |
| types-node | 200 ms ±4% | 56 ms ±16%, **3.6x** | 48 ms ±16%, **4.1x** |
| openapi-types | 334 ms ±9% | 102 ms ±18%, **3.3x** | 116 ms ±19%, **2.9x** |
| typescript-5.9 | 1.11 s ±2% | 363 ms ±3%, **3.1x** | 306 ms ±4%, **3.6x** |
| hono | 462 ms ±5% | 132 ms ±3%, **3.5x** | 108 ms ±15%, **4.3x** |
| hono-spec | 1.38 s ±2% | 360 ms ±6%, **3.8x** | 262 ms ±11%, **5.3x** |
| query-core | 793 ms ±8% | 195 ms ±14%, **4.1x** | 176 ms ±18%, **4.5x** |
| react-query | 791 ms ±4% | 191 ms ±11%, **4.1x** | 174 ms ±11%, **4.5x** |
| next-commerce | 457 ms ±4% | 127 ms ±8%, **3.6x** | 110 ms ±10%, **4.2x** |
| zod | 2.07 s ±7% | 473 ms ±8%, **4.4x** | 383 ms ±14%, **5.4x** |
| trpc | 1.55 s ±4% | 394 ms ±5%, **3.9x** | 329 ms ±11%, **4.7x** |
| effect | 5.25 s ±5% | 1.58 s ±8%, **3.3x** | 1.21 s ±11%, **4.3x** |

**Four checkers (`--checkers 4`): CPU time and peak memory**

| Project | tsc | tsrs | tsrs-fast |
| --- | ---: | ---: | ---: |
| hello | 30 ms, 22 MiB | 17 ms, 15 MiB | 22 ms, 16 MiB |
| errors | 105 ms, 30 MiB | 33 ms, 19 MiB | 38 ms, 20 MiB |
| modules | 379 ms, 64 MiB | 105 ms, 38 MiB | 139 ms, 44 MiB |
| types-react | 804 ms, 104 MiB | 180 ms, 55 MiB | 190 ms, 62 MiB |
| types-node | 673 ms, 83 MiB | 147 ms, 45 MiB | 142 ms, 46 MiB |
| openapi-types | 765 ms, 109 MiB | 184 ms, 63 MiB | 195 ms, 63 MiB |
| typescript-5.9 | 3.29 s, 289 MiB | 896 ms, 138 MiB | 903 ms, 141 MiB |
| hono | 1.48 s, 181 MiB | 318 ms, 99 MiB | 310 ms, 96 MiB |
| hono-spec | 4.50 s, 436 MiB | 963 ms, 212 MiB | 941 ms, 208 MiB |
| query-core | 3.00 s, 308 MiB | 653 ms, 144 MiB | 612 ms, 135 MiB |
| react-query | 2.77 s, 291 MiB | 591 ms, 145 MiB | 590 ms, 139 MiB |
| next-commerce | 1.29 s, 155 MiB | 288 ms, 82 MiB | 291 ms, 84 MiB |
| zod | 7.05 s, 684 MiB | 1.47 s, 255 MiB | 1.43 s, 251 MiB |
| trpc | 5.26 s, 540 MiB | 1.15 s, 256 MiB | 1.17 s, 251 MiB |
| effect | 17.30 s, 1.25 GiB | 4.63 s, 604 MiB | 4.54 s, 601 MiB |

<!-- end baseline -->

### Checking takes most of the time

On the six projects compared (types-node, typescript-5.9, hono-spec, zod, trpc, effect), checking is 67% to 90% of
`tsc`'s single-threaded time and parsing 7% to 24%. tsrs parses those projects 2.2x to 3.7x faster than `tsc`.

In its default mode tsrs reports exactly `tsc`'s instantiation count on all six, in both modes. tsb's count should match
too: a difference means the checker did different work, even when the errors agree.

## Stages

`benchmarks/micro.py` times one stage against the reference's Go code for it, on one thread, with files already in
memory. It gives a ratio only when both sides produce the same tokens, or the same tree (kind, start and end of every
node). Both stages match on all 994 files.

This is a quick look, not a baseline: one process, best of 3 rounds, tsb at `8f070ab`, on the machine above. The
reference's time includes its garbage collection.

| Stage | Files | tsb | reference | tsb faster by |
| --- | --- | ---: | ---: | ---: |
| lex | TypeScript 5.9 compiler, 9.9 MB | 388 MB/s | 300 MB/s | 1.29x |
| lex | declaration files, 6.8 MB | 687 MB/s | 424 MB/s | 1.62x |
| lex | TSX, 5.0 MB | 282 MB/s | 241 MB/s | 1.17x |
| parse | TypeScript 5.9 compiler, 9.9 MB | 71 MB/s | 63 MB/s | 1.14x |
| parse | declaration files, 6.8 MB | 111 MB/s | 89 MB/s | 1.25x |
| parse | TSX, 5.0 MB | 44 MB/s | 31 MB/s | 1.43x |

A profile of the parse stage on the compiler sources (`perf`, software clock, 6,267 samples) shows no single hot spot:

- `Scanner.scan` and `scan_ascii_word` take 15%.
- `next_child`, `adopt_children` and `slot`, which walk a node's children, take 10%.
- `Atoms.probe`, `intern` and `bytes` take 8%.
- `Scanner.new` takes 2.7%.

The node columns in `Ast.new_node` account for 174 of the 270 MiB allocated, in vectors that grow as nodes arrive.
Reserving them from the text's length should remove most of that. Nobody has measured the gain yet.

## Projects

`benchmarks/corpora.json` pins every project to a commit and its dependencies to a lockfile or exact versions.
`benchmarks/expected/<project>.json` records what `tsc` 7.1.2 reports: files, lines, types and every error. tsb's
output has to match it.

`type-fest` is pinned but has no expected result yet. It needs about 5 GB, so it is skipped unless named.

Some configurations need a small change to run under TypeScript 7, such as dropping `baseUrl`. The change is in
`corpora.json`, and every compiler gets the same one.

## Run it yourself

```sh
python3 -I benchmarks/corpora.py list                      # projects and where their tsconfig is
python3 -I benchmarks/corpora.py fetch                     # into ~/ref/corpora, about a minute and 4 GB
python3 -I benchmarks/run.py zod hono --label my-change    # tsc, tsrs and build/tsb, both modes
python3 -I benchmarks/run.py zod --compilers tsc,tsb --modes single --runs 3 --no-save
tools/parse_oracle/build.sh                               # once, installs Go for the next line
python3 -I benchmarks/micro.py lex parse                  # single stages against the reference's code
```

Results are saved to `benchmarks/results/` with every sample, the machine, versions, binary hashes, commands and phase
times. `--publish FILE` replaces the tables here with those of a results file.
