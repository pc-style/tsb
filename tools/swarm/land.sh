#!/usr/bin/env bash
# Lands committed work on the integration branch: rebase, check, push; retries when someone else landed first.
# usage: tools/swarm/land.sh            (your work must be committed; the worktree may hold other edits)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
for try in 1 2 3 4 5 6; do
  git fetch -q origin main || { tools/swarm/auth.sh; git fetch -q origin main; }
  git rebase -q --autostash origin/main
  if [ "${SKIP_CHECK:-0}" != 1 ]; then
    tools/port/stubs.sh >/tmp/land-stubs.log 2>&1 || { echo "stubs.sh failed"; cat /tmp/land-stubs.log; exit 1; }
    # From an empty store on the first try: one that has lived through a big rebase can take minutes instead of seconds.
    [ "$try" = 1 ] && rm -rf /tmp/land-db
    if ! blood --db /tmp/land-db check >/tmp/land-check.log 2>&1; then
      echo "blood check failed on the rebased tree; not landed. First errors:"; head -60 /tmp/land-check.log; exit 1
    fi
  fi
  if git push -q origin HEAD:main 2>/tmp/land-push.log; then echo "landed $(git rev-parse --short HEAD)"; exit 0; fi
  sleep $((RANDOM % 4 + 1))
done
echo "could not land after 6 tries"; cat /tmp/land-push.log; exit 1
