# Progress

This page lets a new lead take over. It covers the deadline, what works, who owns what, and the decisions that bind everyone.
ROADMAP.md has the order of the remaining work, and COMPATIBILITY.md has the measured results.

- Started 2026-12-22T23:22:37Z. **Deadline 2026-12-23T06:22:37Z**, also in `DEADLINE`. It doesn't move.
- State as of 2026-12-23T00:15Z: the scanner, parser, diagnostics and printer work. The binder, program construction and the
  checker are being ported. `tsb` can't type-check a file yet.
- All threads share one Claude subscription, at 32% at 00:11Z and falling about 2 points every 6 minutes. It resets at
  06:00Z. A thread that hits the limit stops with an error, and needs a message to go on.

## How the swarm works

The lead thread is [T-01a2a00f](https://ampcode.com/threads/T-01a2a00f-d1e6-76c5-ba66-ae925edaeb8e). Only the lead creates
threads. Every engineer is an Amp thread on its own orb, running Claude Opus 5.6, and lands on `main` of a private git server
that runs on the lead's orb (service `swarm-git`, bare repository `/home/user/git/ts.git`). Nothing is pushed anywhere else.
AGENTS.md has the rules, PORTING.md says how Go becomes Blood, and ARCHITECTURE.md explains the design.

To take over: check `amp orb service status swarm-git`, read the last commits, run `tools/port/stubs.sh` to see how many
checker functions are left, then message the threads below in the order of ROADMAP.md.

## Who owns what

| Thread | Area | State at 00:15Z |
|---|---|---|
| [01](https://ampcode.com/threads/T-01a2a017-d424-7142-98b8-7d8315cde955) | Blood toolchain, `src/core`, BLOOD_LIMITATIONS.md | done, waits for profiles |
| [04](https://ampcode.com/threads/T-01a2a017-e3f0-763e-aeda-0ad420320ad2) | text, atoms, paths, numbers | landed |
| [05](https://ampcode.com/threads/T-01a2a017-ee7e-72a1-8eda-0e34a40faab9) | scanner | landed |
| [07](https://ampcode.com/threads/T-01a2a017-fa9d-7487-a25e-345d58b3da46) | parser core | landed |
| [08](https://ampcode.com/threads/T-01a2a018-0a49-7231-90cc-17f1af079610) | types, JSX and JSDoc syntax | landed; told to stop |
| [10](https://ampcode.com/threads/T-01a2a018-1722-74c6-87d9-2f0634cd540c) | node utilities, binder, name resolver | utilities landed, binder under way |
| [15](https://ampcode.com/threads/T-01a2a018-20b7-77ab-870b-21072145c2b6) | file system, module resolution | under way |
| [15b](https://ampcode.com/threads/T-01a2a018-2b58-74cb-8d5b-d8c53d67ba90) | options, tsconfig, command line | under way |
| [16](https://ampcode.com/threads/T-01a2a018-5d92-71ad-bc0e-c6ae78ffdae0) | printer, JavaScript emit, source maps, porting aid | printer landed, transforms next |
| [17](https://ampcode.com/threads/T-01a2a018-392c-7688-be1d-85a7afa5e212) | diagnostics, program construction, wiring the command line | diagnostics landed, program under way |
| [18](https://ampcode.com/threads/T-01a2a018-4327-7578-a565-b2016e6fce5f) | conformance runner, COMPATIBILITY.md | runner landed |
| [19](https://ampcode.com/threads/T-01a2a018-5121-713a-b3b9-0cc83635c6f4) | benchmarks, corpora, research | done, waits until `tsb` checks a project |
| [20](https://ampcode.com/threads/T-01a2a035-da3b-77de-b8e3-577d14014a89) | checker: setup, `Checker.new`, symbols, modules | under way |
| [21](https://ampcode.com/threads/T-01a2a035-e5be-73f4-a3ec-c96662ef42e1) | checker: statements, classes, grammar errors | under way |
| [22](https://ampcode.com/threads/T-01a2a035-f228-72a2-b937-24386556d0ed) | checker: calls and inference | under way |
| [23](https://ampcode.com/threads/T-01a2a036-04fe-7137-87ec-1f6dd63341cf) | checker: expressions, error reporting, JSX | error reporting landed |
| [24](https://ampcode.com/threads/T-01a2a036-1129-717f-8d92-3d903b79db24) | checker: types of symbols, members, signatures | under way |
| [25](https://ampcode.com/threads/T-01a2a036-1cc1-7695-be66-975b641aa632) | checker: type nodes, instantiation, constant evaluation | under way |
| [26](https://ampcode.com/threads/T-01a2a036-2b17-7730-a26d-8961b79045a0) | checker: unions, indexed access, constraints | under way |
| [27](https://ampcode.com/threads/T-01a2a036-36b5-7384-8517-ba5fd340b87c) | checker: relations | under way |
| [28](https://ampcode.com/threads/T-01a2a036-467f-74a1-b640-af4f7dbd1177) | checker: control flow, contextual types | under way |
| [29](https://ampcode.com/threads/T-01a2a037-bd34-7090-8aa9-d869d57848ea) | checker: node builder, type display, module specifiers | under way |

Nobody owns these yet: the emit resolver and `emitsupport.go`, declaration emit, incremental builds and project references,
the language server and the checker functions only it uses (`services.go`).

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
  take it. If deep recursion crashes a worker, check that program on the main thread, whose limit Blood can raise with `setrlimit`.
- `--generateTrace` is unsupported.

## Checks

- `tools/swarm/land.sh` rebases, regenerates the stubs, runs `blood check` and pushes.
- `blood check` misses ownership errors. `tools/swarm/lower.sh FILE...` finds them. `blood build` doesn't report them for code that
  `main` can't reach, so a clean build says nothing about the checker until `main` calls it.
- Build from an empty store: `rm -rf /tmp/bdb; blood --db /tmp/bdb build -o build/tsb`. An incremental build is several times slower.
- When `tsb` checks a project: `python3 -I benchmarks/run.py zod --compilers tsc,tsb`.
