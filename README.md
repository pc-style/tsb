# tsb

A TypeScript compiler written in [Blood](https://blood-lang.org). It follows TypeScript 7.1.2: the same options, the same
errors and the same output.

**It is new, and has only run on x86-64 Linux.** AI agents wrote it in about two days in December 2026, so try it beside `tsc` before
you rely on it. It isn't affiliated with Microsoft or with the TypeScript or Blood projects.

It checks types, writes JavaScript, declaration files and source maps, builds projects with `-b` and `--incremental`, watches
files, runs content mappers, and serves editors with `--lsp`. The errors it reports equal those of `tsc` 7.1.2, byte for byte, on
the 15 projects in our benchmarks, on VS Code (12,834 files), on 777 configs of 16 other repositories, and on 371 npm packages.
Every file it writes for VS Code is the same as well. [COMPATIBILITY.md](COMPATIBILITY.md) has the
results of TypeScript's own test suite, with every test in the total, and [PROGRESS.md](PROGRESS.md) lists what is missing or
different.

On 16 projects and VS Code, the binary that `tools/release.sh` builds checks 1.6 to 4.6 times as fast as `tsc`, Microsoft's compiler
in Go. The plain build below is slower; on TypeScript 5.9 it was 1.9 to 2.6 times as fast as `tsc`. Compared with tsrs, a port of the
same compiler to Rust, `tsb` is ahead in 3 of 61 comparisons when checking, level in 55 and behind in 3, by at most 1.12 times.
tsrs needs less memory: `tsb` took up to 2.2 times as much. [BENCHMARKS.md](BENCHMARKS.md) has every measurement and how to repeat
it.

One of the errors in [examples/mistakes](examples/mistakes/orders.ts):

```
examples/mistakes/orders.ts:10:55 - error TS2551: Property 'prize' does not exist on type '{ sku: string; price: number; }'. Did you mean 'price'?

10   return order.lines.reduce((sum, line) => sum + line.prize, 0);
                                                         ~~~~~
```

## Download

For x86-64 Linux with glibc 2.38 or newer, such as Ubuntu 24.04:

```
curl -fsSLO https://github.com/pc-style/tsb/releases/download/v0.1.0/tsb-v0.1.0-linux-x64.tar.gz
tar -xzf tsb-v0.1.0-linux-x64.tar.gz
tsb-v0.1.0-linux-x64/tsb --noEmit -p PROJECT
```

This is the binary that BENCHMARKS.md timed. `tsb --version` prints 7.1.2, the version of TypeScript that it follows.

## Build

You need Blood 0.0.19, which links with clang and lld, and a machine with more than 8 GB of memory. On Debian or Ubuntu:

```
sudo apt-get install clang lld
curl -fsSL https://github.com/anomalyco/blood/raw/v0.0.19/tools/install/install.sh -o install.sh
sh install.sh --version 0.0.19
```

Then, in this folder:

```
blood --db /tmp/tsb-db build --release --lto thin --symbols -o build/tsb
strip -S build/tsb
```

With `--symbols`, a crash report names the functions that led to it; `strip -S` takes out the debug information, which that
doesn't need. The binary needs nothing else: TypeScript's library declarations are inside it. It takes the same command line as `tsc`: `build/tsb -p PROJECT`, or `build/tsb FILE.ts`. [examples/](examples)
has small projects to try, and a linter and a codemod written with tsb as a library.

`tools/release.sh` builds the faster binary that the benchmarks use. On 4 CPUs it took 46 minutes, and the build above takes 7.
It records an instrumented tsb while that compiles TypeScript's own source and tests, and builds again with the profile. On Linux
it then records and builds once more, because the first profile changes which functions are inlined. It needs the source that
`tools/setup.sh` installs, and `llvm-profdata` (`sudo apt-get install llvm`). On Linux its crash reports name only the
function that crashed, because it also leaves out the frame pointers that a longer report needs.

Use an empty `--db` directory for each full build. In Blood 0.0.19 an incremental build of a package this size is several
times slower than a fresh one.

## Test

`tools/setup.sh` installs the TypeScript source and `tsc` 7.1.2 for comparison, in `~/ref`. The compiler never uses them.

```
blood --db /tmp/tsb-db build tsb_test.main -o build/tsb-test --dev --opt 2
build/tsb-test check                                            # all of TypeScript's own compiler tests, in about a minute
python3 -I tests/differential/mutate.py --count 1000            # programs changed at random, compared with tsc
python3 -I benchmarks/run.py zod --compilers tsc,tsb            # a real project: errors and time
```

## Read more

| Page | What it answers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the compiler stores a program, and why |
| [PROGRESS.md](PROGRESS.md) | What works, what differs from `tsc`, what is missing |
| [ROADMAP.md](ROADMAP.md) | What comes next, and how each step is checked |
| [COMPATIBILITY.md](COMPATIBILITY.md) | How many of TypeScript's tests pass |
| [BENCHMARKS.md](BENCHMARKS.md) | How fast it is, and how that is measured |
| [BLOOD_LIMITATIONS.md](BLOOD_LIMITATIONS.md) | What Blood 0.0.19 refuses, and the workarounds |
| [PORTING.md](PORTING.md) | How the reference's Go code becomes Blood |
| [AGENTS.md](AGENTS.md) | How to work in this repository |

The compiler's own code is Blood only. The Go and Python under `tools/` and `benchmarks/` generate tables, draft ports and
run comparisons. The reference compilers are used to test `tsb`, never to do its work.

## License

Apache License 2.0; see [LICENSE](LICENSE). Most of `src/` is a port of TypeScript's Go code, Copyright (c) Microsoft Corporation;
[NOTICE](NOTICE) says what comes from where, and what the binary contains.
