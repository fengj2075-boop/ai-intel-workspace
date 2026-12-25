#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == history ]]; then
  git diff --cached --quiet || exit 1
  git add -- data/run_history.json
else
  git add -- data/items.json data/events.json data/run_log.json data/github_hot.json data/stars_history.csv
  if test -f data/status.json; then git add -- data/status.json; fi
fi
python scripts/check_secrets.py
if git diff --cached --quiet; then
  echo 'No data changes to commit'
else
  git config user.name 'github-actions[bot]'
  git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
  git commit -m "data: daily update $(date -u +%F)"
fi
if test "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)"; then
  git push origin HEAD:main
fi
