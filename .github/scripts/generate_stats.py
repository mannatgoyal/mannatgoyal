"""Generate Strawberry-Espresso Café GitHub stats & top languages SVGs.

Uses only the Python standard library. Prefers GitHub GraphQL API when
GITHUB_TOKEN is set (as in GitHub Actions) for accurate contribution counts,
and falls back to the public REST API when unauthenticated.
"""

from __future__ import annotations

import html
import json
import os
import pathlib
import urllib.request

USERNAME = os.environ.get("GITHUB_USER", "mannatgoyal")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_DIR = pathlib.Path(os.environ.get("OUT_DIR", "dist"))

# Strawberry-Espresso Café palette
BG = "#2b2123"
BORDER = "#4a3539"
TITLE = "#ff9ebb"
TEXT = "#f7e6df"
MUTED = "#c7afb2"
GOLD = "#f5c16c"
ROSE = "#d3869b"
BAR_COLORS = ["#ff9ebb", "#f5c16c", "#d3869b", "#e88b5a", "#b8bb26", "#e86f8c"]


def _request(url: str, data: dict | None = None) -> dict | list:
    headers = {
        "User-Agent": f"{USERNAME}-profile-stats",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    body = json.dumps(data).encode("utf-8") if data is not None else None
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_stats_graphql() -> tuple[dict, list[tuple[str, int]]]:
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        repositories(ownerAffiliations: OWNER, isFork: false, first: 100, privacy: PUBLIC) {
          totalCount
          nodes {
            stargazerCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          totalIssueContributions
          contributionCalendar { totalContributions }
        }
      }
    }
    """
    payload = _request("https://api.github.com/graphql", {"query": query, "variables": {"login": USERNAME}})
    if "errors" in payload or not payload.get("data", {}).get("user"):
        raise RuntimeError(f"GraphQL error: {payload.get('errors')}")

    user = payload["data"]["user"]
    repos = user["repositories"]
    stars = sum(node["stargazerCount"] for node in repos["nodes"])
    cc = user["contributionsCollection"]

    lang_totals: dict[str, int] = {}
    for node in repos["nodes"]:
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_totals[name] = lang_totals.get(name, 0) + edge["size"]

    stats = {
        "stars": stars,
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "repos": repos["totalCount"],
        "followers": user["followers"]["totalCount"],
    }
    top_langs = sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)[:6]
    return stats, top_langs


def fetch_stats_rest() -> tuple[dict, list[tuple[str, int]]]:
    user = _request(f"https://api.github.com/users/{USERNAME}")
    repos = _request(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner")
    own_repos = [r for r in repos if not r.get("fork")]
    stars = sum(r.get("stargazers_count", 0) for r in own_repos)

    lang_totals: dict[str, int] = {}
    for repo in own_repos[:30]:
        try:
            langs = _request(repo["languages_url"])
            for name, size in langs.items():
                lang_totals[name] = lang_totals.get(name, 0) + size
        except Exception:
            continue

    stats = {
        "stars": stars,
        "contributions": None,
        "prs": None,
        "issues": None,
        "repos": user.get("public_repos", len(own_repos)),
        "followers": user.get("followers", 0),
    }
    top_langs = sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)[:6]
    return stats, top_langs


def fmt_num(value: int | None) -> str:
    if value is None:
        return "—"
    if value >= 1000:
        return f"{value / 1000:.1f}k"
    return str(value)


def render_stats_svg(stats: dict) -> str:
    # Two clean rows or single crisp list with small icons
    rows = [
        ("Total Stars", fmt_num(stats["stars"]), "M8 1.5l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.2 4.2 13.3l.7-4.3-3.1-3 4.3-.6z"),
        ("Contributions (yr)", fmt_num(stats["contributions"]), "M8 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zm0 3v3.8l2.6 1.5"),
        ("Pull Requests", fmt_num(stats["prs"]), "M4.5 3.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm0 6a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm7-3a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zM4.5 6.5v3m7-3V4.5a1 1 0 0 0-1-1h-2"),
        ("Public Repos", fmt_num(stats["repos"]), "M2.5 3A1.5 1.5 0 0 1 4 1.5h8A1.5 1.5 0 0 1 13.5 3v10a1.5 1.5 0 0 1-1.5 1.5H4A1.5 1.5 0 0 1 2.5 13V3zm2.5 1h6M5 7h6M5 10h4"),
        ("Followers", fmt_num(stats["followers"]), "M8 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zm-5 6a5 5 0 0 1 10 0"),
    ]

    row_svg = []
    for i, (label, val, icon_path) in enumerate(rows):
        y = 56 + i * 24
        row_svg.append(
            f'<g transform="translate(24, {y})">'
            f'<svg width="14" height="14" viewBox="0 0 16 16" y="-11" fill="none" stroke="{GOLD}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="{icon_path}"/>'
            f'</svg>'
            f'<text x="24" y="0" class="lbl">{html.escape(label)}</text>'
            f'<text x="316" y="0" text-anchor="end" class="val">{html.escape(val)}</text>'
            f'</g>'
        )

    # Sparkle in top right
    sparkle = '<path d="M332 22 L333.5 26 L337.5 27.5 L333.5 29 L332 33 L330.5 29 L326.5 27.5 L330.5 26 Z" fill="#f5c16c" opacity="0.85"/>'

    return f'''<svg width="364" height="176" viewBox="0 0 364 176" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    .title {{ font-family: Georgia, 'Times New Roman', serif; font-style: italic; font-size: 16px; fill: {TITLE}; letter-spacing: 0.6px; }}
    .lbl {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 12.5px; fill: {TEXT}; font-weight: 500; }}
    .val {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 12.5px; fill: {GOLD}; font-weight: 700; }}
  </style>
  <rect x="0.75" y="0.75" width="362.5" height="174.5" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="1.2"/>
  <text x="24" y="31" class="title">{html.escape(USERNAME)}&#39;s stats</text>
  {sparkle}
  {"".join(row_svg)}
</svg>
'''


def render_langs_svg(top_langs: list[tuple[str, int]]) -> str:
    total = sum(size for _, size in top_langs) or 1
    bar_w = 296
    bar_x = 24
    bar_y = 48

    # Rounded clipped progress bar
    rects = []
    cx = bar_x
    for idx, (name, size) in enumerate(top_langs):
        w = (size / total) * bar_w
        if idx == len(top_langs) - 1:
            w = (bar_x + bar_w) - cx
        color = BAR_COLORS[idx % len(BAR_COLORS)]
        rects.append(f'<rect x="{cx:.2f}" y="{bar_y}" width="{max(w, 0):.2f}" height="10" fill="{color}"/>')
        cx += w

    # Two-column legend (3 rows x 2 cols)
    legend = []
    for idx, (name, size) in enumerate(top_langs):
        pct = (size / total) * 100
        col = idx % 2
        row = idx // 2
        lx = 24 + col * 154
        ly = 86 + row * 28
        color = BAR_COLORS[idx % len(BAR_COLORS)]
        short = "Jupyter" if name == "Jupyter Notebook" else (name if len(name) <= 13 else name[:12] + "…")
        legend.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}"/>'
            f'<text x="{lx + 15}" y="{ly}" class="lbl">{html.escape(short)}</text>'
            f'<text x="{lx + 138}" y="{ly}" text-anchor="end" class="pct">{pct:.1f}%</text>'
        )

    if not top_langs:
        legend.append(f'<text x="24" y="96" class="lbl">No language data yet</text>')

    sparkle = '<path d="M312 22 L313.5 26 L317.5 27.5 L313.5 29 L312 33 L310.5 29 L306.5 27.5 L310.5 26 Z" fill="#d3869b" opacity="0.85"/>'

    return f'''<svg width="344" height="176" viewBox="0 0 344 176" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <clipPath id="barClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5"/>
    </clipPath>
  </defs>
  <style>
    .title {{ font-family: Georgia, 'Times New Roman', serif; font-style: italic; font-size: 16px; fill: {TITLE}; letter-spacing: 0.6px; }}
    .lbl {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 12px; fill: {TEXT}; font-weight: 500; }}
    .pct {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 11px; fill: {MUTED}; }}
  </style>
  <rect x="0.75" y="0.75" width="342.5" height="174.5" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="1.2"/>
  <text x="24" y="31" class="title">top languages</text>
  {sparkle}
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5" fill="#3b2d30"/>
  <g clip-path="url(#barClip)">
    {"".join(rects)}
  </g>
  {"".join(legend)}
</svg>
'''


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if TOKEN:
        try:
            stats, top_langs = fetch_stats_graphql()
        except Exception as exc:
            print(f"GraphQL failed ({exc}); falling back to REST API.")
            stats, top_langs = fetch_stats_rest()
    else:
        stats, top_langs = fetch_stats_rest()

    (OUT_DIR / "stats.svg").write_text(render_stats_svg(stats), encoding="utf-8")
    (OUT_DIR / "top-langs.svg").write_text(render_langs_svg(top_langs), encoding="utf-8")
    print(f"Generated stats.svg & top-langs.svg in {OUT_DIR}: {stats}, {len(top_langs)} langs")


if __name__ == "__main__":
    main()
