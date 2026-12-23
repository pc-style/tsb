#!/bin/sh
# Builds and runs the model of what an edit makes stale. usage: tests/model/run.sh [SCENARIO|all] [MAX_STATES]
#
# It needs Blood's `verify` package. A dependency on that in this workspace would stop `blood check` on every machine that hasn't
# fetched it (BLOOD_LIMITATIONS.md), so tests/model isn't a member. This puts the compiler and the model side by side in a workspace
# of their own, build/model, and fetches the package there.
set -e
root=$(cd "$(dirname "$0")/../.." && pwd)
at=$root/build/model
mkdir -p "$at/tsb" "$at/tests"
rm -rf "$at/tsb/src" "$at/tests/model"
cp -r "$root/src" "$root/package.blood" "$at/tsb/"
cp -r "$root/tests/model" "$at/tests/model"
sed -i 's#path: "../.."#path: "../../tsb"#' "$at/tests/model/package.blood"
echo 'Workspace { members: ["tsb", "tests/model"] }' > "$at/workspace.blood"
cd "$at"
[ -f package.lock ] || blood pkg lock
blood pkg fetch
blood --db "$at/db" build model.main --release -o "$at/model"
exec "$at/model" "$@"
