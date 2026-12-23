#!/usr/bin/env bash
# Counts the instructions of a check with valgrind, which neither other programs nor the machine's speed change.
# usage: tools/profile/count.sh BINARY PROJECT OUTPUT [build]      PROJECT is one of benchmarks/corpora.json, e.g. zod
# With `build`, it also writes JavaScript, declarations and maps, as the building tables of BENCHMARKS.md do, to OUTPUT.files.
# Then: calls.py OUTPUT [N] for the top functions, callers.py OUTPUT FUNCTION... for who calls one.
# Build tsb with `--release --lto thin --symbols`, or functions have no names. Needs valgrind and the benchmark projects:
# python3 -I benchmarks/corpora.py fetch PROJECT
set -euo pipefail
binary=$(realpath "$1") project=$2 output=$(realpath -m "$3") mode=${4:-check}
cd "$(dirname "$0")/../../benchmarks"
config=$(python3 -B -c "import corpora, sys; print(corpora.project_config(sys.argv[1]))" "$project")
flags=(--noEmit --incremental false --composite false --declaration false --declarationMap false --emitDeclarationOnly false)
if [ "$mode" = build ]; then
  mapfile -t flags < <(python3 -B -c "import corpora, sys; print(*corpora.BUILD_FLAGS, *corpora.PROJECTS[sys.argv[1]].get('build', []), sep='\n')" "$project")
  rm -rf "$output.files"
  flags+=(--outDir "$output.files")
fi
cd "${TSB_CORPORA:-$HOME/ref/corpora}"
ulimit -s unlimited
# Exit codes 1 and 2 only say that the project has errors.
# With tunables set, tsb doesn't start itself again for huge pages, which valgrind wouldn't follow.
GLIBC_TUNABLES=glibc.malloc.hugetlb=0 BLOOD_THREADS=1 RAYON_NUM_THREADS=1 valgrind --tool=callgrind --main-stacksize=1000000000 --max-stackframe=100000000 \
  --callgrind-out-file="$output" "$binary" "${flags[@]}" --isolatedDeclarations false --singleThreaded --pretty false \
  --extendedDiagnostics -p "$config" >"$output.log" 2>&1 || [ $? -le 2 ]
grep -E 'Instantiations|Types|refs' "$output.log"
