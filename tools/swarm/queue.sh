#!/usr/bin/env bash
# The merge queue: takes refs/heads/queue/ID from the shared repository, checks them on top of main in batches, and lands them.
# Runs on the lead's orb as the service `swarm-queue`. The answer for ID is a blob at refs/results/ID, whose first line starts
# with "landed" or "failed"; land.sh waits for it.
# When nothing waits, it also runs every test on main, at most twice an hour. The result is a blob at refs/results/main, whose first
# line starts with "passed", "failed" or "stopped"; land.sh shows the last two. refs/results/good is the last commit that passed.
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

# Builds the test runner and runs every case of passing.txt, then the unit tests. An old database can make a build hang.
run_tests() {
  tests/conformance/editor/build.sh && tools/port/stubs.sh && rm -rf /tmp/queue-test-db || return 2
  timeout 900 blood --db /tmp/queue-test-db build tsb_test.main -o build/tsb-test --dev --opt 2 || return 2
  local code=0
  timeout 1800 build/tsb-test check --scratch /tmp/queue-tests || code=$?
  timeout 900 blood --db /tmp/queue-test-db test >/tmp/queue-units.log 2>&1 && return $code
  # The line before "fail" has the name of the test. Without one, the tests didn't build or didn't end.
  if ! awk '/^  fail/ { print "REGRESSED unit test: " name; n++ } { name = $0 } END { exit !n }' /tmp/queue-units.log; then
    tail -15 /tmp/queue-units.log
    return 2
  fi
  [ $code = 0 ] && code=1
  return $code
}

next_test=0 tested=""
test_main() {
  [ $SECONDS -ge $next_test ] && [ "$(git -C "$bare" rev-parse main)" != "$tested" ] || return 0
  # Whoever holds the lock may take long, and landings that come in the meantime go first.
  exec 9>/tmp/machine.lock; flock -n 9 || return 0
  stack
  tested=$(git rev-parse HEAD) next_test=$((SECONDS + 1800))
  local start=$SECONDS log=/tmp/queue-tests.log at good word
  at="main at $(git rev-parse --short HEAD), $(date -u +%H:%MZ)"
  run_tests >$log 2>&1 9>&-
  local code=$?
  exec 9>&-
  good=$(git -C "$bare" rev-parse -q --verify --short refs/results/good)
  if [ $code = 0 ]; then
    word=passed
    git -C "$bare" update-ref refs/results/good "$tested"
    echo "passed: every case of passing.txt and every unit test, on $at"
  else
    if grep -aq '^REGRESSED ' $log; then
      word=failed
      echo "failed: $(grep -ac '^REGRESSED ' $log) cases stopped passing, on $at"
      grep -a '^REGRESSED ' $log | cut -c11-200 | sed 's/^/  /' | head -20
    else
      word=stopped
      echo "stopped: the tests could not run (exit $code), on $at. Last lines:"
      tail -15 $log | cut -c1-200 | sed 's/^/  /'
    fi
    if [ -n "$good" ]; then
      echo "$(git rev-list --count "$good..HEAD") commits since the last good run, at $good:"
      git log --format='  %h %s' "$good..HEAD" | cut -c1-120 | head -40
    else
      echo "no good run is recorded yet"
    fi
  fi >/tmp/queue-tests.result
  git -C "$bare" update-ref refs/results/main "$(git -C "$bare" hash-object -w /tmp/queue-tests.result)"
  echo "$(date -u +%T) tests $word on $at in $((SECONDS - start)) s"
}

while true; do
  mapfile -t ids < <(git -C "$bare" for-each-ref --sort=creatordate --format='%(refname:lstrip=3)' refs/heads/queue/ | head -6)
  if [ ${#ids[@]} = 0 ]; then test_main; sleep 1; continue; fi
  attempt "${ids[@]}"
done
