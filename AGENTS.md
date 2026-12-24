# tsb: a TypeScript compiler written in Blood

`tsb` implements TypeScript **7.1.2** in [Blood](https://blood-lang.org) **0.0.19**. The behavioral reference is
Microsoft's Go compiler at tag `v7.1.2`, checked out by `tools/setup.sh` at `~/ref/ts/tsc/internal/`
(Apache-2.0). The oracle binary is `~/ref/tsc/node_modules/.bin/tsc`. The brief in one line: serious, compatible,
fast, honest about what fails. `ARCHITECTURE.md` holds the contracts and `PORTING.md` the Go-to-Blood rules.

## Rules of the project

- Compiler code is Blood only. Scripts for testing, benchmarks and one-time table generation may be Python, Bash or
  Node, and live in `tools/`, `tests/` or `benchmarks/`. The `tsb` binary never runs another compiler or runtime.
- Port the reference's semantics function by function and keep its names in `snake_case`, so a reader can put the two
  side by side. Change the data layout and control flow where Blood does it better, not the observable behavior.
- Never hide a gap. No silent `any`, no skipped files, no swallowed diagnostics, no special cases for a test.
  Unported code calls `todo("name")`, which records the gap and shows up in reports.
- Don't invent Blood syntax. Read `blood guide list`, `blood guide language`, and the references in
  `https://github.com/anomalyco/blood` (`skills/blood/`). Compile small experiments. Record compiler bugs and missing
  features, each with a minimal reproduction, in `BLOOD_LIMITATIONS.md`.
- Keep a test only when it checks behavior through a public function and would catch a real regression. Prefer
  conformance cases and fixtures over unit tests of helpers.
- State measurements with machine, command and sample count. Never compare unequal work.

## Before you commit

- `blood check` has to pass. It misses ownership errors in code that `main` can't reach; `tools/lower.sh FILE...` finds them.
- Run the kinds of `build/tsb-test check` that your change touches. No case in `tests/conformance/passing.txt` may stop passing.
- When you changed `src/check`, `src/bind` or `src/ast`, also run `tests/differential/counts.py` on a release build. It compares errors,
  types and instantiations with `tsc`'s on 15 projects, with one checker and with four. Equal counts on one or two projects prove little.
- Generated files say so in their first line and name their generator in `tools/gen/`. Change the generator, not the file.
- Keep reference checkouts, corpora and build output outside the repository (`~/ref`, `/tmp`): `blood` loads every file under
  the package directory and refuses symlinks.
- Much code relies on the files marked "contract" in `ARCHITECTURE.md`. Adding to them is fine; explain a change to what exists.

## Commands

```sh
tools/setup.sh                  # toolchain, reference source and oracle (once per machine)
blood check                     # type-check everything (incremental)
rm -rf /tmp/cdb; blood --db /tmp/cdb check   # after a pull: 15 s, where an old store can take minutes
DRAFTS=1 tools/port/stubs.sh     # run programs early: unreviewed drafts stand in for stubs; `tools/port/stubs.sh` undoes it
tools/lower.sh FILE...          # lower every function of these files: finds ownership errors that check misses and build skips
blood test src/scan             # tests under a path
blood build -o build/tsb        # release binary; add --dev for a fast unoptimized one
blood build tsb_test.main -o build/tsb-test --dev --opt 2     # the test runner; tests/conformance/README.md has its commands
build/tsb-test check --kind errors,types,symbols              # exit 1 when a case stopped passing. This is for the checker;
                                # js,dts,map for written files, tsc,tsbuild for the command line, fourslash,project for the editor
python3 -I benchmarks/corpora.py fetch                        # the benchmark projects, once per machine
python3 -I tests/differential/counts.py build/tsb             # errors, types and instantiations against tsc's, 18 s on 4 CPUs
```
