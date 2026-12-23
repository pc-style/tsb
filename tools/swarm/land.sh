#!/usr/bin/env bash
# Lands committed work on main. The merge queue on the lead's orb puts it on top of main, checks the result and pushes it;
# this waits for the answer, so nobody checks a tree twice because someone else landed first.
# usage: tools/swarm/land.sh            (your work must be committed; the worktree may hold other edits)
#        SKIP_CHECK=1 tools/swarm/land.sh   pushes straight to main; only for text and tools
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
# The queue tests main after landings, not before each one. Whoever lands sees it when main is red.
show_tests() {
  git fetch -q origin refs/results/main 2>/dev/null || return 0
  local result
  result=$(git cat-file -p FETCH_HEAD)
  case "$result" in passed*) ;; *) echo; echo "main is red. $result" ;; esac
}
sync() { git fetch -q origin main || { tools/swarm/auth.sh; git fetch -q origin main; }; git rebase -q --autostash origin/main; }
sync
if [ "${SKIP_CHECK:-0}" = 1 ]; then
  for try in 1 2 3 4 5 6; do
    if git push -q origin HEAD:main 2>/tmp/land-push.log; then echo "landed $(git rev-parse --short HEAD)"; show_tests; exit 0; fi
    sync
  done
  echo "could not land after 6 tries"; cat /tmp/land-push.log; exit 1
fi
if [ "$(git rev-list --count origin/main..HEAD)" = 0 ]; then echo "nothing to land"; exit 0; fi
id="$(date +%s)-$RANDOM"
git push -q origin "HEAD:refs/heads/queue/$id"
for _ in $(seq 400); do
  sleep 3
  if git fetch -q origin "refs/results/$id" 2>/dev/null; then
    answer=$(git cat-file -p FETCH_HEAD)
    case "$answer" in
      landed*) sync; echo "$answer"; show_tests; exit 0 ;;
      *) echo "$answer"; exit 1 ;;
    esac
  fi
done
echo "no answer from the merge queue after 20 minutes; your commits are at refs/heads/queue/$id. Tell the lead."; exit 1
