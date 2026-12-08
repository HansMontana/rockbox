#!/usr/bin/env bash
set -euo pipefail

fork_remote=${FORK_REMOTE:-origin}
upstream_remote=${UPSTREAM_REMOTE:-upstream}
base_branch=${BASE_BRANCH:-master}
sync_branch=${SYNC_BRANCH:-automation/upstream-sync}

fork_ref="refs/remotes/$fork_remote/$base_branch"
upstream_ref="refs/remotes/$upstream_remote/$base_branch"

git fetch "$fork_remote" "refs/heads/$base_branch:$fork_ref"
git fetch "$upstream_remote" "refs/heads/$base_branch:$upstream_ref"

write_output() {
    if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
        printf 'needs_pr=%s\n' "$1" >> "$GITHUB_OUTPUT"
    fi
}

if git merge-base --is-ancestor "$upstream_ref" "$fork_ref"; then
    echo "Fork master already contains upstream master; no integration PR needed."
    write_output false
    exit 0
fi

git switch --detach "$fork_ref"

if git ls-remote --exit-code --heads "$fork_remote" \
        "refs/heads/$sync_branch" >/dev/null 2>&1; then
    sync_ref="refs/remotes/$fork_remote/$sync_branch"
    git fetch "$fork_remote" "refs/heads/$sync_branch:$sync_ref"
    git switch --force-create "$sync_branch" "$sync_ref"
    if ! git merge --no-edit "$fork_ref"; then
        echo "::error::Could not merge current fork master into the upstream-sync branch. Resolve the conflicts manually."
        git merge --abort || true
        exit 1
    fi
else
    git switch --force-create "$sync_branch" "$fork_ref"
fi

if ! git merge --no-edit "$upstream_ref"; then
    echo "::error::Upstream integration has conflicts. Resolve them manually on a branch based on master."
    git merge --abort || true
    exit 1
fi

git push "$fork_remote" "refs/heads/$sync_branch"
write_output true
