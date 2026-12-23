# Editor tests

The reference tests its language server with 4,700 tests in Go, `tsc/internal/fourslash/tests`. Most of what they expect is in the Go code,
not in a baseline. So `tsb-test` runs the reference's own test program, which `build.sh` changes to ask another process instead of the
reference's server: `tsb-test --editor FILE`, which is `tsb --lsp` on the test's files in memory.

```sh
tests/conformance/editor/build.sh                                    # once: builds ~/ref/editor-tests
blood build tsb_test.main -o build/tsb-test --dev --opt 2            # after each change to tsb
build/tsb-test run --kind fourslash --diff hover/quickInfoAlias      # one test, or all whose name contains the text
build/tsb-test run --kind fourslash --diff fourslash/signatureHelp/  # one folder
build/tsb-test run --kind fourslash --areas 2                        # everything, counted by folder: 3 minutes on 4 cores
build/tsb-test run --kind fourslash --failed --diff                  # what didn't pass in the last run
```

`failing.txt` lists every test that doesn't pass, with the group of what stops it. The names there work as filters. A test's folder is the
first thing it asks the server for, and its Go code is in `~/ref/ts/tsc/internal/fourslash/tests/NAME_test.go`.

## Reading a failure

- In a diff of a baseline, `-` is what the reference says and `+` is what tsb says.
- In a message from the Go test, such as `Completion item mismatch`, it is the other way round: `-` is tsb's answer and `+` is what the
  test wants.
- A test ends at its first mistake, so another one can show up once that is fixed.
- "tsb --lsp doesn't answer METHOD" means that tsb refused a request with `InvalidRequest`. Such a test counts as unsupported, whatever else it
  asks.
- A crash gives the trap and its place. The other tests go on.

## A fresh machine

`build.sh` needs the reference checkout that `tools/swarm/setup.sh` makes, `python3`, `curl` and the network. It downloads Go to `~/ref/go` if that
is missing, and the reference's Go modules to `~/go`. The first build takes 4 to 5 minutes on 4 cores and 3 GB, of which 2.5 GB are Go's cache
in `~/.cache/go-build` and can go afterwards. The reference checkout stays as it is. Run it again when a file in this folder changes;
`tsb-test` refuses to run with an older build.

## The files here

- `patch.py` makes changed copies of three files of the reference's test harness, and an overlay for `go build` that puts them in place. Each change
  names the text that it replaces, so a newer reference stops it instead of being patched wrongly.
- `external.go` starts the server and notes what each test asked, for `src/testrunner/editor_case.blood`. `baselines.go` notes which baselines a
  test compares.
- `reference/main.go` is the reference's own server behind the same command, `~/ref/editor-reference`. With it no test fails, which shows that the
  harness is right: `build/tsb-test run --kind fourslash --engine oracle`. With `--mapper NAME` it is one of the content mappers that 66 tests
  use, which are Go code too. `src/testrunner/editor_server.blood` makes tsb start it in place of the command that the test names.
- `../fourslash.txt` lists the tests, and says why the reference skips some. `tsb-test write-answers --kind fourslash` writes it.
- `failing.py` writes `failing.txt` from the last run of all tests. Thread 18 does that when it refreshes `passing.txt`.

## What this can't run

64 tests have a `fourslash/state` baseline: the list of projects, programs and files that the reference's server holds in memory after each
request. No request of the protocol asks for that, and it describes how that server is built, so another server can't match it.
