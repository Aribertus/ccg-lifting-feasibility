#!/usr/bin/env bash
# Run from the repo root in WSL before the first push:
#   bash check_before_publish.sh
# It changes nothing. It lists what git would publish, flags big files,
# and looks for API keys.
set -uo pipefail

[ -d .git ] || git init -q -b main

echo "== 1. Largest files git would publish (GitHub refuses files over 100 MB)"
git ls-files --others --cached --exclude-standard -z \
  | xargs -0 du -k 2>/dev/null | sort -n | tail -15 \
  | awk '{printf "%8.1f MB  %s\n", $1/1024, $2}'

echo
echo "== 2. Total size to publish"
git ls-files --others --cached --exclude-standard -z \
  | xargs -0 du -ck 2>/dev/null | tail -1 | awk '{printf "%.1f MB\n", $1/1024}'

echo
echo "== 3. Files over 50 MB (should be none)"
git ls-files --others --cached --exclude-standard -z \
  | xargs -0 -I{} find {} -size +50M 2>/dev/null

echo
echo "== 4. Possible API keys (should be none)"
git ls-files --others --cached --exclude-standard -z \
  | xargs -0 grep -nIE 'sk-[A-Za-z0-9_-]{20,}|sk-or-v1-[A-Za-z0-9]{20,}|Bearer [A-Za-z0-9_-]{20,}' 2>/dev/null \
  | cut -c1-120

echo
echo "== 5. Ignored items in data/ (stay on your PC)"
git status --ignored --porcelain data | grep '^!!' | head -20
echo
echo "Done. If sections 3 and 4 are empty, the folder is safe to publish."
