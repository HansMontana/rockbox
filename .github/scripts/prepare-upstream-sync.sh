#!/usr/bin/env bash
set -euo pipefail

fork_remote=${FORK_REMOTE:-origin}
upstream_remote=${UPSTREAM_REMOTE:-upstream}
base_branch=${BASE_BRANCH:-master}
sync_branch=${SYNC_BRANCH:-automation/upstream-sync}
conflict_branch=${CONFLICT_BRANCH:-automation/upstream-sync-conflict}

fork_ref="refs/remotes/$fork_remote/$base_branch"
upstream_ref="refs/remotes/$upstream_remote/$base_branch"

git fetch "$fork_remote" "refs/heads/$base_branch:$fork_ref"
git fetch "$upstream_remote" "refs/heads/$base_branch:$upstream_ref"

write_output() {
    if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
        printf '%s=%s\n' "$1" "$2" >> "$GITHUB_OUTPUT"
    fi
}

publish_conflict_candidate() {
    local reason=$1
    local conflicts=$2
    local conflict_ref="refs/remotes/$fork_remote/$conflict_branch"
    local branch_updated=true

    echo "::warning::$reason Conflicting paths: ${conflicts:-unknown}"

    if git ls-remote --exit-code --heads "$fork_remote" \
            "refs/heads/$conflict_branch" >/dev/null 2>&1; then
        git fetch "$fork_remote" "refs/heads/$conflict_branch:$conflict_ref"
        if git merge-base --is-ancestor "$conflict_ref" "$upstream_ref"; then
            git switch --force-create "$conflict_branch" "$upstream_ref"
            git push "$fork_remote" "refs/heads/$conflict_branch"
        else
            # Do not replace a branch that may contain a manual resolution.
            echo "::warning::Leaving existing $conflict_branch untouched because it contains work beyond upstream master."
            branch_updated=false
        fi
    else
        git switch --force-create "$conflict_branch" "$upstream_ref"
        git push "$fork_remote" "refs/heads/$conflict_branch"
    fi

    write_output needs_pr true
    write_output sync_status conflict
    write_output pr_branch "$conflict_branch"
    write_output conflict_files "$conflicts"
    write_output conflict_branch_updated "$branch_updated"

    if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        {
            printf '## Upstream integration needs conflict resolution\n\n'
            printf '%s\n\n' "$reason"
            printf 'Conflicting paths: `%s`\n\n' "${conflicts:-unknown}"
            printf 'Draft PR branch: `%s`\n' "$conflict_branch"
        } >> "$GITHUB_STEP_SUMMARY"
    fi
}

if git merge-base --is-ancestor "$upstream_ref" "$fork_ref"; then
    echo "Fork master already contains upstream master; no integration PR needed."
    write_output needs_pr false
    exit 0
fi

git switch --detach "$fork_ref"

if git ls-remote --exit-code --heads "$fork_remote" \
        "refs/heads/$sync_branch" >/dev/null 2>&1; then
    sync_ref="refs/remotes/$fork_remote/$sync_branch"
    git fetch "$fork_remote" "refs/heads/$sync_branch:$sync_ref"
    git switch --force-create "$sync_branch" "$sync_ref"
    if ! git merge --no-edit "$fork_ref"; then
        reason="Could not merge current fork master into the upstream-sync branch."
        conflicts=$(git diff --name-only --diff-filter=U | tr '\n' ',')
        conflicts=${conflicts%,}
        git merge --abort || true
        publish_conflict_candidate "$reason" "$conflicts"
        exit 0
    fi
else
    git switch --force-create "$sync_branch" "$fork_ref"
fi

if ! git merge --no-edit "$upstream_ref"; then
    reason="Upstream integration has conflicts. Resolve them manually before merging."
    conflicts=$(git diff --name-only --diff-filter=U | tr '\n' ',')
    conflicts=${conflicts%,}
    git merge --abort || true
    publish_conflict_candidate "$reason" "$conflicts"
    exit 0
fi

git push "$fork_remote" "refs/heads/$sync_branch"
write_output needs_pr true
write_output sync_status ready
write_output pr_branch "$sync_branch"
