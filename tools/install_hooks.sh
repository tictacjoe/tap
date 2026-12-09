#!/bin/bash
# Copy tools/hooks/pre-push into this repo's git hooks dir and make it
# executable. `git rev-parse --git-path hooks` finds the right dir in both a
# normal checkout and a worktree (hooks live in the shared common git dir).
set -e
root="$(git rev-parse --show-toplevel)"
hooks="$(git -C "$root" rev-parse --git-path hooks)"
case "$hooks" in /*) ;; *) hooks="$root/$hooks" ;; esac   # may be relative
mkdir -p "$hooks"
cp "$root/tools/hooks/pre-push" "$hooks/pre-push"
chmod +x "$hooks/pre-push" "$root/tools/hooks/pre-push"
echo "installed $hooks/pre-push"
