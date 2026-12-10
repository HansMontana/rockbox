#!/usr/bin/env python3
"""Test automatic firmware release tag selection and retry handling."""

from pathlib import Path
import subprocess
import sys
import tempfile


sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_tag import choose_release_tag, list_release_tags


COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER_COMMIT = "abcdef0123456789abcdef0123456789abcdef01"


def test_first_release_uses_base_tag():
    assert choose_release_tag("2026.12.10", "42", COMMIT, []) == "hans-2026.12.10"


def test_next_release_uses_next_same_day_number():
    tags = [
        ("hans-2026.12.10", "", ""),
        ("hans-2026.12.10.2", "", ""),
        ("hans-2026.12.10.4", "", ""),
        ("hans-2026.12.09", "", ""),
        ("hans-2026.12.10.preview", "", ""),
    ]
    assert (
        choose_release_tag("2026.12.10", "42", COMMIT, tags)
        == "hans-2026.12.10.5"
    )


def test_reuses_tag_for_same_run_after_date_rollover():
    tag = "hans-2026.12.10.2"
    subject = f"Rockbox release run=42 commit={COMMIT}"
    tags = [(tag, subject, COMMIT)]
    assert choose_release_tag("2026.12.11", "42", COMMIT, tags) == tag


def test_refuses_to_reuse_run_tag_for_another_commit():
    subject = f"Rockbox release run=42 commit={COMMIT}"
    try:
        choose_release_tag("2026.12.11", "42", OTHER_COMMIT,
                           [("hans-2026.12.10", subject, COMMIT)])
    except ValueError:
        return
    raise AssertionError("a tag owned by a different commit was reused")


def test_refuses_ambiguous_run_tags():
    tags = [
        (
            f"hans-2026.12.{day}",
            f"Rockbox release run=42 commit={COMMIT}",
            COMMIT,
        )
        for day in ("10", "11")
    ]
    try:
        choose_release_tag("2026.12.11", "42", COMMIT, tags)
    except ValueError:
        return
    raise AssertionError("multiple tags for one workflow run were accepted")


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    ).stdout.strip()


def test_annotated_tag_metadata_is_read_from_git():
    with tempfile.TemporaryDirectory(prefix="rockbox-release-tag-") as temp:
        repo = Path(temp)
        git(repo, "init", "--quiet")
        git(repo, "config", "user.name", "release tag test")
        git(repo, "config", "user.email", "release-tag-test@example.invalid")
        git(repo, "config", "commit.gpgsign", "false")
        git(repo, "config", "tag.gpgSign", "false")
        git(repo, "commit", "--allow-empty", "--quiet", "-m", "test commit")
        commit = git(repo, "rev-parse", "HEAD")
        tag = "hans-2026.12.10"
        subject = f"Rockbox release run=42 commit={commit}"
        git(repo, "tag", "-a", tag, "-m", subject)

        tags = list_release_tags(repo)
        assert tags == [(tag, subject, commit)], tags
        assert choose_release_tag("2026.12.11", "42", commit, tags) == tag


if __name__ == "__main__":
    test_first_release_uses_base_tag()
    test_next_release_uses_next_same_day_number()
    test_reuses_tag_for_same_run_after_date_rollover()
    test_refuses_to_reuse_run_tag_for_another_commit()
    test_refuses_ambiguous_run_tags()
    test_annotated_tag_metadata_is_read_from_git()
    print("Release tag allocation and retry checks passed")
