#!/usr/bin/env python3
"""Exercise upstream-sync branch preparation against local Git remotes."""

import os
from pathlib import Path
import subprocess
import tempfile
import textwrap


SCRIPT = Path(__file__).with_name("prepare-upstream-sync.sh").resolve()
SYNC_BRANCH = "automation/upstream-sync"
CONFLICT_BRANCH = "automation/upstream-sync-conflict"


def git(repo, *args, check=True):
    result = subprocess.run(
        ["git", *args], cwd=repo, check=False,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if check and result.returncode:
        raise AssertionError(
            f"git {' '.join(args)} failed in {repo}:\n"
            f"{result.stdout}{result.stderr}"
        )
    return result


def configure(repo):
    git(repo, "config", "user.name", "upstream-sync test")
    git(repo, "config", "user.email", "upstream-sync-test@example.invalid")
    git(repo, "config", "commit.gpgsign", "false")


def init_bare(path):
    git(None, "init", "--quiet", "--bare", "--initial-branch=master", str(path))


def script_env(output, summary):
    env = os.environ.copy()
    env.update(
        BASE_BRANCH="master",
        FORK_REMOTE="origin",
        UPSTREAM_REMOTE="upstream",
        SYNC_BRANCH=SYNC_BRANCH,
        CONFLICT_BRANCH=CONFLICT_BRANCH,
        GITHUB_OUTPUT=str(output),
        GITHUB_STEP_SUMMARY=str(summary),
    )
    return env


def run_case(root, conflict):
    origin = root / "origin.git"
    upstream = root / "upstream.git"
    seed = root / "seed"
    init_bare(origin)
    init_bare(upstream)
    git(None, "init", "--quiet", "--initial-branch=master", str(seed))
    configure(seed)

    shared = seed / "apps" / "tagcache.c" if conflict else seed / "shared.txt"
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_text("base\n")
    git(seed, "add", "--all")
    git(seed, "commit", "--quiet", "-m", "common base")
    git(seed, "remote", "add", "origin", str(origin))
    git(seed, "remote", "add", "upstream", str(upstream))
    git(seed, "push", "--quiet", "origin", "master")
    git(seed, "push", "--quiet", "upstream", "master")

    fork_writer = root / "fork-writer"
    upstream_writer = root / "upstream-writer"
    git(None, "clone", "--quiet", str(origin), str(fork_writer))
    git(None, "clone", "--quiet", str(upstream), str(upstream_writer))
    configure(fork_writer)
    configure(upstream_writer)

    if conflict:
        (fork_writer / "apps" / "tagcache.c").write_text("base\nfork change\n")
        (upstream_writer / "apps" / "tagcache.c").write_text(
            "base\nupstream change\n"
        )
    else:
        (fork_writer / "fork-only.txt").write_text("fork change\n")
        (upstream_writer / "upstream-only.txt").write_text("upstream change\n")

    for repo, remote in ((fork_writer, "origin"), (upstream_writer, "origin")):
        git(repo, "add", "--all")
        git(repo, "commit", "--quiet", "-m", f"{remote} change")
        git(repo, "push", "--quiet", "origin", "master")

    integration = root / "integration"
    git(None, "clone", "--quiet", str(origin), str(integration))
    configure(integration)
    git(integration, "remote", "add", "upstream", str(upstream))

    output = root / "github-output"
    summary = root / "github-summary"
    env = script_env(output, summary)
    result = subprocess.run(
        ["bash", str(SCRIPT)], cwd=integration, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if result.returncode:
        raise AssertionError(
            f"sync script failed:\n{result.stdout}{result.stderr}"
        )
    outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
    return origin, upstream, integration, outputs, summary, result


def test_conflict_candidate_and_manual_work_preservation():
    with tempfile.TemporaryDirectory(prefix="rockbox-upstream-conflict-") as temp:
        root = Path(temp)
        origin, upstream, integration, outputs, summary, result = run_case(
            root, conflict=True
        )
        assert outputs["needs_pr"] == "true", outputs
        assert outputs["sync_status"] == "conflict", outputs
        assert outputs["pr_branch"] == CONFLICT_BRANCH, outputs
        assert outputs["conflict_files"] == "apps/tagcache.c", outputs
        assert outputs["conflict_branch_updated"] == "true", outputs
        assert "apps/tagcache.c" in summary.read_text()
        assert "CONFLICT (content)" in result.stdout + result.stderr

        conflict_ref = f"refs/heads/{CONFLICT_BRANCH}"
        upstream_tip = git(None, "--git-dir", str(upstream), "rev-parse",
                           "refs/heads/master").stdout.strip()
        candidate_tip = git(None, "--git-dir", str(origin), "rev-parse",
                            conflict_ref).stdout.strip()
        assert candidate_tip == upstream_tip, (candidate_tip, upstream_tip)

        # A later run may encounter an already-resolved branch. It must not
        # replace that manual work with the raw upstream tip.
        (integration / "apps" / "tagcache.c").write_text(
            "base\nfork and upstream changes resolved\n"
        )
        git(integration, "add", "apps/tagcache.c")
        git(integration, "commit", "--quiet", "-m", "manual conflict resolution")
        git(integration, "push", "--quiet", "origin", f"HEAD:{CONFLICT_BRANCH}")
        manual_tip = git(None, "--git-dir", str(origin), "rev-parse",
                         conflict_ref).stdout.strip()

        output = root / "github-output"
        output.unlink()
        result = subprocess.run(
            ["bash", str(SCRIPT)], cwd=integration,
            env=script_env(output, summary),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if result.returncode:
            raise AssertionError(f"repeat sync failed:\n{result.stdout}{result.stderr}")
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert outputs["conflict_branch_updated"] == "false", outputs
        assert git(None, "--git-dir", str(origin), "rev-parse",
                   conflict_ref).stdout.strip() == manual_tip


def test_resolved_conflict_candidate_stays_ready():
    with tempfile.TemporaryDirectory(prefix="rockbox-upstream-resolved-conflict-") as temp:
        root = Path(temp)
        origin, _, integration, outputs, summary, _ = run_case(root, conflict=True)
        assert outputs["sync_status"] == "conflict", outputs

        merge = git(integration, "merge", "--no-edit", "--no-ff", "origin/master",
                    check=False)
        assert merge.returncode != 0, merge.stdout + merge.stderr
        (integration / "apps" / "tagcache.c").write_text(
            "base\nfork and upstream changes resolved\n"
        )
        git(integration, "add", "apps/tagcache.c")
        git(integration, "commit", "--quiet", "-m", "resolve upstream conflict")
        git(integration, "push", "--quiet", "origin", f"HEAD:{CONFLICT_BRANCH}")
        resolved_tip = git(integration, "rev-parse", "HEAD").stdout.strip()

        output = root / "github-output"
        output.unlink()
        result = subprocess.run(
            ["bash", str(SCRIPT)], cwd=integration,
            env=script_env(output, summary),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if result.returncode:
            raise AssertionError(f"repeat sync failed:\n{result.stdout}{result.stderr}")
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert outputs["needs_pr"] == "true", outputs
        assert outputs["sync_status"] == "ready", outputs
        assert outputs["pr_branch"] == CONFLICT_BRANCH, outputs
        assert outputs["conflict_branch_updated"] == "false", outputs
        assert git(None, "--git-dir", str(origin), "rev-parse",
                   f"refs/heads/{CONFLICT_BRANCH}").stdout.strip() == resolved_tip


def test_successful_integration_branch():
    with tempfile.TemporaryDirectory(prefix="rockbox-upstream-success-") as temp:
        origin, _, _, outputs, _, _ = run_case(Path(temp), conflict=False)
        assert outputs["needs_pr"] == "true", outputs
        assert outputs["sync_status"] == "ready", outputs
        assert outputs["pr_branch"] == SYNC_BRANCH, outputs
        sync_tip = git(None, "--git-dir", str(origin), "rev-parse",
                       f"refs/heads/{SYNC_BRANCH}").stdout.strip()
        parents = git(None, "--git-dir", str(origin), "rev-list", "--parents",
                      "-n", "1", sync_tip).stdout.strip().split()
        assert len(parents) == 3, parents


def test_merged_conflict_candidate_uses_fresh_branch():
    with tempfile.TemporaryDirectory(prefix="rockbox-upstream-merged-conflict-") as temp:
        root = Path(temp)
        origin, upstream, integration, outputs, summary, _ = run_case(
            root, conflict=True
        )
        assert outputs["sync_status"] == "conflict", outputs

        conflict_ref = f"refs/heads/{CONFLICT_BRANCH}"
        merge = git(integration, "merge", "--no-edit", "--no-ff", "origin/master",
                    check=False)
        assert merge.returncode != 0, merge.stdout + merge.stderr
        (integration / "apps" / "tagcache.c").write_text(
            "base\nfork and upstream changes resolved\n"
        )
        git(integration, "add", "apps/tagcache.c")
        git(integration, "commit", "--quiet", "-m", "resolve upstream conflict")
        git(integration, "push", "--quiet", "origin", f"HEAD:{CONFLICT_BRANCH}")
        resolved_tip = git(integration, "rev-parse", "HEAD").stdout.strip()

        # Simulate merging the resolved candidate into fork master.
        git(integration, "push", "--quiet", "origin", "HEAD:master")
        assert git(None, "--git-dir", str(origin), "rev-parse",
                   "refs/heads/master").stdout.strip() == resolved_tip

        upstream_writer = root / "upstream-writer-next"
        git(None, "clone", "--quiet", str(upstream), str(upstream_writer))
        configure(upstream_writer)
        (upstream_writer / "apps" / "tagcache.c").write_text(
            "base\nupstream follow-up change\n"
        )
        git(upstream_writer, "add", "apps/tagcache.c")
        git(upstream_writer, "commit", "--quiet", "-m", "new upstream change")
        git(upstream_writer, "push", "--quiet", "origin", "master")

        output = root / "github-output"
        output.unlink()
        result = subprocess.run(
            ["bash", str(SCRIPT)], cwd=integration,
            env=script_env(output, summary),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if result.returncode:
            raise AssertionError(f"repeat sync failed:\n{result.stdout}{result.stderr}")
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        upstream_tip = git(None, "--git-dir", str(upstream), "rev-parse",
                           "refs/heads/master").stdout.strip()
        new_branch = outputs["pr_branch"]
        new_ref = f"refs/heads/{new_branch}"

        assert outputs["sync_status"] == "conflict", outputs
        assert new_branch.startswith(f"{CONFLICT_BRANCH}-"), outputs
        assert outputs["conflict_branch_updated"] == "true", outputs
        assert git(None, "--git-dir", str(origin), "rev-parse",
                   new_ref).stdout.strip() == upstream_tip
        assert git(None, "--git-dir", str(origin), "rev-parse",
                   conflict_ref).stdout.strip() == resolved_tip

        # A manually resolved SHA-specific candidate should remain ready on
        # later runs instead of being downgraded back to a conflict draft.
        merge = git(integration, "merge", "--no-edit", "--no-ff", "origin/master",
                    check=False)
        assert merge.returncode != 0, merge.stdout + merge.stderr
        (integration / "apps" / "tagcache.c").write_text(
            "base\nfork and upstream changes resolved again\n"
        )
        git(integration, "add", "apps/tagcache.c")
        git(integration, "commit", "--quiet", "-m", "resolve newer upstream conflict")
        git(integration, "push", "--quiet", "origin", f"HEAD:{new_branch}")
        resolved_new_tip = git(integration, "rev-parse", "HEAD").stdout.strip()

        output.unlink()
        result = subprocess.run(
            ["bash", str(SCRIPT)], cwd=integration,
            env=script_env(output, summary),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if result.returncode:
            raise AssertionError(f"resolved sync failed:\n{result.stdout}{result.stderr}")
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert outputs["sync_status"] == "ready", outputs
        assert outputs["pr_branch"] == new_branch, outputs
        assert outputs["conflict_branch_updated"] == "false", outputs
        assert git(None, "--git-dir", str(origin), "rev-parse",
                   new_ref).stdout.strip() == resolved_new_tip


def test_pr_creation_and_permission_failure():
    workflow = SCRIPT.parent.parent / "workflows" / "upstream-sync.yml"
    step = workflow.read_text().split(
        "      - name: Create or update integration PR and request CI\n", 1
    )[1].split("        run: |\n", 1)[1]
    script = textwrap.dedent(step)
    mock_gh = """
gh() {
    printf '%s\\n' "$*" >> "$GH_CALLS"
    case "$1 $2" in
        'pr list') ;;
        'pr create') if [ "$GH_FAIL" = true ]; then
            echo 'GitHub Actions is not permitted to create or approve pull requests' >&2
            return 1
        fi ;;
    esac
}
"""
    with tempfile.TemporaryDirectory(prefix="rockbox-upstream-pr-") as temp:
        calls = Path(temp) / "calls"
        env = os.environ.copy()
        env.update(
            GITHUB_REPOSITORY="example/fork",
            BASE_BRANCH="master",
            PR_BRANCH=SYNC_BRANCH,
            CONFLICT_FILES="",
            CONFLICT_BRANCH_UPDATED="",
            GH_CALLS=str(calls),
        )
        for status, fail in (("ready", "true"), ("ready", "false"),
                             ("conflict", "false")):
            calls.write_text("")
            env.update(SYNC_STATUS=status, GH_FAIL=fail)
            result = subprocess.run(
                ["bash", "-e", "-c", mock_gh + script], env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            commands = calls.read_text()
            assert "pr create " in commands, commands
            if fail == "true":
                assert result.returncode != 0, result
                assert "not permitted" in result.stderr, result.stderr
                assert "Settings > Actions > General" in result.stdout, result.stdout
                assert "workflow run" not in commands, commands
            else:
                assert result.returncode == 0, result.stderr
                assert ("--draft" in commands) == (status == "conflict"), commands
                assert ("workflow run" in commands) == (status == "ready"), commands


if __name__ == "__main__":
    test_conflict_candidate_and_manual_work_preservation()
    test_resolved_conflict_candidate_stays_ready()
    test_merged_conflict_candidate_uses_fresh_branch()
    test_successful_integration_branch()
    test_pr_creation_and_permission_failure()
    print("Upstream sync conflict and success paths passed")
