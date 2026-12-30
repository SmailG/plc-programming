#!/usr/bin/env bash
# Build the directory edition and push it to the `directory` branch when its content changed.
# CI runs this after the checks pass on main; the branch holds only what the build writes.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
branch=directory
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# A run for an older commit (tests that finished late, or a re-run) must not put old content back.
if [ "$(git rev-parse HEAD)" != "$(git ls-remote origin refs/heads/main | cut -f1)" ]; then
  echo "skipped: this commit is not the tip of main"
  exit 0
fi

python3 tools/directory/build.py "$work/out"
export GIT_INDEX_FILE="$work/index"
git --work-tree="$work/out" add --all --force .
tree=$(git write-tree)

parent=()
if [ -n "$(git ls-remote origin "refs/heads/$branch")" ]; then
  git fetch --quiet --depth=1 origin "refs/heads/$branch"
  if [ "$(git rev-parse 'FETCH_HEAD^{tree}')" = "$tree" ]; then
    echo "$branch is up to date"
    exit 0
  fi
  parent=(-p "$(git rev-parse FETCH_HEAD)")
fi
version=$(python3 -c 'import json; print(json.load(open(".claude-plugin/plugin.json"))["version"])')
commit=$(git commit-tree "$tree" ${parent[@]+"${parent[@]}"} -m "Directory edition $version" -m "Built from $(git rev-parse HEAD)")
git push origin "$commit:refs/heads/$branch"
