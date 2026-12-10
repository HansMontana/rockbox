#!/usr/bin/env python3
"""Choose an automatic date-based firmware release tag."""

from datetime import datetime
import argparse
import re
import subprocess
import sys


TAG_RE = re.compile(r"^hans-([0-9]{4}\.[0-9]{2}\.[0-9]{2})(?:\.([0-9]+))?$")
RUN_RE = re.compile(
    r"^Rockbox release run=([0-9]+) commit=([0-9a-f]{40})$"
)


def list_release_tags(cwd=None):
    result = subprocess.run(
        [
            "git", "tag", "--list", "hans-*", "--format="
            "%(refname:short)%09%(contents:subject)%09%(*objectname)",
        ],
        cwd=cwd,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    tags = []
    for line in result.stdout.splitlines():
        fields = line.split("\t", 2)
        if len(fields) == 3:
            tags.append(tuple(fields))
    return tags


def choose_release_tag(date, run_id, source_sha, tags):
    """Return the next tag or this workflow run's previously allocated tag.

    Each item in tags is (tag_name, annotated_subject, peeled_commit_sha).
    """
    try:
        datetime.strptime(date, "%Y.%m.%d")
    except ValueError as exc:
        raise ValueError(f"invalid release date: {date}") from exc

    if not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}", date):
        raise ValueError(f"invalid release date: {date}")
    if not re.fullmatch(r"[0-9]+", str(run_id)):
        raise ValueError(f"invalid workflow run ID: {run_id}")
    if not re.fullmatch(r"[0-9a-f]{40}", source_sha):
        raise ValueError("source commit must be a full lowercase Git SHA")

    existing_for_run = []
    highest_release_number = 0
    for name, subject, peeled_sha in tags:
        marker = RUN_RE.fullmatch(subject)
        if marker and marker.group(1) == str(run_id):
            if marker.group(2) != source_sha or peeled_sha != source_sha:
                raise ValueError(
                    f"release tag {name} for this workflow run points to a "
                    "different commit"
                )
            if not TAG_RE.fullmatch(name):
                raise ValueError(
                    f"workflow run {run_id} has a malformed release tag: {name}"
                )
            existing_for_run.append(name)

        match = TAG_RE.fullmatch(name)
        if not match or match.group(1) != date:
            continue
        suffix = match.group(2)
        number = int(suffix) if suffix else 1
        highest_release_number = max(highest_release_number, number)

    if len(existing_for_run) > 1:
        raise ValueError(
            f"workflow run {run_id} has multiple allocated release tags"
        )
    if existing_for_run:
        return existing_for_run[0]

    if highest_release_number == 0:
        return f"hans-{date}"
    return f"hans-{date}.{highest_release_number + 1}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="UTC date as YYYY.MM.DD")
    parser.add_argument("--run-id", required=True, help="GitHub Actions run ID")
    parser.add_argument("--source-sha", required=True, help="full source commit SHA")
    args = parser.parse_args()

    try:
        tag = choose_release_tag(
            args.date, args.run_id, args.source_sha, list_release_tags()
        )
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(f"release tag allocation failed: {exc}", file=sys.stderr)
        return 1
    print(tag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
