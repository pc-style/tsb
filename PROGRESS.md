# Progress

This page lets a new lead take over. It covers the deadline, what works, who owns what, and the decisions that bind everyone.
ROADMAP.md has the order of the remaining work, and COMPATIBILITY.md has the measured results.

- Started 2026-12-22T23:22:37Z. **Deadline 2026-12-23T06:22:37Z**, also in `DEADLINE`. It doesn't move.
- State as of 2026-12-23T02:00Z: `tsb` type-checks and writes JavaScript and source maps. COMPATIBILITY.md has the pass counts.
  On the real projects in benchmarks/ its errors equal `tsc`'s, byte for byte. Declaration files, parallel checking, incremental
  and project builds, and a language server are under way.
- All threads share one Claude subscription: 34% left at 00:05Z, 21% at 01:41Z, about 0.1 points a minute with ten threads
  working. It resets at 06:00Z. A thread that hits the limit stops with an error, and needs a message to go on.

## How the swarm works

The lead thread is [T-01a2a00f](https://ampcode.com/threads/T-01a2a00f-d1e6-76c5-ba66-ae925edaeb8e). Only the lead creates
threads. Every engineer is an Amp thread on its own orb, running Claude Opus 5.6, and lands on `main` of a private git server
that runs on the lead's orb (service `swarm-git`, bare repository `/home/user/git/ts.git`). Nothing is pushed anywhere else.
AGENTS.md has the rules, PORTING.md says how Go becomes Blood, and ARCHITECTURE.md explains the design.

To take over: check `amp orb service status swarm-git` and `swarm-queue`, read the last commits, run the three checks under
"Checks", then message the threads below in the order of ROADMAP.md. A finished thread keeps its context, so give new work to
the thread that wrote the code.

## Who owns what

| Thread | Area | Doing at 02:00Z |
|---|---|---|
| [01](https://ampcode.com/threads/T-01a2a017-d424-7142-98b8-7d8315cde955) | Blood toolchain, `src/core`, BLOOD_LIMITATIONS.md | parallel checkers, then profiles |
| [04](https://ampcode.com/threads/T-01a2a017-e3f0-763e-aeda-0ad420320ad2) | text, atoms, paths, numbers | done |
| [05](https://ampcode.com/threads/T-01a2a017-ee7e-72a1-8eda-0e34a40faab9) | scanner | done |
| [07](https://ampcode.com/threads/T-01a2a017-fa9d-7487-a25e-345d58b3da46) | parser core | done |
| [08](https://ampcode.com/threads/T-01a2a018-0a49-7231-90cc-17f1af079610) | types, JSX and JSDoc syntax | done |
| [10](https://ampcode.com/threads/T-01a2a018-1722-74c6-87d9-2f0634cd540c) | node utilities, binder, name resolver | done |
| [15](https://ampcode.com/threads/T-01a2a018-20b7-77ab-870b-21072145c2b6) | file system, module resolution | done |
| [15b](https://ampcode.com/threads/T-01a2a018-2b58-74cb-8d5b-d8c53d67ba90) | options, tsconfig, command line | project references, `--build`, `--watch` |
| [16](https://ampcode.com/threads/T-01a2a018-5d92-71ad-bc0e-c6ae78ffdae0) | printer, JavaScript transforms, `tools/port` | last wrong JavaScript baselines |
| [17](https://ampcode.com/threads/T-01a2a018-392c-7688-be1d-85a7afa5e212) | diagnostics, program, output files, `src/cli` | `--incremental`, `.tsbuildinfo` |
| [18](https://ampcode.com/threads/T-01a2a018-4327-7578-a565-b2016e6fce5f) | conformance runner, COMPATIBILITY.md | emit before checking, scoring maps |
| [19](https://ampcode.com/threads/T-01a2a018-5121-713a-b3b9-0cc83635c6f4) | benchmarks, corpora, research | waits for parallel checkers |
| [20](https://ampcode.com/threads/T-01a2a035-da3b-77de-b8e3-577d14014a89) | checker: setup, symbols, modules | done |
| [21](https://ampcode.com/threads/T-01a2a035-e5be-73f4-a3ec-c96662ef42e1) | checker: statements, classes, grammar errors | comparing small programs with `tsc` |
| [22](https://ampcode.com/threads/T-01a2a035-f228-72a2-b937-24386556d0ed) | checker: calls and inference | done |
| [23](https://ampcode.com/threads/T-01a2a036-04fe-7137-87ec-1f6dd63341cf) | checker: expressions, errors, JSX; emit resolver | last wrong `types` baselines |
| [24](https://ampcode.com/threads/T-01a2a036-1129-717f-8d92-3d903b79db24) | checker: types of symbols, members, signatures | ES decorators |
| [25](https://ampcode.com/threads/T-01a2a036-1cc1-7695-be66-975b641aa632) | checker: type nodes, instantiation, constant evaluation | done |
| [26](https://ampcode.com/threads/T-01a2a036-2b17-7730-a26d-8961b79045a0) | checker: unions, indexed access, constraints | language server, `src/lsp` and `src/ls` |
| [27](https://ampcode.com/threads/T-01a2a036-36b5-7384-8517-ba5fd340b87c) | checker: relations | declaration files |
| [28](https://ampcode.com/threads/T-01a2a036-467f-74a1-b640-af4f7dbd1177) | checker: control flow, contextual types | done |
| [29](https://ampcode.com/threads/T-01a2a037-bd34-7090-8aa9-d869d57848ea) | checker: node builder, type display, module specifiers | last wrong `types` baselines |

Nobody owns these yet: content mappers, completions in the language server.

## Decisions

- The target is TypeScript 7.1.2. The Go source of that release is the specification, and its binary and baselines are the oracle.
- Everything is a `u32` handle into flat columns, and 0 is nil. Each file is parsed into its own `Ast`, then absorbed into one
  immutable `Program`. A checker makes its own nodes and symbols in an overlay, `Ast.over(p.ast)`.
- `Checker` holds the program as a view. This was weighed against passing the program to every function; PORTING.md has the
  workaround for its borrow cost.
- Lists are interned, so equal lists have equal handles.
- Checker functions keep the reference's order of creating types, because type ids decide the order of unions in messages.
- The instantiation count should equal tsc's. tsrs matches tsc on the six projects we measured, so a different count means
  different work even when the errors agree.
- Compiler code is Blood only. Worker stacks are fixed at 8 MiB, and the only known way around it is a C file, so we don't
  take it. The main thread's stack grows to 2 GiB. Files that nest over 1,000 levels are parsed there, and `SourceFile.nests_deeply`
  marks them. A program with such a file is checked on the main thread as well, one checker after another.
- `--generateTrace` is unsupported.

## Known differences from tsc

- `type-fest`: one of 2,093 errors shortens a long type at another place. The length it counts includes the internal name of a
  unique symbol, which ends in that symbol's id, and `tsc` numbers symbols in the order it first asks for them.
- `Did you mean 'constructor public'?` (TS1435): `tsc` answers this or `'const ructorpublic'` at random. `tsb` always gives the first.
- `` `${A}${B}${never}` `` with more than 2^32 combinations: `tsb` reports TS2590, and `tsc` doesn't finish.
- `tsc` crashes on two valid programs, and `tsb` compiles them. `tests/program/emit.py crash` runs the output of both with node.
  - `@dec class P { static accessor x = 4 }` at `--target esnext --useDefineForClassFields false`. `tsb` lowers the static accessor
    and leaves instance accessors as they are.
  - `class C { static x; static { this.x = 1; } static y = this.x; }` without `strictNullChecks`. `tsb` takes a static block before
    the use as the one that sets the property, so it reports no TS2729.

## Checks

- Build the runner with `blood --db /tmp/tdb build tsb_test.main -o build/tsb-test --dev --opt 2`, then `build/tsb-test check`. It
  runs every baseline in about a minute and fails when a case in `tests/conformance/passing.txt` stops passing.
- `python3 -I tests/differential/mutate.py --count 2000 --seed N` compares `tsb` with `tsc` on test files changed at random. Four
  sets of options and 7,400 programs found no wrong answer at 02:00Z.
- `python3 -I benchmarks/corpora.py fetch`, then `python3 -I benchmarks/run.py zod --compilers tsc,tsb` compares a real project.
- `tools/swarm/land.sh` queues your commits on the lead's orb, which rebases, runs `blood check` and pushes.
- `blood check` misses ownership errors. `tools/swarm/lower.sh FILE...` finds them. `blood build` doesn't report them for code that
  `main` can't reach.
- Build from an empty store: `rm -rf /tmp/bdb; blood --db /tmp/bdb build -o build/tsb`. An incremental build is several times slower.
- `src/check/stubs_gen.blood` isn't in the repository. `tools/port/stubs.sh` writes it for ports in progress; nothing on `main` calls it.
