#!/usr/bin/env bash
# Commit posts/, state/ and docs/ and push, retrying if someone else pushed meanwhile.
set -u
git config user.name "autopost-bot"
git config user.email "autopost-bot@users.noreply.github.com"
git add -A posts state docs
if git diff --cached --quiet; then
  echo "Nothing to commit."
  exit 0
fi
git commit -q -m "$1"
for i in 1 2 3 4; do
  if git pull -q --rebase --autostash && git push -q; then
    echo "Pushed."
    exit 0
  fi
  sleep $((i * 5))
done
echo "Push failed after retries."
exit 1
