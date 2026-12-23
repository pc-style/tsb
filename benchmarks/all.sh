#!/usr/bin/env bash
# Everything BENCHMARKS.md shows, for this machine: builds tsb from the checked-out commit, fetches the projects, times the
# four scenarios one after the other and puts the tables into BENCHMARKS.md. Commit that file and benchmarks/results/ after it.
#
#   benchmarks/all.sh             about 35 minutes on 4 logical CPUs, plus 5 to build and, the first time, 5 to fetch
#   TYPE_FEST=1 benchmarks/all.sh also type-fest with 3 runs, which needs 6 GB of free memory
#
# Leave the machine alone while it runs. The working tree has to be clean under src/, and stay on its commit.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
command -v pnpm >/dev/null || { echo "all.sh: needs pnpm (npm install -g pnpm)"; exit 1; }
[ -x /usr/bin/time ] || sudo apt-get install -y -qq time
[ -z "$(git status --porcelain src)" ] || { echo "all.sh: src/ has changes that aren't committed"; exit 1; }
run() { python3 -I benchmarks/run.py --compilers "${COMPILERS:-tsc,tsrs,tsb}" --runs "${RUNS:-7}" "$@" >/dev/null; }
newest() { ls benchmarks/results/*Z-"$1".json | tail -1; }

if [ "${SKIP_BUILD:-0}" != 1 ]; then
  tools/port/stubs.sh >/dev/null
  blood --db /tmp/rdb build --release --lto thin -o build/tsb
fi
python3 -I benchmarks/corpora.py fetch
[ "${TYPE_FEST:-0}" != 1 ] || python3 -I benchmarks/corpora.py fetch type-fest
sleep 10

run --scenario check
python3 -I benchmarks/run.py --publish "$(newest check)"
for scenario in build incremental solution; do
  modes=parallel; [ $scenario != build ] || modes=single,parallel
  run --scenario $scenario --modes $modes
  python3 -I benchmarks/run.py --publish "$(newest $scenario)"
done
if [ "${TYPE_FEST:-0}" = 1 ]; then
  run type-fest --runs 3 --phase-runs 1 --startup-runs 0 --label type-fest
  python3 -I benchmarks/run.py --publish "$(newest check)" "$(newest type-fest)"
fi
echo "BENCHMARKS.md has the new tables."
