# Conformance tests

`tsb-test` runs the reference's own compiler and conformance tests (13,213 files, 15,896 cases once option variations are
expanded) and compares tsb's output with the reference's baselines. It also runs the 775 tests of whole command lines, the 41 of
transpiling one file, 4,726 editor tests and 14 small baselines of the reference's tools. The runner is in `src/testrunner/`.

```sh
blood build tsb_test.main -o build/tsb-test --dev --opt 2   # --dev keeps the names that todo("...") prints
build/tsb-test run --kind syntax                            # the parser alone, on every file
build/tsb-test run --kind errors,types,symbols              # what the checker says; every kind takes 5 minutes on 4 cores, 3 of them for fourslash
build/tsb-test run --kind tsc,tsbuild --diff                # whole command lines, in 2 s
build/tsb-test run --kind fourslash --diff NAME             # editor tests; build them first: editor/README.md
build/tsb-test run conformance/jsx --diff                   # cases whose name contains the text; - expected, + actual
build/tsb-test run --failed --diff                          # what did not pass in the last run
build/tsb-test check                                        # exit 1 when a case in passing.txt stopped passing
build/tsb-test accept                                       # rewrite passing.txt and COMPATIBILITY.md; says how many it dropped
build/tsb-test report                                       # rewrite COMPATIBILITY.md
build/tsb-test reduce 'compiler/foo(strict=true).ts' --kind errors --code 2322
```

Every run lists the codes most often missing and extra, and what stopped the cases without an answer. Cases run in worker
processes: a trap, a stack overflow or a case over `--timeout` costs that case only.

- `passing.txt`: the kinds each case passes. Written by `accept`. Thread 18 updates it and `COMPATIBILITY.md` on `main`: both
  change in many lines at once, so updates from several branches would always conflict.
- `syntax.txt`: what the 7.1.2 binary's parser reports for each file. The reference has no such baseline. Written by
  `write-answers --kind syntax`. Options don't count here, and only `import` and `export` make a file a module.
- `load.txt`: every error the binary reports before it checks types: config file, options, finding files, syntax and binding.
  Written by `write-answers --kind load`. Errors in JSON files have no position here.
- `command_settings.txt`: what the baselines of command lines don't show, such as environment variables.
- `fourslash.txt`: the editor tests, and why the reference skips some. Written by `write-answers --kind fourslash`.
- `editor/`: what the editor tests need, and `failing.txt`, the list of those that don't pass.
- `oracle.mjs`: compiles cases with the 7.1.2 binary, for `--engine oracle`, `write-answers` and `reduce`.

`reduce` keeps the codes that only one side reports. For a kind without codes, or with equal codes, it keeps the first missing
line and the first line too many.

A case can be right about one kind and stop in unported code at a later one: `syntax`, `trace`, `load`, `js`, `map`, `errors`,
`types`, then `symbols`. Each kind is recorded as soon as it is known.

As in the reference's harness, tsb writes the output first and then checks with the same checker. For `errors` it also checks
with a checker that wrote nothing, which is what the command line does, and fails the case if the number of errors differs.

Some baselines depend on details of the reference's harness:

- While it writes the output, the reference asks for the constant value of every property access, which can change the order in
  which types are made. tsb asks only when a file declares a const enum, so the runner sets `EmitContext.asks_every_access`.
- The harness makes a new node builder for every node whose type it shows. One that is reused repeats types that it cut short
  before.
- The harness asks for the declaration errors after checking, also with `@checkOrder: isolated`, where nothing else touches that program.

## Command lines

The kinds `tsc`, `tsbuild`, `tscWatch` and `tsbuildWatch` are folders of baselines. The reference has these tests as Go code, so the runner
reads the files, commands and edits back from the baseline, runs them on a file system in memory and writes the whole text again.
`src/testrunner/command_case.blood` does that, and `scene.blood` is the machine: its files, its clock, and one short text for every lib
file.

- A case ends at its first wrong step, so a function that isn't ported doesn't hide a mistake before it.
- After each edit the same command also runs where nothing was built before. If that comes out differently, the baseline must say so.
- With `ts.cli.System.testing` the command marks the parts of its output that the baselines change or leave out, such as traces.
- 22 baselines don't show all that the test does. `command_settings.txt` was written from the reference's tests.

The corpus only has programs that somebody wrote. `tests/differential/mutate.py` compares tsb with tsc on test files with a few
tokens changed at random.

## The reference's tools

- `astnav` has the token that four functions find at every position of one file. Its three `.txt` files list where the Go compiler finds
  another token than the older compiler written in TypeScript. The runner puts tsb's token where they have the Go compiler's. At the end of the
  file, only there and only for `FindPrecedingToken`, the baselines don't say which token is right, so nothing checks it.
- `project` has the answers and published errors of one project of the language server.
- `api` is the binary form in which `tsc --api` sends syntax trees. tsb has no `--api`, so both cases are unsupported.
- `lsp` removes file paths from stack traces of the Go runtime. tsb has no such traces, so the three cases are unsupported.

## The harness against the real compiler

`tsb-test run --engine oracle` checks the harness: if expansion, options, file layout and rendering are right, the real
compiler's errors give the reference's baselines. Of 15,896 cases, 13,946 match, 26 differ, 161 need something the binary's
API can't do, and the reference skips 1,763. It takes under 5 minutes on 4 cores.

The 26 come from how the API differs from the reference's harness:

| Cases | Why | How we know |
|--:|---|---|
| 18 | The API's program has no config file, so errors about `tsconfig.json` lose their position and "matched by include pattern" becomes "root file". `commonSourceDirectory_dts`, `declarationEmitToDeclarationDirWithoutCompositeAndDeclarationOptions`, `defaultRootDirExternalFiles`, `defaultRootDirInheritedInclude`, `deprecatedCompilerOptions1` to `6`, `inheritedOutputDirectoryRoot`, `networkPathReferences`, `pathMappingBasedModuleResolution1_node`, `pathsValidation5`, `tsconfigRootdirInclude`, `bundlerOptionsCompat`, `typingsLookup1`, `typingsLookup3` | The differences are these texts and positions only |
| 6 | The baseline has the errors found after emitting, and the API emits on another checker. `checkOrderCircularConstraint` (default, reverse), `checkOrderEmitBeforeCheck` (default), `incorrectRecursiveMappedTypeConstraint`, `typeParameterWithInvalidConstraintType`, `recursiveMappedTypes` | The reference's harness, changed to report the errors from before emitting, fails the same 6 |
| 2 | Replacements for `lib` files are looked up from the config's folder, but the API uses the current directory. `libTypeScriptOverrideSimpleConfig`, `libTypeScriptSubfileResolvingConfig` | Both pass when the API starts in the config's folder |

The 161 are 108 cases with `@checkOrder: typesfirst` or `editorfirst`, which query the checker before checking, and 53 with
content mappers, which run inside the reference's harness.

The oracle also gives 12,282 of 12,357 JavaScript baselines, 1,811 of 1,841 of declarations and 150 of 153 source maps. Of the
rest, 64, 16 and 3 need the same things the API can't do, and the reference skips 9 cases of JavaScript and declarations. Four
cases differ because of the API:

- `commonSourceDirectory` and `declarationEmitToDeclarationDirWithDeclarationOption` have an error in a config file.
- `noFlakyDeclarationEmitSharedCheckerOrder` and `checkOrderSpreadCycle` depend on the order in which files are written and
  checked. The binary's answers for `checkOrderSpreadCycle` change from run to run: of three runs, one gave 2 wrong JavaScript
  baselines, one gave 1 and one gave none. These counts can be off by 2 for that reason.

tsb is compared with the baselines themselves, so none of these is an excuse for tsb.

tsc 7.1.2 itself panics on `@dec class P { static accessor x = 4; }` with `--target esnext --useDefineForClassFields false`, and tsb stops at the same check.
