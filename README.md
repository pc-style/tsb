# tsb

A TypeScript compiler written in [Blood](https://blood-lang.org). It follows TypeScript 7.1.2: the same options, the same
diagnostics and, in the end, the same output.

**It can't type-check a program yet.** The scanner, the parser and the printer work, and the checker is being ported.
[COMPATIBILITY.md](COMPATIBILITY.md) has the results of TypeScript's own test suite, with every test in the total.

## Build

You need Blood 0.0.19 and nothing else.

```
blood --db /tmp/tsb-db build -o build/tsb
```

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
