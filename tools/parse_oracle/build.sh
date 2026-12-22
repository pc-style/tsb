#!/usr/bin/env bash
# Builds the parser oracle in a private copy of the reference tree and splits the test corpus into its units.
# Needs Go (the version in the reference's go.mod); installs it under ~/ref/go when missing. Output:
#   ~/ref/oracle/parse_oracle   the program (see main.go)
#   ~/ref/corpus/               one directory per test case, one file per // @filename unit
#   ~/ref/corpus.list           every unit and every lib.*.d.ts
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ts=$HOME/ref/ts
if [ ! -x "$HOME/ref/go/bin/go" ]; then
  v=go$(sed -n 's/^go //p' "$ts/tsc/go.mod")
  v=$(curl -fsSL 'https://go.dev/dl/?mode=json&include=all' | python3 -Ic 'import json,sys; v=sys.argv[1]
print(next(r["version"] for r in json.load(sys.stdin) if r["stable"] and (r["version"]==v or r["version"].startswith(v+"."))))' "$v")
  t=$(mktemp -d); curl -fsSL "https://go.dev/dl/$v.linux-amd64.tar.gz" | tar -C "$t" -xz; mv "$t/go" "$HOME/ref/go"; rmdir "$t"
fi
git -C "$ts" sparse-checkout add tsc/testdata/tests
rm -rf "$HOME/ref/oracle"; mkdir -p "$HOME/ref/oracle"
cp -r "$ts/tsc" "$HOME/ref/oracle/tsc"
cd "$HOME/ref/oracle/tsc"
rm -rf testdata
# ForEachChild does not expose node lists; this hook does.
python3 -I - <<'P'
p = "internal/ast/ast.go"
s = open(p).read()
for sig, arg in [("func visitNodeList(v Visitor, nodeList *NodeList) bool {\n\tif nodeList != nil {\n", "nodeList"),
                 ("func visitModifiers(v Visitor, modifiers *ModifierList) bool {\n\tif modifiers != nil {\n", "&modifiers.NodeList")]:
    assert s.count(sig) == 1
    s = s.replace(sig, sig + "\t\tif DumpList != nil {\n\t\t\tDumpList(%s)\n\t\t}\n" % arg)
open(p, "w").write(s + "\n// DumpList, when set, is told about each node list ForEachChild enters.\nvar DumpList func(list *NodeList)\n")
P
mkdir -p cmd/parse_oracle && cp "$here/main.go" cmd/parse_oracle/
GOFLAGS=-mod=mod GOTOOLCHAIN=local "$HOME/ref/go/bin/go" build -o "$HOME/ref/oracle/parse_oracle" ./cmd/parse_oracle
rm -rf "$HOME/ref/corpus"
"$HOME/ref/oracle/parse_oracle" split "$HOME/ref/corpus" "$ts"/tsc/testdata/tests/cases/*
{ find "$HOME/ref/corpus" -type f; find "$ts/tsc/internal/bundled/libs" -name '*.d.ts'; } | sort > "$HOME/ref/corpus.list"
wc -l "$HOME/ref/corpus.list"
