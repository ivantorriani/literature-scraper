#!/bin/sh
# Commit whatever the job changed under site/.
set -e
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add site
git diff --cached --quiet || git commit -m "$1"
for try in 1 2 3; do  # another job may save at the same moment
  git pull --rebase origin main && git push origin HEAD:main && exit 0
  sleep 3
done
exit 1
