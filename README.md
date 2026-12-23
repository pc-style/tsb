# tsb

A TypeScript compiler written in [Blood](https://blood-lang.org). It follows TypeScript 7.1.2: the same options, the same
diagnostics and, in the end, the same output.

It type-checks real projects and writes their JavaScript, declaration files and source maps. On the TypeScript 5.9 compiler,
zod, tRPC, effect, Hono, TanStack Query and a Next.js shop, its errors and every `.d.ts` file equal those of `tsc` 7.1.2, and on
the five whose JavaScript we compared, so does that.

One of the errors in [examples/mistakes](examples/mistakes/orders.ts):

```
examples/mistakes/orders.ts:10:55 - error TS2551: Property 'prize' does not exist on type '{ sku: string; price: number; }'. Did you mean 'price'?

10   return order.lines.reduce((sum, line) => sum + line.prize, 0);
                                                         ~~~~~
```

Still being written: building again after an edit with `--incremental` and `-b`, `--watch`, content mappers, and much of the
language server.
[COMPATIBILITY.md](COMPATIBILITY.md) has the results of TypeScript's own test suite, with every test in the total.

## Build

You need Blood 0.0.19, which links with clang and lld. On Debian or Ubuntu:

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

`tools/release.sh` builds a faster binary, and takes about four times as long. It records an instrumented tsb while that compiles
TypeScript's own source and tests, and builds again with the profile. It needs the source that `tools/swarm/setup.sh` installs, and
`llvm-profdata` (`sudo apt-get install llvm`).

Use an empty `--db` directory for each full build. In Blood 0.0.19 an incremental build of a package this size is several
times slower than a fresh one.

## Test

`tools/swarm/setup.sh` installs the TypeScript source and `tsc` 7.1.2 for comparison, in `~/ref`. The compiler never uses them.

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
| [PROGRESS.md](PROGRESS.md) | What works, who is on what, what was decided |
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
[NOTICE](NOTICE) says what comes from where.
