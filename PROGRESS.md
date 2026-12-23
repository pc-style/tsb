# Progress

This page lets a new lead take over. It covers the deadline, what works, who owns what, and the decisions that bind everyone.
ROADMAP.md has the order of the remaining work, and COMPATIBILITY.md has the measured results.

- Started 2026-12-22T23:22:37Z. **Deadline 2026-12-23T06:22:37Z**, also in `DEADLINE`. It doesn't move.
- State as of 2026-12-23T03:25Z: `tsb` type-checks with several checkers at once, and writes JavaScript, declaration files and
  source maps. COMPATIBILITY.md has the pass counts. On the 15 projects of benchmarks/, errors and exit codes equal `tsc`'s byte
  for byte. On the 13 we emitted declarations for, so do all 4,454 `.d.ts` files and maps.
- Under way: signatures in `.tsbuildinfo` (without them a second `--incremental` or `-b` run after an edit stops with a `todo`),
  `--watch`, content mappers, and the editor features.
- All threads share one Claude subscription: 34% left at 00:05Z, 21% at 01:41Z, 14% at 03:13Z, less than 0.1 points a minute. It
  resets at 06:00Z. A thread that hits the limit stops with an error, and needs a message to go on.

## How the swarm works

The lead thread is [T-01a2a00f](https://ampcode.com/threads/T-01a2a00f-d1e6-76c5-ba66-ae925edaeb8e). Only the lead creates
threads. Every engineer is an Amp thread on its own orb, running Claude Opus 5.6, and lands on `main` of a private git server
that runs on the lead's orb (service `swarm-git`, bare repository `/home/user/git/ts.git`). Nothing is pushed anywhere else.
AGENTS.md has the rules, PORTING.md says how Go becomes Blood, and ARCHITECTURE.md explains the design.

To take over: check `amp orb service status swarm-git` and `swarm-queue`, read the last commits, run the three checks under
"Checks", then message the threads below in the order of ROADMAP.md. A finished thread keeps its context, so give new work to
the thread that wrote the code.

## Who owns what

| Thread | Area | Doing at 03:25Z |
|---|---|---|
| [01](https://ampcode.com/threads/T-01a2a017-d424-7142-98b8-7d8315cde955) | Blood toolchain, parallel checkers, `src/core`, BLOOD_LIMITATIONS.md | loading on one thread, parallel checkers for incremental builds |
| [04](https://ampcode.com/threads/T-01a2a017-e3f0-763e-aeda-0ad420320ad2) | text, atoms, paths, numbers | done |
| [05](https://ampcode.com/threads/T-01a2a017-ee7e-72a1-8eda-0e34a40faab9) | scanner | done |
| [07](https://ampcode.com/threads/T-01a2a017-fa9d-7487-a25e-345d58b3da46) | parser core | loading speed up to the end of binding |
| [08](https://ampcode.com/threads/T-01a2a018-0a49-7231-90cc-17f1af079610) | types, JSX and JSDoc syntax | done |
| [10](https://ampcode.com/threads/T-01a2a018-1722-74c6-87d9-2f0634cd540c) | node utilities, binder, name resolver, `src/api`, examples | done |
| [15](https://ampcode.com/threads/T-01a2a018-20b7-77ab-870b-21072145c2b6) | file system, module resolution | done |
| [15b](https://ampcode.com/threads/T-01a2a018-2b58-74cb-8d5b-d8c53d67ba90) | options, tsconfig, command line, `-b` | `composite` projects under `-b`, then `--watch` |
| [16](https://ampcode.com/threads/T-01a2a018-5d92-71ad-bc0e-c6ae78ffdae0) | printer, JavaScript transforms, `tools/port` | deep nesting in emit |
| [17](https://ampcode.com/threads/T-01a2a018-392c-7688-be1d-85a7afa5e212) | diagnostics, program, output files, `src/incremental` | signatures in `.tsbuildinfo`, then `--generateTrace` |
| [18](https://ampcode.com/threads/T-01a2a018-4327-7578-a565-b2016e6fce5f) | conformance runner, COMPATIBILITY.md | `tsc` and `tsbuild` baselines; final pass list at 05:15Z |
| [19](https://ampcode.com/threads/T-01a2a018-5121-713a-b3b9-0cc83635c6f4) | benchmarks, corpora, research | BENCHMARKS.md; final run at 05:15Z |
| [20](https://ampcode.com/threads/T-01a2a035-da3b-77de-b8e3-577d14014a89) | checker: setup, symbols, modules; `src/ls` completions | completions |
| [21](https://ampcode.com/threads/T-01a2a035-e5be-73f4-a3ec-c96662ef42e1) | checker: statements, classes, grammar errors | unused code at 05:00Z |
| [22](https://ampcode.com/threads/T-01a2a035-f228-72a2-b937-24386556d0ed) | checker: calls and inference; signature help, inlay hints | `@checkOrder: editorfirst` cases |
| [23](https://ampcode.com/threads/T-01a2a036-04fe-7137-87ec-1f6dd63341cf) | checker: expressions, errors, JSX; emit resolver | speed of one checker |
| [24](https://ampcode.com/threads/T-01a2a036-1129-717f-8d92-3d903b79db24) | checker: types of symbols, members, signatures; ES decorators | comparing about 200 npm packages with `tsc` |
| [25](https://ampcode.com/threads/T-01a2a036-1cc1-7695-be66-975b641aa632) | checker: type nodes, instantiation, constants; content mappers | running content mappers |
| [26](https://ampcode.com/threads/T-01a2a036-2b17-7730-a26d-8961b79045a0) | checker: unions, indexed access; language server, `src/lsp` and `src/ls` | references, rename |
| [27](https://ampcode.com/threads/T-01a2a036-36b5-7384-8517-ba5fd340b87c) | checker: relations; declaration files | declaration maps after JavaScript transforms |
| [28](https://ampcode.com/threads/T-01a2a036-467f-74a1-b640-af4f7dbd1177) | checker: control flow, contextual types; editor highlights, folding, semantic tokens | the same |
| [29](https://ampcode.com/threads/T-01a2a037-bd34-7090-8aa9-d869d57848ea) | checker: node builder, type display, module specifiers; hover | hover |
| [30](https://ampcode.com/threads/T-01a2a0be-ffb1-72de-a130-5182b8b8ac4f) | audit: programs meant to break the compiler | declarations, `--incremental`, `-b` |
| [31](https://ampcode.com/threads/T-01a2a0e5-89ed-7442-a992-7bf080febf6f) | review: storage and threads | until 05:00Z |
| [32](https://ampcode.com/threads/T-01a2a0e5-9808-76a9-908c-fed42b386db0) | review: reading and writing files, stale answers | until 05:00Z |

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

## Known differences from tsc

- `Did you mean 'constructor public'?` (TS1435): `tsc` answers this or `'const ructorpublic'` at random. `tsb` always gives the first.
- `` `${A}${B}${never}` `` with more than 2^32 combinations: `tsb` reports TS2590, and `tsc` doesn't finish.
- `tsc` crashes on three valid programs, and `tsb` compiles them. `tests/program/emit.py crash` runs the output of both with node.
  - `@dec class P { static accessor x = 4 }` at `--target esnext --useDefineForClassFields false`. `tsb` lowers the static accessor
    and leaves instance accessors as they are.
  - `class C { static x; static { this.x = 1; } static y = this.x; }` without `strictNullChecks`. `tsb` takes a static block before
    the use as the one that sets the property, so it reports no TS2729.
  - `const x: T = { *[yield 0]() {} }` in a generator, with `T` an index signature of methods. `tsb` checks the `yield` as if `x`
    had no type annotation.
- `export default class { @dec accessor b }` below ES2022: `tsc` prints an invalid name in the JavaScript, and `tsb` a valid one.
- `tsb` has the library declarations inside it, so messages name them `bundled:///libs/lib.dom.d.ts`, where `tsc` from npm names the
  file on disk. This also changes where they sort among other errors.
- Hover has no colored text or icons for Visual Studio (`displaypartswriter.go`, `hovericon.go`).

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
