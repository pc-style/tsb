#!/usr/bin/env bash
# Builds the two example programs and compares what they print with expected.txt beside them.
# usage: examples/check.sh [--update]      --update writes expected.txt anew
# TSB_DB is the build store. An empty one is quicker than one that has seen many edits; the default is made anew each time.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
db=${TSB_DB:-$work/db}
mkdir -p build
blood --db "$db" build example_lint.main --dev -o build/lint >/dev/null
blood --db "$db" build example_rename.main --dev -o build/rename >/dev/null

# Prints a command and what it says, with its exit code.
say() { echo "\$ $*"; "$@" 2>&1 || echo "(exit code $?)"; }
status=0
expect() {
  if [ "$update" = 1 ]; then cp "$work/out" "$1"; return; fi
  if diff -u "$1" "$work/out"; then echo "$1: same"; else status=1; fi
}
update=0; [ "${1:-}" = --update ] && update=1

say build/lint examples/lint/sample >"$work/out"
expect examples/lint/expected.txt

project=examples/library
{
  say build/rename $project src/catalog.ts:3:3 name
  # A type that is used in another file, and through `import { type Book }`.
  say build/rename $project src/catalog.ts:1:18 Volume
  # A pattern's variable: the property keeps its name.
  say build/rename $project src/main.ts:10:21 lent
  # Refused: OnLoan declares a loan of its own, which an editor's rename leaves as it is.
  say build/rename $project src/catalog.ts:4:3 borrowed
  # Refused, although it compiles: inside the callback, `book` is the callback's own.
  say build/rename $project src/catalog.ts:21:35 book
  # Refused: the name is taken in the type, means a parameter where it is used, or belongs to a library.
  say build/rename $project src/catalog.ts:4:3 title
  say build/rename $project src/catalog.ts:9:17 book
  say build/rename $project src/main.ts:11:3 terminal
} >"$work/out"
expect examples/rename/expected.txt

# With --write the files change. The way back spells out one shorthand property: { title: title, loan }.
cp -r $project "$work/library"
build/rename "$work/library" src/catalog.ts:3:3 name --write >/dev/null
build/rename "$work/library" src/catalog.ts:3:3 title --write >/dev/null
sed -i.old 's/{ title: title, loan }/{ title, loan }/' "$work/library/src/main.ts" && rm "$work/library/src/main.ts.old"
if diff -r $project/src "$work/library/src" >/dev/null; then
  echo "renaming there and back: same"
else
  echo "renaming there and back leaves a difference:"; diff -r $project/src "$work/library/src" || true; status=1
fi
exit $status
