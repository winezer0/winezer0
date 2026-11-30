#!/usr/bin/env python3
"""Refresh dynamic sections in the GitHub profile README."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


OWNER = "winezer0"
README = Path(__file__).resolve().parents[1] / "README.md"
API_ROOT = "https://api.github.com"
PROJECT_START = "<!-- RECENT_PROJECTS:START -->"
PROJECT_END = "<!-- RECENT_PROJECTS:END -->"
RELEASE_START = "<!-- LATEST_RELEASES:START -->"
RELEASE_END = "<!-- LATEST_RELEASES:END -->"
MAX_PROJECTS = 5
MAX_RELEASES = 5


def api_get(path: str) -> object:
    """Fetch a JSON response from the GitHub REST API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "winezer0-profile-readme",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{API_ROOT}{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def markdown_text(value: str) -> str:
    """Normalize API text for safe use in a Markdown table."""
    return re.sub(r"\s+", " ", value.replace("|", "\\|")).strip()


def list_projects() -> list[dict[str, object]]:
    """Return recently pushed, non-fork repositories."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=90)
    repos: list[dict[str, object]] = []
    for page in range(1, 4):
        payload = api_get(
            f"/users/{OWNER}/repos?type=owner&sort=pushed&per_page=100&page={page}"
        )
        if not isinstance(payload, list) or not payload:
            break
        for repo in payload:
            pushed_at = repo.get("pushed_at")
            if (
                repo.get("fork")
                or repo.get("archived")
                or repo.get("name", "").lower() == OWNER.lower()
                or not pushed_at
                or datetime.fromisoformat(pushed_at.replace("Z", "+00:00")) < cutoff
            ):
                continue
            repos.append(repo)
        if len(payload) < 100:
            break
    return repos


def render_projects(repos: list[dict[str, object]]) -> str:
    """Render the recent project list as Markdown bullets."""
    if not repos:
        return "_最近 90 天没有符合条件的项目更新。_"
    lines = []
    for repo in repos[:MAX_PROJECTS]:
        name = str(repo["name"])
        description = markdown_text(str(repo.get("description") or "暂无项目简介"))
        language = repo.get("language")
        pushed = datetime.fromisoformat(str(repo["pushed_at"]).replace("Z", "+00:00"))
        details = f" · {language}" if language else ""
        lines.append(
            f"- [{name}](https://github.com/{OWNER}/{name}) — {description}{details} · 更新于 {pushed:%Y-%m-%d}"
        )
    return "\n".join(lines)


def list_releases(repos: list[dict[str, object]]) -> list[dict[str, object]]:
    """Collect recent releases from recently active owned repositories."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=365)
    releases = []
    for repo in repos[:20]:
        name = str(repo["name"])
        try:
            release = api_get(f"/repos/{OWNER}/{name}/releases/latest")
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                continue
            raise
        if not isinstance(release, dict) or not release.get("published_at"):
            continue
        published = datetime.fromisoformat(
            str(release["published_at"]).replace("Z", "+00:00")
        )
        if published >= cutoff:
            releases.append((published, name, release))
    releases.sort(key=lambda item: item[0], reverse=True)
    return [item[2] | {"_repo": item[1]} for item in releases[:MAX_RELEASES]]


def render_releases(releases: list[dict[str, object]]) -> str:
    """Render the latest release list as Markdown bullets."""
    if not releases:
        return "_最近一年没有公开 Release。_"
    lines = []
    for release in releases:
        name = str(release["_repo"])
        tag = markdown_text(str(release.get("tag_name") or "latest"))
        url = str(release.get("html_url") or f"https://github.com/{OWNER}/{name}/releases")
        published = datetime.fromisoformat(
            str(release["published_at"]).replace("Z", "+00:00")
        )
        lines.append(f"- [{name} {tag}]({url}) · {published:%Y-%m-%d}")
    return "\n".join(lines)


def replace_section(content: str, start: str, end: str, body: str) -> str:
    """Replace one marker-delimited README section."""
    pattern = re.escape(start) + r".*?" + re.escape(end)
    replacement = f"{start}\n{body}\n{end}"
    updated, count = re.subn(pattern, lambda _: replacement, content, count=1, flags=re.S)
    if count != 1:
        raise ValueError(f"README markers missing or duplicated: {start}")
    return updated


def main() -> None:
    """Update dynamic README sections from public repository data."""
    repos = list_projects()
    releases = list_releases(repos)
    content = README.read_text(encoding="utf-8")
    content = replace_section(content, PROJECT_START, PROJECT_END, render_projects(repos))
    content = replace_section(content, RELEASE_START, RELEASE_END, render_releases(releases))
    README.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
