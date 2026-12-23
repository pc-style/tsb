# Symbol tests

Compares what tsb's checker and the reference's answer about symbols, without checking any types: aliases, module exports, name
lookup and its errors, name chains, containers and accessibility. It covers the 6,253 corpus cases that declare or import something.

```sh
tests/symbols/run.sh                              # every case with --noLib; about a minute after the build
LIBS=1 tests/symbols/run.sh                       # every 25th case with the es2015 and dom libs
tests/symbols/run.sh --case compiler/alias --show 20    # print more differences of the cases whose name contains the text
```

`REBUILD=1` makes the reference's answers again, after a change to `oracle/` or `corpus.py`. Run
`tools/swarm/setup.sh` and `tools/port/stubs.sh` first. Everything generated is under `/tmp/tsb-symbols`.

`-` is the reference's line and `+` is tsb's; `oracle/dump.go` explains them. The exit code is 1 when a case differs. A case that
stops at a `todo` or a trap counts as `match until tsb stops` if every line before it is the same.
