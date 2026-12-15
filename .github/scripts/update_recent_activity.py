#!/usr/bin/env python3
"""Refresh the Recent activity block in README.md from public GitHub events."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime

USER = "keshavk4"
README_PATH = "README.md"
START = "<!-- RECENT_ACTIVITY:START -->"
END = "<!-- RECENT_ACTIVITY:END -->"
MAX_ITEMS = 5
# The profile repo's own refresh commits would otherwise fill this section.
SKIP_REPOS = {f"{USER}/{USER}"}
EVENT_TYPES = {
    "PushEvent",
    "PullRequestEvent",
    "CreateEvent",
    "ReleaseEvent",
    "IssuesEvent",
}


def fetch_events() -> list[dict]:
    request = urllib.request.Request(
        f"https://api.github.com/users/{USER}/events/public?per_page=30",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "keshavk4-readme-activity",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:300]
        raise SystemExit(f"GitHub events request failed: {error.code} {detail}") from error
    except urllib.error.URLError as error:
        raise SystemExit(f"GitHub events request failed: {error.reason}") from error

    if not isinstance(payload, list):
        message = payload.get("message", "unexpected response") if isinstance(payload, dict) else "unexpected response"
        raise SystemExit(f"GitHub events request failed: {message}")
    return payload


def _clean(text: str, limit: int = 90) -> str:
    compact = " ".join(text.split())
    if len(compact) > limit:
        compact = compact[: limit - 1].rstrip() + "…"
    return compact.replace("[", "\\[").replace("]", "\\]")


def _date(event: dict) -> str:
    created = event.get("created_at") or ""
    try:
        return datetime.strptime(created, "%Y-%m-%dT%H:%M:%SZ").date().isoformat()
    except ValueError:
        return created[:10]


def _repo_link(event: dict) -> tuple[str, str] | None:
    repo = (event.get("repo") or {}).get("name") or ""
    if not repo or repo in SKIP_REPOS:
        return None
    name = repo.split("/", 1)[-1]
    return name, f"https://github.com/{repo}"


def format_event(event: dict) -> str | None:
    kind = event.get("type")
    if kind not in EVENT_TYPES:
        return None
    linked = _repo_link(event)
    if linked is None:
        return None
    name, url = linked
    link = f"[{name}]({url})"
    when = _date(event)
    payload = event.get("payload") or {}

    if kind == "PushEvent":
        commits = payload.get("commits") or []
        count = payload.get("size")
        if not isinstance(count, int) or count < 1:
            count = len(commits)
        if count > 1:
            action = f"Pushed {count} commits to {link}"
        else:
            action = f"Pushed to {link}"
        return f"- {when} — {action}"

    if kind == "PullRequestEvent":
        action = payload.get("action") or "updated"
        if action not in {"opened", "closed", "reopened"}:
            return None
        pull = payload.get("pull_request") or {}
        if action == "closed" and pull.get("merged"):
            verb = "Merged"
        else:
            verb = action.capitalize()
        number = payload.get("number") or pull.get("number")
        title = _clean(pull.get("title") or "")
        label = f"#{number}" if number else "a pull request"
        detail = f": {title}" if title else ""
        return f"- {when} — {verb} {label}{detail} in {link}"

    if kind == "CreateEvent":
        if payload.get("ref_type") != "repository":
            return None
        return f"- {when} — Created {link}"

    if kind == "ReleaseEvent":
        if payload.get("action") not in {None, "published", "created"}:
            return None
        release = payload.get("release") or {}
        tag = _clean(release.get("tag_name") or "")
        detail = f" {tag}" if tag else ""
        return f"- {when} — Published release{detail} in {link}"

    if kind == "IssuesEvent":
        action = payload.get("action")
        if action not in {"opened", "closed"}:
            return None
        issue = payload.get("issue") or {}
        number = issue.get("number")
        title = _clean(issue.get("title") or "")
        label = f"#{number}" if number else "an issue"
        detail = f": {title}" if title else ""
        return f"- {when} — {action.capitalize()} {label}{detail} in {link}"

    return None


def activity_lines(events: list[dict]) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for event in events:
        line = format_event(event)
        if line is None or line in seen:
            continue
        seen.add(line)
        lines.append(line)
        if len(lines) >= MAX_ITEMS:
            break
    if not lines:
        return ["_No recent public activity._"]
    return lines


def replace_section(readme: str, lines: list[str]) -> str:
    if START not in readme or END not in readme:
        raise SystemExit("README is missing recent-activity markers.")
    block = START + "\n" + "\n".join(lines) + "\n" + END
    before, _, rest = readme.partition(START)
    _, _, after = rest.partition(END)
    return before + block + after


def main() -> None:
    events = fetch_events()
    updated = replace_section(open(README_PATH, encoding="utf-8").read(), activity_lines(events))
    with open(README_PATH, "w", encoding="utf-8") as handle:
        handle.write(updated)


if __name__ == "__main__":
    try:
        main()
    except SystemExit as error:
        if error.code not in (None, 0):
            print(error, file=sys.stderr)
        raise
