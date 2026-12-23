#!/usr/bin/env bash
# The merge queue: takes refs/heads/queue/ID from the shared repository, checks them on top of main in batches, and lands them.
# Runs on the lead's orb as the service `swarm-queue`. The answer for ID is a blob at refs/results/ID, whose first line starts
# with "landed" or "failed"; land.sh waits for it.
# usage: tools/swarm/queue.sh BARE_REPOSITORY
set -uo pipefail
bare=$1
work=/home/user/git/queue-work
export PATH="$HOME/.blood/bin:$PATH"
[ -d "$work" ] || git clone -q "$bare" "$work"
cd "$work"
git config user.name "tsb merge queue"
git config user.email "queue@tsb.invalid"
git config commit.gpgsign false

answer() { # ID, text on stdin
  git -C "$bare" update-ref "refs/results/$1" "$(git -C "$bare" hash-object -w --stdin)"
  git -C "$bare" update-ref -d "refs/heads/queue/$1"
}

# Puts the commits of each ID on top of main; `batch` keeps the ones that apply.
stack() {
  batch=()
  git cherry-pick --abort 2>/dev/null
  git fetch -q origin '+refs/heads/*:refs/remotes/origin/*'
  git checkout -q -f -B main origin/main
  git clean -qfd
  local id
  for id in "$@"; do
    local before
    before=$(git rev-parse HEAD)
    if [ -z "$(git rev-list origin/main.."origin/queue/$id")" ]; then echo "landed: nothing new" | answer "$id"; continue; fi
    if git cherry-pick --empty=drop "origin/main..origin/queue/$id" >/tmp/queue-pick.log 2>&1; then
      batch+=("$id")
    else
      git cherry-pick --abort 2>/dev/null || true
      git reset -q --hard "$before"
      # It may only conflict with others in this batch, so tell its owner only when it was first in line.
      if [ ${#batch[@]} = 0 ]; then { echo "failed: conflicts with main; rebase and land again"; tail -15 /tmp/queue-pick.log; } | answer "$id"; fi
    fi
  done
}

gate() {
  tools/port/stubs.sh >/tmp/queue-check.log 2>&1 || return 1
  rm -rf /tmp/queue-db
  timeout 400 blood --db /tmp/queue-db check >/tmp/queue-check.log 2>&1 || return 1
  if [ -x tools/swarm/smoke.sh ]; then timeout 400 tools/swarm/smoke.sh >/tmp/queue-check.log 2>&1 || return 1; fi
}

attempt() {
  stack "$@"
  [ ${#batch[@]} = 0 ] && return 0
  # One heavy thing at a time on this machine: whoever times something holds the same lock.
  exec 9>/tmp/machine.lock; flock 9
  local start=$SECONDS ok=0
  gate 9>&- && ok=1
  exec 9>&-
  if [ $ok = 1 ]; then
    if git push -q origin HEAD:main 2>/dev/null; then
      local id
      for id in "${batch[@]}"; do echo "landed $(git rev-parse --short HEAD) with ${#batch[@]} in the batch, checked in $((SECONDS - start)) s" | answer "$id"; done
      echo "$(date -u +%T) landed ${batch[*]} in $((SECONDS - start)) s"
    fi # else someone pushed directly: the refs are still queued, so the next round takes them
    return 0
  fi
  echo "$(date -u +%T) refused ${batch[*]} in $((SECONDS - start)) s"
  if [ ${#batch[@]} = 1 ]; then
    { echo "failed: the tree with your commits on top of main is refused. First errors:"; head -70 /tmp/queue-check.log; } | answer "${batch[0]}"
    return 0
  fi
  # Someone in the batch breaks it: try the halves.
  local ids=("${batch[@]}") half=$((${#batch[@]} / 2))
  attempt "${ids[@]:0:half}"
  attempt "${ids[@]:half}"
}

while true; do
  mapfile -t ids < <(git -C "$bare" for-each-ref --sort=creatordate --format='%(refname:lstrip=3)' refs/heads/queue/ | head -6)
  if [ ${#ids[@]} = 0 ]; then sleep 1; continue; fi
  attempt "${ids[@]}"
done
