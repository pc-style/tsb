# tsb

A TypeScript compiler written in [Blood](https://blood-lang.org). It follows TypeScript 7.1.2: the same options, the same
diagnostics and, in the end, the same output.

It type-checks real projects and writes their JavaScript and source maps. On the TypeScript 5.9 compiler, zod, tRPC, effect,
Hono, TanStack Query and a Next.js shop, its errors equal those of `tsc` 7.1.2, and on the five we compiled, so does every
JavaScript file and source map.

One of the errors in [examples/mistakes](examples/mistakes/orders.ts):

```
examples/mistakes/orders.ts:10:55 - error TS2551: Property 'prize' does not exist on type '{ sku: string; price: number; }'. Did you mean 'price'?

10   return order.lines.reduce((sum, line) => sum + line.prize, 0);
                                                         ~~~~~
```

**Declaration files, `--build`, `--incremental`, `--watch` and the language server are being written** and don't work yet.
[COMPATIBILITY.md](COMPATIBILITY.md) has the results of TypeScript's own test suite, with every test in the total.

## Build

You need Blood 0.0.19 and nothing else.

```
blood --db /tmp/tsb-db build --release --lto thin -o build/tsb
```

Then `build/tsb` takes the same command line as `tsc`: `build/tsb -p PROJECT`, or `build/tsb FILE.ts`. [examples/](examples)
has two small projects to try.

Use an empty `--db` directory for each full build. In Blood 0.0.19 an incremental build of a package this size is several
times slower than a fresh one.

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
