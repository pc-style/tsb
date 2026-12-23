#!/usr/bin/env bash
# Builds the fastest tsb: records how an instrumented build runs, then builds again with that profile.
#
#   tools/release.sh [OUTPUT]     # default build/tsb
#
# The recorded runs compile TypeScript's own source and tests, which tools/swarm/setup.sh puts in ~/ref/ts. Set TSB_REF to use
# another checkout, and LLVM_PROFDATA to choose the llvm-profdata. The README's plain build takes a quarter of the time.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$PATH"
fail() { echo "release.sh: $*" >&2; exit 1; }

out=${1:-build/tsb}
testdata=${TSB_REF:-$HOME/ref/ts}/tsc/testdata
compiler=$testdata/fixtures/compiler
types=$testdata/tests/cases/conformance/types
command -v blood >/dev/null || fail "blood is not installed; run tools/swarm/setup.sh"
[ -f "$compiler/tsconfig.json" ] && [ -d "$types" ] || fail "no TypeScript source in $testdata; run tools/swarm/setup.sh"

# The llvm-profdata of clang's own version reads the profile for sure, so it goes first; then the newest.
find_profdata() {
  local major candidate candidates
  major=$(clang --version 2>/dev/null | sed -nE '1s/.*version ([0-9]+).*/\1/p')
  candidates=$(
    echo "${LLVM_PROFDATA:-}"
    command -v "llvm-profdata-$major"
    echo "/usr/lib/llvm-$major/bin/llvm-profdata"
    command -v llvm-profdata
    xcrun -f llvm-profdata 2>/dev/null
    compgen -c llvm-profdata- | sort -t- -k3 -rn | while read -r candidate; do command -v "$candidate"; done
    ls -d {/usr/lib/llvm-*,/opt/homebrew/opt/llvm*,/usr/local/opt/llvm*}/bin/llvm-profdata 2>/dev/null | sort -rV
    true
  ) || true
  while read -r candidate; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then echo "$candidate"; return; fi
  done <<<"$candidates"
}
profdata=$(find_profdata)
[ -n "$profdata" ] || fail "no llvm-profdata, which merges the recorded profiles. Install LLVM's tools (Debian or Ubuntu: sudo apt-get install llvm), or set LLVM_PROFDATA to its path."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
step() { echo "[$((SECONDS / 60))m$((SECONDS % 60))s] $*"; }

step "1/4 building with instrumentation"
blood --db "$work/db-record" build --release --lto thin --pgo generate="$work/raw" -o "$work/tsb-record" >"$work/log" 2>&1 \
  || { tail -20 "$work/log" >&2; fail "the instrumented build failed"; }

# Runs the instrumented tsb. Its exit status is 1 or 2 when the program has errors, which some of these do.
# A finished check ends with `_exit` (src/cli/memory.blood), which skips the handler that writes the recording. With --runExternalCode
# it ends the usual way, because content mappers would have to be stopped. These projects have none, so nothing else changes.
runs=0
record() {
  local status=0 raw=$work/raw/$((++runs)).profraw
  LLVM_PROFILE_FILE="$raw" "$work/tsb-record" "$@" --pretty false --runExternalCode >"$work/log" 2>&1 || status=$?
  [ "$status" -le 2 ] || { tail -20 "$work/log" >&2; fail "tsb ended with status $status while recording: $*"; }
  [ -s "$raw" ] || fail "tsb wrote no profile while recording: $*"
}

step "2/4 recording"
mkdir -p "$work/raw"
# JavaScript, declarations and source maps of 195,000 lines of TypeScript, with several checkers.
record -p "$compiler" --emitDeclarationOnly false --outDir "$work/js" --tsBuildInfoFile "$work/js.tsbuildinfo" --checkers 4
[ -f "$work/js/compiler/checker.js" ] || { tail -20 "$work/log" >&2; fail "the recorded run wrote no JavaScript"; }
# The same source on one thread, three times, since that is what most of the checker's time goes to.
for _ in 1 2 3; do
  record -p "$compiler" --noEmit --composite false --emitDeclarationOnly false --isolatedDeclarations false --singleThreaded
done
# The JavaScript from the first run as input: 33,000 lines of errors, and declarations from JavaScript.
cat >"$work/js.json" <<EOF
{
  "compilerOptions": {
    "allowJs": true, "checkJs": true, "declaration": true, "rootDir": "js", "outDir": "js-out",
    "target": "es2020", "module": "nodenext", "skipLibCheck": true, "types": []
  },
  "include": ["js/**/*.js"]
}
EOF
record -p "$work/js.json" --singleThreaded
# TypeScript's tests of its type system as one program: generics, conditional and mapped types, and 10,000 errors. Folders that
# are not here have files with syntax errors, after which tsc checks no types.
folders="conditional contextualTypes intersection keyof literal localTypes mapped namedTypes never nonPrimitive primitives rest
  stringLiteral tuple typeRelationships union uniqueSymbol unknown witness"
include=$(for folder in $folders; do printf ', "%s/%s/**/*.ts"' "$types" "$folder"; done)
cat >"$work/types.json" <<EOF
{
  "compilerOptions": {
    "strict": true, "noEmit": true, "target": "esnext", "module": "esnext", "moduleResolution": "bundler", "skipLibCheck": true,
    "types": []
  },
  "include": [${include#, }]
}
EOF
record -p "$work/types.json" --singleThreaded
record -p "$work/types.json" --checkers 4

step "3/4 merging the profiles with $profdata"
"$profdata" merge -o "$work/tsb.profdata" "$work"/raw/*.profraw || fail "$profdata can't merge the profiles; its version must match clang's"
# The total of a profile includes functions that never ran, so a second, sparse one leaves them out to be counted. All the runs
# together reach 7,500 functions, and `tsb --version` 465.
"$profdata" merge --sparse -o "$work/ran.profdata" "$work"/raw/*.profraw
ran=$("$profdata" show "$work/ran.profdata" | sed -n 's/^Total functions: //p')
[ "${ran:-0}" -ge 6000 ] || fail "the profile has counts for only ${ran:-0} functions, so the recorded runs didn't check what they should"

step "4/4 building with the profile"
mkdir -p "$(dirname "$out")"
# Blood gives each function that calls another one a frame pointer. That costs three instructions a call and a register, 3% of a check,
# and serves only crash reports: with them a report also names the callers of the function that crashed. The README's plain build
# keeps them. Blood has no option for it, so a clang in between edits the code it is given.
if [ "$(uname)" = Linux ]; then
  cat >"$work/clang" <<'EOF'
#!/usr/bin/env bash
for file in "$@"; do
  case $file in *.ll) sed -i 's/"frame-pointer"="non-leaf"/"frame-pointer"="none"/' "$file" ;; esac
done
exec "$TSB_CLANG" "$@"
EOF
  chmod +x "$work/clang"
  export TSB_CLANG=${BLOOD_CC:-clang} BLOOD_CC=$work/clang
fi
# With symbols, a crash report has the function's name. The debug information, half of the file, adds nothing to that.
blood --db "$work/db-release" build --release --lto thin --symbols --pgo use="$work/tsb.profdata" -o "$out" >"$work/log" 2>&1 \
  || { tail -20 "$work/log" >&2; fail "the build with the profile failed"; }
strip -S "$out"
step "built $out"
