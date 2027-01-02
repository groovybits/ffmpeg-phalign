#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Apply only to a clean disposable worktree at the exact source revision.
set -eu
base=483ff23a6e4ae20cea450994f62a01dbb05790c9
here=$(cd "$(dirname "$0")" && pwd)
case "${1:-}" in
    phalign) tree=8d8350ae487032f33e1133343643b718ffa1d3d9 ;;
    framealign) tree=f1b80a7a837ae2e11ee743108c2fe6a10d57ac11 ;;
    *) echo "Usage: sh prepare.sh phalign|framealign FFmpeg-worktree" >&2; exit 2 ;;
esac
[ "$#" -eq 2 ] || exit 2
cd "$2"
[ "$(git rev-parse --show-prefix)" = "" ] &&
[ "$(git rev-parse HEAD)" = "$base" ] &&
[ -z "$(git status --porcelain --untracked-files=normal)" ] || {
    echo "Use a clean FFmpeg worktree at $base." >&2
    exit 1
}
# The compact deltas are scoped to the verified base above. Export a normal
# context diff with git diff --cached after checking the resulting tree.
set -- "$here/$1/01-filter.patch" "$here/$1/02-fate.patch"
git apply --index --check --whitespace=error --unidiff-zero "$@"
git apply --index --whitespace=error --unidiff-zero "$@"
git diff --cached --check
[ "$(git write-tree)" = "$tree" ] || { echo "Unexpected tree. Inspect staging." >&2; exit 1; }
git diff --cached --stat
