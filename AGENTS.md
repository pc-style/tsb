# tsb: a TypeScript compiler written in Blood

`tsb` implements TypeScript **7.1.2** in [Blood](https://blood-lang.org) **0.0.19**. The behavioral reference is
Microsoft's Go compiler at tag `v7.1.2`, checked out by `tools/swarm/setup.sh` at `~/ref/ts/tsc/internal/`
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

## Working in the swarm

- `main` on the private server is the integration branch, and the lead thread owns it. Only the lead
  copies it to the private GitHub repository `pc-style/tsb`. Nothing goes to any other remote, and nothing is published.
- You own the files your brief names. Edit others' files only for a small fix that unblocks you, and say so in the
  commit message. Files marked "contract" in `ARCHITECTURE.md` belong to the lead: send the lead a message with the exact
  change you need, or make a purely additive change yourself and tell the lead.
- Commit small and often, then run `tools/swarm/land.sh`, which rebases, runs `blood check` and pushes to `main`. Land at
  least every 30 to 40 minutes. A tree that doesn't check never lands.
- After your last rebase, and before you land, run the kinds of `build/tsb-test check` that your change touches. The merge queue
  runs all of them only after landing, at most twice an hour. When `land.sh` says that main is red and lists a commit of yours,
  find out first of all whether it broke those cases.
- When you changed `src/check`, `src/bind` or `src/ast`, also run `tests/differential/counts.py` on a release build before you land. It
  compares errors, types and instantiations with `tsc`'s on 15 projects, with one checker and with four. Equal counts on one or two
  projects prove little.
- Generated files say so in their first line and name their generator in `tools/gen/`.
- Keep reference checkouts, corpora and build output outside the repository (`~/ref`, `/tmp`): `blood` loads every file under
  the package directory and refuses symlinks.
- Do the work yourself: don't create threads. Your machine is small, so run one build at a time.
- If fetch or push fails with a sign-in page, run `tools/swarm/auth.sh`.
- Message the lead (thread `T-01a2a00f-d1e6-76c5-ba66-ae925edaeb8e`, with `send_thread_message`) only when your assignment
  is finished, when you're blocked, or when you found something that changes another thread's work. Say what landed
  (commit), what you measured, and what is missing or unverified, in under 200 words. Then end your turn; the
  next assignment arrives as a message.

## Commands

```sh
tools/swarm/setup.sh            # toolchain, reference source and oracle (once per machine)
blood check                     # type-check everything (incremental)
rm -rf /tmp/cdb; blood --db /tmp/cdb check   # after a pull: 15 s, where an old store can take minutes
DRAFTS=1 tools/port/stubs.sh     # run programs early: unreviewed drafts stand in for stubs; `tools/port/stubs.sh` undoes it
tools/swarm/lower.sh FILE...     # lower every function of these files: finds ownership errors that check misses and build skips
blood test src/scan             # tests under a path
blood build -o build/tsb        # release binary; add --dev for a fast unoptimized one
blood build tsb_test.main -o build/tsb-test --dev --opt 2     # the test runner; tests/conformance/README.md has its commands
build/tsb-test check --kind errors,types,symbols              # exit 1 when a case stopped passing. This is for the checker;
                                # js,dts,map for written files, tsc,tsbuild for the command line, fourslash,project for the editor
python3 -I benchmarks/corpora.py fetch                        # the benchmark projects, once per machine
python3 -I tests/differential/counts.py build/tsb             # errors, types and instantiations against tsc's, 18 s on 4 CPUs
tools/swarm/land.sh             # rebase, check, push to main
```
