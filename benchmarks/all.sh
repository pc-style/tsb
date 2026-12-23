#!/usr/bin/env bash
# Everything BENCHMARKS.md shows, for this machine: fetches the projects, times the four scenarios one after the other and
# puts the tables into BENCHMARKS.md. Commit that file and benchmarks/results/ after it.
#
#   benchmarks/all.sh                                     builds tsb from the checked-out commit first
#   TSB=path/to/tsb BUILD="how it was built" benchmarks/all.sh     times that binary, which has to be of this commit;
#                                                         for a build by tools/release.sh, BUILD has to say
#                                                         "profile-guided, trained on typescript-5.9". The plain build
#                                                         of README.md is then made too, unless PLAIN names it, and
#                                                         timed on typescript-5.9 and its solution
#   TYPE_FEST=1 ...                                       also type-fest, which needs 6 GB of free memory and 3 minutes more
#   RUNS=5 ...                                            fewer runs than 7
#
# Timing takes about 27 minutes. VS Code comes last, on machines with 12 GB of memory or more; everything else is in
# BENCHMARKS.md by then. `python3 -I benchmarks/corpora.py fetch [vscode]` downloads the projects ahead of time.
#
# Leave the machine alone while it runs. The working tree has to be clean under src/, and stay on its commit.
set -euo pipefail
TSB=${TSB:+$(realpath "$TSB")} PLAIN=${PLAIN:+$(realpath "$PLAIN")}
cd "$(git rev-parse --show-toplevel)"
command -v pnpm >/dev/null || { echo "all.sh: needs pnpm (npm install -g pnpm)"; exit 1; }
[ -x /usr/bin/time ] || sudo apt-get install -y -qq time
[ -z "$(git status --porcelain src)" ] || { echo "all.sh: src/ has changes that aren't committed"; exit 1; }

memory=$(awk '/^MemTotal/ {print int($2 / 1048576)}' /proc/meminfo)
heavy=()
[ "${TYPE_FEST:-0}" != 1 ] || heavy+=(type-fest)
[ "$memory" -lt 12 ] || heavy+=(vscode)

# The plain build of README.md. tools/release.sh uses the same flags, and adds a profile and leaves out frame pointers.
build() {
  tools/port/stubs.sh >/dev/null
  # With an old store and a job per CPU, this build has been killed for taking 6 GB on an 8 GB machine.
  [ "$memory" -ge 12 ] || export BLOOD_JOBS=${BLOOD_JOBS:-2}
  local store; store=$(mktemp -d)
  blood --db "$store" build --release --lto thin --symbols -o "$1"
  strip -S "$1"
  rm -rf "$store"
}
check_age() {
  [ "$(stat -c %Y "$1")" -ge "$(git log -1 --format=%ct -- src package.blood)" ] || {
    echo "all.sh: $1 is older than the last commit to src/"; exit 1; }
}

if [ -z "$TSB" ]; then
  build build/tsb
  TSB=$PWD/build/tsb BUILD="\`blood build --release --lto thin --symbols\`" PLAIN=
else
  [ -n "${BUILD:-}" ] || { echo "all.sh: say how $TSB was built, in BUILD"; exit 1; }
  check_age "$TSB"
  if [ -n "$PLAIN" ]; then check_age "$PLAIN"
  elif [[ $BUILD == *profile* ]]; then PLAIN=$PWD/build/tsb-plain; build "$PLAIN"; fi
fi

python3 -I benchmarks/corpora.py fetch
[ ${#heavy[@]} = 0 ] || python3 -I benchmarks/corpora.py fetch "${heavy[@]}"
sleep 10

run() {
  python3 -I benchmarks/run.py --compilers "${COMPILERS:-tsc,tsrs,tsb}" --tsb "$TSB" --build "$BUILD" \
    ${PLAIN:+--plain "$PLAIN"} --runs "${RUNS:-7}" --phase-runs 1 "$@" >/dev/null
}
newest() { ls benchmarks/results/*Z-"$1".json | tail -1; }
publish() { python3 -I benchmarks/run.py --publish "$@"; }

# Each compiler already runs once to compare results, so checking and building need no other warmup.
run --scenario check --warmups 0
publish "$(newest check)"
run --scenario build --warmups 0 --modes parallel
publish "$(newest build)"
for scenario in incremental solution; do
  run --scenario $scenario --modes parallel --runs "${RUNS:-5}"
  publish "$(newest $scenario)"
done
files=("$(newest check)")
for project in "${heavy[@]}"; do
  run "$project" --warmups 0 --modes parallel --startup-runs 0 --label "$project"
  files+=("$(newest "$project")")
  publish "${files[@]}"
done
echo "BENCHMARKS.md has the new tables."
