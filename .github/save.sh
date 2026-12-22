#!/bin/sh
# Commit whatever the job changed under site/.
set -e
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add site
git diff --cached --quiet || git commit -m "$1"
git pull --rebase origin main
git push origin HEAD:main
