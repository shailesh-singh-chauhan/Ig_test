#!/bin/sh
# Prepare git inside the container, then start the studio server.
set -e
cd /app
git config --global --add safe.directory /app
git config --global user.name  "${GIT_AUTHOR_NAME:-Chalain Ghoomne studio}"
git config --global user.email "${GIT_AUTHOR_EMAIL:-studio@localhost}"
if [ -n "$GH_TOKEN" ]; then
  gh auth setup-git >/dev/null 2>&1 || echo "[studio] gh auth setup-git failed: pushes may not work"
else
  echo "[studio] GH_TOKEN not set: content can't be pushed to GitHub (carousels need that)"
fi
exec python studio/server.py
