#!/usr/bin/env bash
# Builds the fastest tsb: records how an instrumented build runs, then builds again with that profile. On Linux it does this twice, the
# second time with the code as the first profile inlined it, so tsb is compiled three times.
#
#   tools/release.sh [OUTPUT]     # default build/tsb
#
# The recorded runs compile TypeScript's own source and tests, which tools/swarm/setup.sh puts in ~/ref/ts. Set TSB_REF to use
# another checkout, and LLVM_PROFDATA to choose the llvm-profdata. It took 46 minutes on 4 CPUs, and the README's
# plain build takes 7.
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

step "building with instrumentation"
blood --db "$work/db-record" build --release --lto thin --pgo generate="$work/raw" -o "$work/tsb-record" >"$work/log" 2>&1 \
  || { tail -20 "$work/log" >&2; fail "the instrumented build failed"; }

# Runs an instrumented tsb. Its exit status is 1 or 2 when the program has errors, which some of these do.
# A finished check ends with `_exit` (src/cli/memory.blood), which skips the handler that writes the recording. With --runExternalCode
# it ends the usual way, because content mappers would have to be stopped. These projects have none, so nothing else changes.
record() {
  local status=0 raw=$dir/raw/$((++runs)).profraw
  LLVM_PROFILE_FILE="$raw" "$tsb" "$@" --pretty false --runExternalCode >"$dir/log" 2>&1 || status=$?
  [ "$status" -le 2 ] || { tail -20 "$dir/log" >&2; fail "tsb ended with status $status while recording: $*"; }
  [ -s "$raw" ] || fail "tsb wrote no profile while recording: $*"
}

# Records all runs of the tsb $1 in the new folder $2. A second recording needs its own, or tsb would find the first one's
# .tsbuildinfo and have nothing to do.
record_all() {
  local tsb=$1 dir=$2 runs=0 folder folders include
  mkdir -p "$dir/raw"
  # JavaScript, declarations and source maps of 195,000 lines of TypeScript, with several checkers.
  record -p "$compiler" --emitDeclarationOnly false --outDir "$dir/js" --tsBuildInfoFile "$dir/js.tsbuildinfo" --checkers 4
  [ -f "$dir/js/compiler/checker.js" ] || { tail -20 "$dir/log" >&2; fail "the recorded run wrote no JavaScript"; }
  # The same source on one thread, three times, since that is what most of the checker's time goes to.
  for _ in 1 2 3; do
    record -p "$compiler" --noEmit --composite false --emitDeclarationOnly false --isolatedDeclarations false --singleThreaded
  done
  # The JavaScript from the first run as input: 33,000 lines of errors, and declarations from JavaScript.
  cat >"$dir/js.json" <<EOF
{
  "compilerOptions": {
    "allowJs": true, "checkJs": true, "declaration": true, "rootDir": "js", "outDir": "js-out",
    "target": "es2020", "module": "nodenext", "skipLibCheck": true, "types": []
  },
  "include": ["js/**/*.js"]
}
EOF
  record -p "$dir/js.json" --singleThreaded
  # TypeScript's tests of its type system as one program: generics, conditional and mapped types, and 10,000 errors. Folders that
  # are not here have files with syntax errors, after which tsc checks no types.
  folders="conditional contextualTypes intersection keyof literal localTypes mapped namedTypes never nonPrimitive primitives rest
    stringLiteral tuple typeRelationships union uniqueSymbol unknown witness"
  include=$(for folder in $folders; do printf ', "%s/%s/**/*.ts"' "$types" "$folder"; done)
  cat >"$dir/types.json" <<EOF
{
  "compilerOptions": {
    "strict": true, "noEmit": true, "target": "esnext", "module": "esnext", "moduleResolution": "bundler", "skipLibCheck": true,
    "types": []
  },
  "include": [${include#, }]
}
EOF
  record -p "$dir/types.json" --singleThreaded
  record -p "$dir/types.json" --checkers 4
}

# Fails when the recordings in the folder $1 have counts for fewer than $2 functions. The total of a profile includes functions that
# never ran, and only a sparse one leaves them out. More arguments go to llvm-profdata.
expect_functions() {
  local dir=$1 least=$2 ran
  shift 2
  "$profdata" merge --sparse -o "$dir/ran.profdata" "$dir"/raw/*.profraw
  ran=$("$profdata" show "$@" "$dir/ran.profdata" | sed -n 's/^Total functions: //p')
  [ "${ran:-0}" -ge "$least" ] || fail "the profile has counts for only ${ran:-0} functions, so the recorded runs didn't check what they should"
}

step "recording"
record_all "$work/tsb-record" "$work/first"
step "merging the profiles with $profdata"
profile=$work/first.profdata
"$profdata" merge -o "$profile" "$work"/first/raw/*.profraw || fail "$profdata can't merge the profiles; its version must match clang's"
# All the runs together reach 7,500 functions, and `tsb --version` 465.
expect_functions "$work/first" 6000

# Builds with what is in $profile. With symbols, a crash report has the function's name.
build_with_profile() {
  blood --db "$work/db-$1" build --release --lto thin --symbols --pgo use="$profile" -o "$2" >"$work/log" 2>&1 \
    || { tail -20 "$work/log" >&2; fail "the build with the profile failed"; }
}

if [ "$(uname)" = Linux ]; then
  # A clang in between does two things that Blood has no option for.
  # - It takes out the frame pointer that Blood gives each function that calls another one. That costs three instructions a call and a
  #   register, 3% of a check, and serves only crash reports: with them a report also names the callers of the function that crashed.
  #   The README's plain build keeps them.
  # - It passes on TSB_CLANG_FLAGS. They come first, because clang takes everything after `--` for a file.
  cat >"$work/clang" <<'EOF'
#!/usr/bin/env bash
for file in "$@"; do
  case $file in *.ll) sed -i 's/"frame-pointer"="non-leaf"/"frame-pointer"="none"/' "$file" ;; esac
done
exec "$TSB_CLANG" $TSB_CLANG_FLAGS "$@"
EOF
  chmod +x "$work/clang"
  export TSB_CLANG=${BLOOD_CC:-clang} BLOOD_CC=$work/clang

  # The first profile adds up what a function did for all its callers. This one is recorded after inlining, so it knows what each
  # inlined copy does, and clang lays out the code by that: 6% fewer misses of the instruction cache.
  step "building with the profile and instrumentation"
  export TSB_CLANG_FLAGS=-fcs-profile-generate
  build_with_profile record-inlined "$work/tsb-record-inlined"
  step "recording again"
  record_all "$work/tsb-record-inlined" "$work/second"
  # Fewer functions are left after inlining: 4,800 here, and 232 for `tsb --version`.
  expect_functions "$work/second" 3800 --showcs
  profile=$work/both.profdata
  "$profdata" merge -o "$profile" "$work/first.profdata" "$work"/second/raw/*.profraw
  export TSB_CLANG_FLAGS=
fi

step "building with the profile"
mkdir -p "$(dirname "$out")"
build_with_profile release "$out"
# The debug information, half of the file, adds nothing to a crash report.
strip -S "$out"
step "built $out"
