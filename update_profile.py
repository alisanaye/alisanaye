#!/usr/bin/env python3
"""Fetch live GitHub stats via GraphQL and render dark_mode.svg & light_mode.svg."""

from __future__ import annotations

import html
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
GRAPHQL_URL = "https://api.github.com/graphql"

GRAPHQL_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    followers {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
    }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      privacy: PUBLIC
      isFork: false
    ) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        stargazerCount
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "filename": "dark_mode.svg",
        "bg": "#0d1117",
        "border": "#30363d",
        "text": "#e6edf3",
        "muted": "#7d8590",
        "dots": "#3b434d",
        "accent": "#58a6ff",
        "accent_alt": "#7ee787",
        "ascii": "#c9d1d9",
        "swatches": ["#ff7b72", "#ffa657", "#e3b341", "#7ee787", "#79c0ff", "#d2a8ff"],
    },
    "light": {
        "filename": "light_mode.svg",
        "bg": "#ffffff",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#656d76",
        "dots": "#afb8c1",
        "accent": "#0969da",
        "accent_alt": "#1a7f37",
        "ascii": "#24292f",
        "swatches": ["#cf222e", "#bc4c00", "#9a6700", "#1a7f37", "#0969da", "#8250df"],
    },
}

LINE_WIDTH = 56


def fetch_github_stats(username: str, token: str) -> dict[str, int]:
    """Query GitHub GraphQL API for repos, stars, commits, and followers."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": f"{username}-profile-updater",
    }

    total_stars = 0
    total_repos = 0
    followers = 0
    commits = 0
    cursor: str | None = None

    while True:
        payload = json.dumps(
            {
                "query": GRAPHQL_QUERY,
                "variables": {"login": username, "cursor": cursor},
            }
        ).encode("utf-8")
        req = urllib.request.Request(GRAPHQL_URL, data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))

        if "errors" in data:
            raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

        user = data["data"]["user"]
        if user is None:
            raise RuntimeError(f"GitHub user '{username}' not found")

        followers = user["followers"]["totalCount"]
        contrib = user["contributionsCollection"]
        commits = contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]

        repos = user["repositories"]
        total_repos = repos["totalCount"]
        total_stars += sum(node["stargazerCount"] for node in repos["nodes"])

        if not repos["pageInfo"]["hasNextPage"]:
            break
        cursor = repos["pageInfo"]["endCursor"]

    return {
        "repos": total_repos,
        "stars": total_stars,
        "commits": commits,
        "followers": followers,
    }


def format_uptime(start_year: int) -> str:
    """Compute years of experience from career_start_year."""
    years = max(0, datetime.now(timezone.utc).year - start_year)
    if years == 0:
        return "< 1 year"
    if years == 1:
        return "1 year"
    return f"{years} years"


def format_number(n: int) -> str:
    return f"{n:,}"


def dotted_line(
    x: int,
    y: int,
    key: str,
    value: str,
    theme: dict[str, Any],
    value_color: str | None = None,
) -> str:
    """Render a single monospace dotted key/value line without overlap."""
    max_val_len = LINE_WIDTH - len(key) - 5  # at least 3 dots + 2 spaces
    if len(value) > max_val_len:
        value = value[: max(1, max_val_len - 1)] + "…"
    dots_count = max(3, LINE_WIDTH - len(key) - len(value) - 2)
    dots = "." * dots_count
    v_color = value_color or theme["text"]
    return (
        f'<text x="{x}" y="{y}" xml:space="preserve">'
        f'<tspan fill="{theme["accent"]}" font-weight="600">{html.escape(key)}</tspan>'
        f'<tspan fill="{theme["dots"]}"> {dots} </tspan>'
        f'<tspan fill="{v_color}">{html.escape(value)}</tspan>'
        f"</text>"
    )


def build_svg(
    ascii_lines: list[str],
    config: dict[str, Any],
    stats: dict[str, int],
    theme: dict[str, Any],
) -> str:
    """Build the full SVG card for a given theme."""
    width = 960
    height = 480
    ascii_x = 28
    ascii_y = 48
    ascii_lh = 18

    info_x = 412
    info_y = 48
    info_lh = 22

    fields = config["fields"]
    uptime = format_uptime(int(config["career_start_year"]))
    header = config.get("header", f"{config['username']}@github")

    ascii_elements = []
    for idx, line in enumerate(ascii_lines):
        y = ascii_y + idx * ascii_lh
        ascii_elements.append(
            f'<text x="{ascii_x}" y="{y}" fill="{theme["ascii"]}" xml:space="preserve">'
            f"{html.escape(line)}</text>"
        )

    info_elements = []
    cur_y = info_y

    # Header
    info_elements.append(
        f'<text x="{info_x}" y="{cur_y}" fill="{theme["accent_alt"]}" '
        f'font-size="16" font-weight="700" xml:space="preserve">{html.escape(header)}</text>'
    )
    cur_y += 20
    info_elements.append(
        f'<text x="{info_x}" y="{cur_y}" fill="{theme["border"]}" xml:space="preserve">'
        f'{"─" * LINE_WIDTH}</text>'
    )
    cur_y += 26

    profile_rows = [
        ("Role", fields["role"]),
        ("Uptime", uptime),
        ("Host", fields["host"]),
        ("Base", fields["base"]),
        ("Focus", fields["focus"]),
        ("Stack", fields["stack"]),
        ("Languages", fields["languages"]),
        ("Contact", fields["contact"]),
    ]

    for key, val in profile_rows:
        info_elements.append(dotted_line(info_x, cur_y, key, str(val), theme))
        cur_y += info_lh

    cur_y += 12
    section_title = "── GitHub Stats "
    section_line = section_title + "─" * max(0, LINE_WIDTH - len(section_title))
    info_elements.append(
        f'<text x="{info_x}" y="{cur_y}" fill="{theme["muted"]}" font-weight="600" '
        f'xml:space="preserve">{html.escape(section_line)}</text>'
    )
    cur_y += 24

    stat_rows = [
        ("Repos", format_number(stats["repos"])),
        ("Stars", format_number(stats["stars"])),
        ("Commits (1y)", format_number(stats["commits"])),
        ("Followers", format_number(stats["followers"])),
    ]
    for key, val in stat_rows:
        info_elements.append(
            dotted_line(info_x, cur_y, key, val, theme, value_color=theme["accent_alt"])
        )
        cur_y += info_lh

    # Terminal color swatches
    swatch_y = cur_y + 10
    swatches_svg = []
    for i, color in enumerate(theme["swatches"]):
        sx = info_x + i * 30
        swatches_svg.append(
            f'<rect x="{sx}" y="{swatch_y}" width="22" height="10" rx="2" fill="{color}"/>'
        )

    # Subtle timestamp footer
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d UTC")
    footer_svg = (
        f'<text x="{width - 28}" y="{height - 18}" text-anchor="end" '
        f'fill="{theme["muted"]}" font-size="11">Updated {updated}</text>'
    )

    font_stack = (
        "'Cascadia Code', 'Fira Code', 'JetBrains Mono', 'SFMono-Regular', "
        "Consolas, 'Liberation Mono', Menlo, monospace"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(config['username'])} GitHub profile card">
  <style>
    text {{
      font-family: {font_stack};
      font-size: 14px;
      font-variant-ligatures: none;
      font-feature-settings: "liga" 0, "calt" 0;
    }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="{theme["bg"]}" stroke="{theme["border"]}" stroke-width="1"/>
  <g id="ascii-portrait">
    {"".join(ascii_elements)}
  </g>
  <g id="profile-info">
    {"".join(info_elements)}
  </g>
  <g id="color-swatches">
    {"".join(swatches_svg)}
  </g>
  {footer_svg}
</svg>
"""


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("Missing GITHUB_TOKEN environment variable.")

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    username = config["username"]
    stats = fetch_github_stats(username, token)

    ascii_dark = (ROOT / "ascii_dark.txt").read_text(encoding="utf-8").splitlines()
    ascii_light = (ROOT / "ascii_light.txt").read_text(encoding="utf-8").splitlines()

    (ROOT / THEMES["dark"]["filename"]).write_text(
        build_svg(ascii_dark, config, stats, THEMES["dark"]), encoding="utf-8"
    )
    (ROOT / THEMES["light"]["filename"]).write_text(
        build_svg(ascii_light, config, stats, THEMES["light"]), encoding="utf-8"
    )
    print(f"Updated SVGs for {username}: {stats}")


if __name__ == "__main__":
    main()
