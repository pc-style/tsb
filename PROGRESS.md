# Progress

This page lets a new lead take over. It covers what works, who owns what, and the decisions that bind everyone.
ROADMAP.md has the order of the remaining work, and COMPATIBILITY.md has the measured results.

- The first session ran from 2026-12-22T23:22:37Z to 2026-12-23T06:22:37Z. Work went on at 11:27Z, without a deadline.
- `tsb` does what the `tsc` command does: it checks types with several checkers at once, writes JavaScript, declarations and
  source maps, and runs `-b`, `--incremental`, `--watch`, `--generateTrace` and content mappers. `--lsp` serves editors, and
  `ts.api` is a library for linters and codemods. "Missing" below has what isn't there.
- COMPATIBILITY.md has the results of TypeScript's own tests for the compiler and the command line: no case fails. 53 have no answer
  for one kind of output, because `tsc`'s binary can't tell us the right one. Of TypeScript's 4,726 editor tests, 4,254 pass and the reference skips 408. The other 64 are unsupported, and `tests/conformance/editor/failing.txt` lists them. BENCHMARKS.md has the times: faster than `tsc` in every row; against tsrs ahead in 28 of 119, level in 87 and behind in 4.
- The binaries that were timed are from 146c8fb.
- What else we compared with `tsc` 7.1.2, on December 23 and 24:

| Compared | Result |
|---|---|
| Errors and exit codes of the 15 projects in benchmarks/, with one checker and with several | all equal |
| Declaration files and their maps on 13 of these projects (3,920 files) | all equal |
| VS Code's `src` (12,834 files): errors, and 46,921 written files | all equal |
| 778 configs of 17 large repositories, among them VS Code, storybook, MUI, prisma, nest and vite, with 240,993 errors (9a3035a, `tests/differential/repositories.py`) | all equal, also in the numbers of types and instantiations |
| 371 npm packages, each with two kinds of module resolution, with one checker and with four (43880c7, `tests/differential/packages.py`) | 1,484 of 1,484 equal, with the same numbers of types and instantiations |
| 8,535 projects of DefinitelyTyped (tsb 24, a build of 04:11Z) | all equal |
| 1,215 configs of 101 repositories (tsb 24, builds of 03:23Z and 04:11Z) | errors equal; 7 with syntax errors differ in the counts of `--extendedDiagnostics` |
| `-b` on TypeScript 5.9's solution, first build and four edits | errors equal; `.tsbuildinfo` files as described under "Known differences" |
| Programs changed at random, `mutate.py`: 3,000 at 69256bc, with written files | equal, except for the path of the library and an id that `tsc` changes from run to run |
| The audit (tsb 30): 32,000 programs one at a time, 223,000 more files in groups with all output compared, 840 edit sequences with `--incremental` and `-b`, and 185,000 files through both parsers | equal, except for what "Known differences" lists |
| 2,130 random edits of query-core, trpc, react-query, hono, zod, typescript-5.9 and effect between two builds with `--incremental`, half of them writing files (`tests/differential/project_edits.py`, 85d3faa with skimming at any size) | all equal, `.tsbuildinfo` too. 1,176 skimmed, and 131 of those had to load the rest after all |
| 1,436 editor answers after 145 edits (tsb 20) | 1,434 equal |

## How the swarm works

The lead thread is [T-01a2a00f](https://ampcode.com/threads/T-01a2a00f-d1e6-76c5-ba66-ae925edaeb8e). Only the lead creates
threads. Every engineer is an Amp thread on its own orb, running Claude Opus 5.6, and lands on `main` of a private git server
that runs on the lead's orb (service `swarm-git`, bare repository `/home/user/git/ts.git`). The lead copies `main`
to the private GitHub repository `pc-style/tsb`. Nothing is pushed anywhere else.
AGENTS.md has the rules, PORTING.md says how Go becomes Blood, and ARCHITECTURE.md explains the design.

To take over: check `amp orb service status swarm-git` and `swarm-queue`, read the last commits, run the three checks under
"Checks", then start with ROADMAP.md. All threads share one Claude subscription, and a thread that hits its limit stops with an
error and needs a message to go on.

## Who owns what

A finished thread keeps its context, so ask the one that wrote the code. As of 2026-12-24T18:25Z only the lead has work:

**The goal since 15:00Z is to be faster than tsrs.** The table under "Speed" in ROADMAP.md says which thread has which part of the work.

- Lead: timings of release builds. On 16 CPUs with four checkers, checking trpc takes 1.06 times as long as tsrs (41
  pairs at 146c8fb); building it and checking hono-spec are level. Files go to the printing threads in groups (146c8fb), which took 7% off building trpc. The first completion after a pause no longer waits (5d649e2).
- 01: nothing at the moment. The memory of `-b` is done (c4035ff): its first build of the TypeScript 5.9 solution takes 412 MiB on 16 CPUs, where
  `tsc` takes 416.
- 07: nothing at the moment. All loading threads fill one store (064ff6f), and there are no huge pages before 0.5 MiB of text is read (b75aa49).
- 08: nothing at the moment. The program's columns (4aa61d7, dc5ff99, 0392999), parsing and scanning (a1dd6e2), formatting and organizing
  imports are done; `src/ls/format*.blood` and `src/ls/organize_imports.blood` stay with 08.
- 10: nothing at the moment. At 9a3035a the errors, types and instantiations of all 778 repository configs with four checkers are those of
  `tsc`, VS Code included, and so are those of the 371 npm packages at 43880c7. Binding is done (1a9f9b4).
- 15: nothing at the moment. What a new file exports after it was saved and closed is offered (5fad961), and completions are right after an
  edit of a module augmentation (8e78e7c, 9a18a5e). `new-files-in-deleted-folder.json` stays open.
- 15b: nothing at the moment. Finding, reading and resolving files takes 7 to 9% fewer instructions than before (81b2c62), but still 1.2 to
  1.6 times those of tsrs. What is left is spread over copies of short paths and lookups by path. The loading time hardly changed. The
  speed of control flow (79ba6a9) and of symbols and names (bf0e2bf) is done, and so are config, command line and `--watch` on Linux.
- 17: nothing at the moment. After an edited body, `--incremental` skims the files that the edit can't reach: 0.79 to 0.97 times
  as long as tsrs on five projects at 43880c7. First runs and edited exports are as before. Giving back the pages of files that nobody imports doesn't pay (3a7c075).
- 19: nothing at the moment. BENCHMARKS.md is at 146c8fb, for 4 and 16 CPUs (4ce9522). From 0ec00c2 on, a plain build takes 8 to 17%
  longer in the lexer benchmark, though that commit doesn't touch the lexer. Parsing is as fast as before. The release build wasn't measured.
- 20: nothing at the moment. Reducing intersections (88f799a) and listing their properties (6ade9ab) are done.
- 21: nothing at the moment. Snapshot updates in `--api` replace the file that changed (36042fb), but not yet where an editor or a client
  supplies files.
- 22: nothing at the moment. The extra data cache misses on query-core and hono-spec come from tables that grow, and room for them doesn't make a
  check faster (e8f19d4). effect is below tsrs in instructions (a094a4e).
- 23: nothing at the moment. BOLT saves less than 2% and stays out (975d409). The release build records two profiles (0f839ec).
- 24: nothing at the moment. Building adds less to a check than in tsrs. Printing JavaScript and maps on free threads (9f17707), `key_bits` (7179841)
  and writing files (656c3db) are done.
- 25: nothing at the moment. Projects with content mappers read files ahead, too (0ec00c2): 3,700 files, 600 of them mapped, load in 0.53 s instead
  of 0.91. The others load as fast as before.
  Every remembered answer in `src/check` was worked out again (`tools/audit`, 413e3ec), which found two mistakes: an error lost after
  `export type *` (23232ca) and one instantiation too many in vue (7179841). Inference and conditional types are done (22c6cd2).
- 26: nothing at the moment. The editor's answers on zod, trpc, effect and VS Code are those of `tsc --lsp`, also after canceled requests, and
  most come sooner (`tests/lsp/latency.mjs`). In effect with its packages installed, references of what `packages/effect` exports take 1.5 s
  (`tsc` 0.13 s): projects are only started when they have a file with the name that no other project has searched
  (`src/lsp/program_files.blood`; `tests/lsp/many_projects.mjs` compares the answers). Not certain in theory: a project counts as searched by
  one with more global declarations, and those could change what is inferred. 1,451 projects left out in random searches had nothing new.
  Projects also tell which names they looked for, so a script that comes or goes only concerns those that looked for its name or include it.
  The project of an open file resolves its imports again only when a script comes that one of them missed, or in the files that import one
  that went (`Fs.forget_file`, `LoadedProgram.importers_of`). That follows the links of packages: an import that had missed a file in a
  linked package stayed missing until this, as it does in `tsc`.
  They find that out when a search over many projects asks them, not on each load: it made import edits in trpc 1.6 times as slow.
  Since then an edit that changes a file's imports in VS Code takes 190 ms instead of 319 on 16 CPUs (`tsc` 267), because the names of the
  program's files stay in one table that the requests for them refer to (`KeptProgram.ahead`).
  Projects with `typeRoots`, content mappers or a link that leads to nothing are asked again after any of them, and all projects after one in
  `node_modules`. Of 102,488 projects left out while files came and went at random, one had the file: it was written during the search.
  With hovers in between, none of 102,753 had it.
  Random edits (`random.mjs`) ran on effect at 43880c7, on the lead's orb: 704 edits and 3,798 questions. They found that `tsb` wasn't told of
  edits to a config file above the opened folder (fixed in 17b672a) and one open difference, `errors-of-other-configs.json`. On
  VS Code, 11 runs with 352 edits and 1,818 questions found three mistakes, all fixed: an augmented class was offered twice (a9fa15c), a
  search for the implementations of a module went through all files once per import (938d438; `log.js` has 2,421: 0.4 s, `tsc` 369 s), and a
  decorator whose class had lost its first line ended the project's process (40bcdaa). On trpc they found that projects stayed loaded for
  files that were open before (d5ae8e5). The language server
  no longer hangs on projects with 32 directories on one level (a6d9e23), and sorting and comparing is done (41f4610).
- 27: nothing at the moment. trpc with four checkers takes 1.09 times as long as tsrs, on 4 CPUs at e49164e and on 16 at 43880c7. Copying each
  thread's trees into the program costs 58 ms of CPU time; avoiding it is a large change for at most 14 ms. Relations are done (9b65708).
- 28: nothing at the moment. Smaller hot code for fewer instruction cache misses is done: shared functions for node fields (39d7c41) and for
  looking up maps and lists (0111c52). Two more trials didn't save time. Member resolution (a1cfe43), unions and intersections (7fcfaa1) are done.
- 29: nothing at the moment. The memory of the checkers' rows and link tables is done (6acb776).
- 31: nothing at the moment. Loading with several threads (de1635e) and the memory of `U64Map`, `KeyTable` and `ListPool` (e8a2760) are done.
- 32: nothing at the moment. An old `rootDir` in TS6059 (2b390d9) and slow config edits in effect (9331fed) are fixed. Editing a `tsconfig.json`
  that is itself open still takes 0.7 s in effect, where `tsc` takes 0.2. VS Code opens in the editor with 2.2 GB where `tsc` takes 3.6
  (518a4e3), and searches are complete when a project's process ends (eaac334).


macOS and Windows wait: testing on a Mac needs a machine that costs money.

| Thread | Area |
|---|---|
| [01](https://ampcode.com/threads/T-01a2a017-d424-7142-98b8-7d8315cde955) | Blood toolchain, parallel checkers, merging, `src/core`, BLOOD_LIMITATIONS.md |
| [04](https://ampcode.com/threads/T-01a2a017-e3f0-763e-aeda-0ad420320ad2) | text, atoms, paths, numbers |
| [05](https://ampcode.com/threads/T-01a2a017-ee7e-72a1-8eda-0e34a40faab9) | scanner |
| [07](https://ampcode.com/threads/T-01a2a017-fa9d-7487-a25e-345d58b3da46) | parser core, loading speed and memory |
| [08](https://ampcode.com/threads/T-01a2a018-0a49-7231-90cc-17f1af079610) | types, JSX and JSDoc syntax |
| [10](https://ampcode.com/threads/T-01a2a018-1722-74c6-87d9-2f0634cd540c) | node utilities, binder, name resolver, `src/api`, examples |
| [15](https://ampcode.com/threads/T-01a2a018-20b7-77ab-870b-21072145c2b6) | file system, module resolution |
| [15b](https://ampcode.com/threads/T-01a2a018-2b58-74cb-8d5b-d8c53d67ba90) | options, tsconfig, command line, `-b`, `--watch` |
| [16](https://ampcode.com/threads/T-01a2a018-5d92-71ad-bc0e-c6ae78ffdae0) | printer, JavaScript transforms, `tools/port` |
| [17](https://ampcode.com/threads/T-01a2a018-392c-7688-be1d-85a7afa5e212) | diagnostics, program, output files, `src/incremental`, `--generateTrace` |
| [18](https://ampcode.com/threads/T-01a2a018-4327-7578-a565-b2016e6fce5f) | conformance runner, COMPATIBILITY.md |
| [19](https://ampcode.com/threads/T-01a2a018-5121-713a-b3b9-0cc83635c6f4) | benchmarks, corpora, BENCHMARKS.md |
| [20](https://ampcode.com/threads/T-01a2a035-da3b-77de-b8e3-577d14014a89) | checker: setup, symbols, modules; completions, reloading in the editor |
| [21](https://ampcode.com/threads/T-01a2a035-e5be-73f4-a3ec-c96662ef42e1) | checker: statements, classes, grammar errors |
| [22](https://ampcode.com/threads/T-01a2a035-f228-72a2-b937-24386556d0ed) | checker: calls and inference; signature help, inlay hints |
| [23](https://ampcode.com/threads/T-01a2a036-04fe-7137-87ec-1f6dd63341cf) | checker: expressions, errors, JSX; checker speed, `tools/release.sh` |
| [24](https://ampcode.com/threads/T-01a2a036-1129-717f-8d92-3d903b79db24) | checker: types of symbols, members, signatures; ES decorators; npm packages |
| [25](https://ampcode.com/threads/T-01a2a036-1cc1-7695-be66-975b641aa632) | checker: type nodes, instantiation, constants; content mappers |
| [26](https://ampcode.com/threads/T-01a2a036-2b17-7730-a26d-8961b79045a0) | checker: unions, indexed access; language server, `src/lsp` and `src/ls` |
| [27](https://ampcode.com/threads/T-01a2a036-36b5-7384-8517-ba5fd340b87c) | checker: relations; declaration files |
| [28](https://ampcode.com/threads/T-01a2a036-467f-74a1-b640-af4f7dbd1177) | checker: control flow, contextual types; highlights, folding, semantic tokens |
| [29](https://ampcode.com/threads/T-01a2a037-bd34-7090-8aa9-d869d57848ea) | checker: node builder, type display, module specifiers; hover |
| [30](https://ampcode.com/threads/T-01a2a0be-ffb1-72de-a130-5182b8b8ac4f) | audit: programs meant to break the compiler |
| [31](https://ampcode.com/threads/T-01a2a0e5-89ed-7442-a992-7bf080febf6f) | review: storage and threads |
| [32](https://ampcode.com/threads/T-01a2a0e5-9808-76a9-908c-fed42b386db0) | review: reading and writing files, stale answers |

## Decisions

- Speed against tsrs is counted in instructions with valgrind (`tools/profile/count.sh`), which other programs on the machine don't disturb, and
  confirmed with times on the lead's 16 CPUs. `Types` and `Instantiations` must stay equal to `tsc`'s; `Symbols` may be lower.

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
- `export default class { @dec accessor b }` below ES2022: `tsc` prints an invalid name in the JavaScript, and `tsb` a valid one. The
  same goes for `class { @dec static #x: any }` at ES2015.
- `tsb` has the library declarations inside it, so messages name them `bundled:///libs/lib.dom.d.ts`, where `tsc` from npm names the
  file on disk. This also changes where they sort, among other errors and in the `referencedMap` of a `.tsbuildinfo` file.
- `--clean` leaves a file alone that `tsc` deletes although no build writes it, and a failed write is tried again by the next
  build. COMPATIBILITY.md has both, under "Known differences in files, exit codes and statistics".
- `tsb -b` does more than `tsc -b` in two cases, for the reasons in the same table. `tests/cli/projects.py` has a case for the first and
  counts the second as "known differences".
  - It builds a project without `incremental` or `composite` when the declarations of a project it refers to are newer than its outputs.
  - After an edit that changes the declarations of a file with an exported enum, it writes the JavaScript again of files that use that
    file through another one. Mostly the text is the same, and the file only gets a new time.
- `--extendedDiagnostics` has no "Bind time", because each file is bound right after it is parsed.
  The traces of `--generateTrace` have no `bindSourceFiles` for the same reason, and miss some short events.
- `tsc --watch` keeps its old answer when a program imports its own `package.json` and an edit changes `exports` or `type` there.
  `tsb --watch` reports what a fresh run of either compiler reports.
- `tsc --watch` can keep its old answer when `tsconfig.json` is saved during a build, or twice at once. `tsb --watch` reports what a
  fresh run reports.
- `tsc -b --watch` misses a file that is added to a project while the only config that refers to the project is gone. When that config is
  back, `tsb` builds the file, as a fresh run of either compiler does.
- `TS_WATCH_DEBUG` has one line for the events of all directories, where `tsc` has one for each, and doesn't say which files are read again.
- `--explainFiles` can list the importers of a referenced project's source in another order, and `--traceResolution` can say "Found" at
  another lookup of a `package.json`. `tsc`'s threads decide both, so they vary between runs. With `--singleThreaded` both are equal.
- `changeFileSet` in a `.tsbuildinfo` had another order after one edit sequence with `--incremental --noEmit`. We don't know why, or
  whether `tsc`'s own order is stable there.
- With several checkers, `.tsbuildinfo` can store an error without a file, such as TS2318 for a missing global type, at other files than
  `tsc` does. For the signature of a file, `tsc` prints its declarations on the file's own checker, which then knows the error before it
  checks the file. `tsb` does that on one checker, before the others start. What is printed and the exit code are the same.
- `--outDir` with bytes that aren't UTF-8 writes to a folder with another name.
- In the editor, each project starts its own tools for content mappers, where `tsc` shares one tool between projects. When the server
  ends, a tool has a second to answer `closeProject`; `tsc` waits without a limit. And `tsb` notices when a missing mapper package is
  installed, while `tsc` keeps the error.
- Content mappers get a retired language code from `--locale`, such as `iw`, as it is. `tsc` sends `he`.
- References in zod: `tsc` also lists an empty range in a `.js` file of a package.
- `--extendedDiagnostics` prints fewer `Symbols`: 623,481 for zod, where `tsc` prints 831,429. When an interface extends a mapped type,
  `tsc` makes the members of that type again for every type argument, and `tsb` makes them when they are asked for. `Types` and
  `Instantiations` are the same.
  After a syntax error it prints more, because `tsc` then doesn't bind the files, unless the build is incremental.
- With several checkers, `--extendedDiagnostics` doesn't count work that `tsb` threw away. `tsc` looks for errors in declaration files,
  and writes output with `--noEmitOnError`, only after all checkers are done and none found an error. A checker of `tsb` doesn't wait
  for the others, so it can have made types there when another one finds an error: 37 on hono-spec, besides the 832,607 that both
  print. `Symbols`, `Types` and `Instantiations` then say what `tsc` would have made, and not all that `tsb` made. The
  `types_N.json` files of `--generateTrace` list those types too, so they are longer than those of `tsc`.
- `tsc --lsp` keeps the module names that it found for an open file, even when the imports of that file change. `tsb --lsp` looks them up
  again, so the imports it offers can have another name or order, those of a freshly started `tsc`.
- When a file has a `declare module` for another file of the project, `tsc --lsp` can offer the exports of the one from the other:
  `asNoContent` of effect from `effect/Schema`, which doesn't have it, in 2 of 8 runs. `tsb --lsp` always names the right module. For
  names that a package exports from several files, such as `Service` of `protobufjs`, `tsc` also changes from run to run.
- `tsc --lsp` goes on offering imports from a file that has left the program, and from a linked package as it was before an edit to its
  `package.json`. It can miss what a file exports that came just before another change, such as a new file that is saved and closed before
  the editor asks for anything, and an edit to a linked package's file that the project exports from. `tsb --lsp` offers what a freshly
  started `tsc` does. Both keep old names from a linked package when a file of it that isn't an entry point changes, when an entry point
  is added, or when a file first imports the package while its `package.json` doesn't parse.
- Neither compiler lists again what can be imported when only the file that the user types in changes. So names that other files export
  through that file stay as they were when the list was made. When `random.mjs` reports `stale completion`, the reason can be that a
  canceled question or a pause made the list in one server and not in the other: ask `tsc` the same without canceling first.
- The error TS4118 can name a property such as `__@hasInstance@281474976713156`. `tsc` prints another number in each run.
- When the parser leaves out a name because of a syntax error, such as a decorator in `constructor(@Service private x: T)` without the first
  line of its class, `tsc --lsp` answers references and organizing imports with an error. `tsb --lsp` leaves the name out of references, and
  keeps its import.
- References, implementations, renames, callers and workspace symbols come from the projects that are loaded. An earlier request can load
  more, so the same question can get another answer later, in both compilers. When many requests arrive at once, `tsb` answers them all
  from the projects at that time, while in `tsc` it depends on which is done first.
- When a file is edited before such a request is answered, `tsb` answers for the text at the time of the request. `tsc` asks some projects
  about the new text, so its answer can mix the lines of both. Check: `tests/lsp/timing.mjs`. A project of `tsb` takes in the edit once
  it has done its part of the search, so what the editor asks next doesn't wait for the other projects.
- `--api`: with a file system of kind `full`, `tsc` doesn't find its own libraries, and `tsb` does. `tsc` also asks a client that supplies
  files (`--callbacks`) for them, and `tsb` doesn't. When a build is cleaned twice, only `tsc` names files the second time; we think that
  they are the ones it deleted before. A tree that the client changed can be printed with other line breaks after a comma.
  `getReferencedSymbolsForNode` answers with the symbols that other requests have, where `tsc` gives those of another checker new ids. When
  a program is loaded again, `tsb` reads all its files from the disk, and `tsc` only those that the client named as changed. So when a link
  gives a file two names and the client names one, `tsc` keeps the old text under the other. `tsb` numbers a file by its text, so a text
  that comes back has its old number, and `tsc` forgets the number with the last snapshot. After a change of `importModuleSpecifierEnding`,
  `tsc` offers prepared imports with the old ending. The hash of a file that a content mapper translated is another one. For the type `[a:
  { value: V }]` of an argument, `typeToTypeNode` can name the place of `V` in the source in `tsc`, and no place in `tsb`. An update takes
  `tsb` longer than `tsc`: when the text of one file has changed, 6 ms on zod and 22 on effect, and 20 and 33 once errors were asked for,
  where `tsc` takes 1 to 3. A copy of the project's process takes in the text. When the program is loaded again, it is 100 and 400. That
  happens after edits of imports or of several files, and always for files that a client or an editor supplies. The errors or outputs asked
  for next take longer than either, and there `tsb` is faster. A copy has no threads, so another process loads a large program to emit it.
  Check: `node tests/api/updates.mjs`.

- Connections that extensions open to `tsb --lsp` with `custom/initializeAPISession`: their snapshots have the editor's projects in
  processes of their own, so a project takes its memory twice while an extension uses it. As in `tsc`, a snapshot has the text of the
  user's last question about a project, and calls the project dirty after later edits. `tsb` loads that state when an extension asks for
  it, so files that aren't open have the text that is on the disk by then, and two projects that the user asked about with an edit in
  between both have the newer text. `tsc` also takes in the edits 500 ms after the user closed a file, so a project that is still dirty can
  have another one of its earlier states then. `tsc` can list a project that it hasn't loaded and then answer "project has no program",
  where `tsb` loads it. The socket has mode 755 instead of 600, in a directory that only the user can enter. One process of `tsb` serves
  all sessions, so while one client doesn't read its answer or doesn't answer a question, the others wait, and so does an editor that asks
  for a new session. Check: `node tests/lsp/api_sessions.mjs --seeds 1,2,3`.

## Missing

- The language server doesn't download type packages for JavaScript files (`js/ts.tsserver.automaticTypeAcquisition.enabled`, on by
  default). `tsc` runs `npm` for them, so names of an untyped package get types there and stay `any` in `tsb`.
- `--api`, the server that the npm package `typescript` talks to, refuses three requests by name: `startCPUProfile`,
  `stopCPUProfile` and `saveHeapProfile`. `ts.api` is a library for Blood programs and doesn't replace the server.
- When a file outside the workspace changes on the disk while its project is being loaded, `tsb --lsp` keeps the old text until the file
  changes again, because it asks the editor to watch such places only afterwards. `tsc --lsp` asks that late for all files: it missed
  every edit in the workspace that came 10 to 40 ms after a file was opened.
- When only a folder of a repository is open, `tsb --lsp` hears of edits on the disk to the config files above it that a project extends or
  has itself. It doesn't in Visual Studio Code for source files above the folder but below the project's own config file, or for a solution's
  `tsconfig.json` above it: it asks for them by patterns that count only in the workspace, as `tsc` does. Watching a whole repository would
  help, but costs the editor a recursive watch.
- After a change of settings in the editor, inlay hints and code lenses stay old until the editor asks again. `tsb` doesn't notice a
  package that is installed outside the workspace, where it looked for a name before and didn't find it. `tests/lsp/findings/` has the
  steps for other differences from `tsc --lsp`.
- To find the project of a file that no config file includes, the server loads each project of the solution that isn't composite, in a
  process of its own. It looks again when a config file above the file changes. In effect that are 17 projects: 0.7 s and 1.2 GB for each
  edit to a `tsconfig.json` that is itself open, where `tsc` takes 0.2 s and 0.6 GB. `tsc` loads the same 17 again, but in one process
  that keeps each file once. In `tsb` each process parses the library and the types of packages itself, which in `examples/ui/counter`
  are 255 of 260 files. Visual Studio Code doesn't open config files in the server, and saving one there takes 0.06 s.
- `--watch` works on Linux only. Nothing has run on macOS or Windows.
- `ts.api` never starts a content mapper.
- Limits that stop `tsb` with a message: a program with 2^28 syntax nodes, about 100 times effect. Files over 4 GiB are untested.

## Checks

- Build the runner with `blood --db /tmp/tdb build tsb_test.main -o build/tsb-test --dev --opt 2`, then `build/tsb-test check`. It
  runs every baseline in about a minute and fails when a case in `tests/conformance/passing.txt` stops passing.
- `python3 -I tests/differential/mutate.py --count 2000 --seed N` compares `tsb` with `tsc` on test files changed at random. Use
  `--options` and `--emit` to compare written files as well.
- `node tests/lsp/random.mjs --seed N --runs 10 ~/ref/corpora/modules` edits a copy of a project at random, compares the answers of
  `tsb --lsp` with those of `tsc --lsp` and of a new `tsb --lsp`, and shrinks what it finds to a few steps.
  `node tests/lsp/random.mjs --replay tests/lsp/findings/*.json` runs those steps again for the differences that are still open.
  It also cancels a part of the questions and asks them again. Effect takes about 7 GB and 1 to 3 minutes a seed for that; `tests/lsp/edits.mjs` works there with less.
- `node tests/lsp/latency.mjs PROJECT...` prints a table of how long `tsb --lsp` and `tsc --lsp` take to answer.
- `tests/differential/packages.py` compares 371 npm packages, and `tests/differential/repositories.py` the configs of 17 large
  repositories. Both download what they need with `--install`.
- `python3 -I benchmarks/corpora.py fetch`, then `python3 -I benchmarks/run.py zod --compilers tsc,tsb` compares a real project.
- `python3 -I tools/audit/memos.py /tmp/audit 1` copies the source and adds code that works out remembered answers again, and runs functions
  that have a short way as they were in `bcf4a34`. Build the copy like the repository, with `BLOOD_JOBS=1`: that takes 5.5 GB and 8 minutes.
  It prints a line `audit: ...` on stderr where an answer, or the types, instantiations and errors that come with it, differ. `2` instead of
  `1` makes the other half of the audits; both at once need more than 6 GB. The normal build has none of this. The audits make more types,
  so these builds' counts aren't `tsc`'s.
- `tools/swarm/land.sh` queues your commits on the lead's orb, which rebases, runs `blood check`, builds a release and pushes.
- `blood check` misses ownership errors. `tools/swarm/lower.sh FILE...` finds them. `blood build` doesn't report them for code that
  `main` can't reach.
- Build from an empty store: `rm -rf /tmp/bdb; blood --db /tmp/bdb build -o build/tsb`. An incremental build is several times slower.
- `src/check/stubs_gen.blood` isn't in the repository. `tools/port/stubs.sh` writes it for ports in progress; nothing on `main` calls it.
