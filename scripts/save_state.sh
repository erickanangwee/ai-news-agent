#!/usr/bin/env bash
# Save a news.db to the `data` branch, replacing what is there.
#
# What: makes one commit holding only news.db and force-pushes it to origin/data.
# Why:  runners are wiped after every job, so the DB has to live somewhere else.
#       The commit has no parent, so the branch never grows: committing a changed
#       binary normally would add a full copy to the history every day.
# Where: publish.yml runs it last, after `app.state prune` and `check`. You run it
#        once by hand to create the branch. It needs push access to origin.
#
# There is no undo, and the branch is public: only pass it a pruned DB.
#
#   scripts/save_state.sh backend/news.db
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: save_state.sh <db file>" >&2
  exit 2
fi
if [ ! -s "$1" ]; then # -s: exists and is not empty
  echo "error: $1 is missing or empty" >&2
  exit 1
fi

# Low-level git commands, because they build the commit without a checkout: the
# files you are working on, your branch and your staged changes are not touched.
# --no-filters stores the exact bytes; line-ending conversion would corrupt a DB.
blob=$(git hash-object -w --no-filters -- "$1")
tree=$(printf '100644 blob %s\tnews.db\n' "$blob" | git mktree)
# Runners have no git identity, and a fixed one keeps yours out of a public branch.
commit=$(git -c user.name="github-actions[bot]" \
  -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit-tree "$tree" -m "Save news.db")

git push --force origin "$commit:refs/heads/data"
