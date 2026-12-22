#!/usr/bin/env python3
"""Fetch GitHub contribution/repository data and render animated SVG profile cards.

Usage:
  GITHUB_TOKEN=... python scripts/render_profile_cards.py
  STATIC=1 python scripts/render_profile_cards.py   # render still cards from cache
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
USER = os.getenv("GITHUB_USERNAME", "SOUMYADEEPDEY1217")
NAME = "Soumyadeep Dey"

CYAN = "#00C2FF"
BG = "#07111F"
PANEL = "#0B1B2B"
CARD_BG = "#10263A"
WHITE = "#EAF6FF"
MUTED = "#8FAABD"
FONT = "'Fira Code','JetBrains Mono',monospace"

PROFILE = f"https://github.com/{USER}"
LINKEDIN = "https://www.linkedin.com/in/soumyadeepdey-/"
PORTFOLIO = "https://soumyadeepdey1217.github.io/portfolio/"

DATA = Path(os.getenv("CONTRIBUTIONS_JSON", ROOT / "data" / "contributions.json"))
OUT = Path(os.getenv("OUTPUT_DIR", ROOT / "cards"))
STATIC = os.getenv("STATIC", "").lower() in ("1", "true", "yes")

# (display_name, card_slug, fallback_desc, fallback_stack, repo_name_on_github)
REPOS: list[tuple[str, str, str, str, str]] = [
    (
        "TrailMind AI",
        "TrailMind-AI",
        "An AI companion that nudges people outdoors and helps them touch grass.",
        "React · Vite · FastAPI · PostgreSQL · AI",
        "TrailMind-AI",
    ),
    (
        "PitchCraft AI",
        "PitchCraft-AI",
        "An AI-powered workspace for shaping stronger startup pitches.",
        "React · FastAPI · LLMs · Database",
        "PitchCraft-AI",
    ),
    (
        "Stationery Store Management",
        "stationery-store-management-system",
        "A practical store-management system for campus workflows.",
        "HTML · CSS · JavaScript · Backend",
        "stationary-store-management-system",
    ),
    (
        "GhostNote AI",
        "GHOSTNOTE",
        "A Hacktoberfest build exploring the ghost-in-the-machine idea.",
        "AI · Web · Open Source",
        "GHOSTNOTE",
    ),
]

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def truncate(text: str, max_len: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def tx(
    x: float,
    y: float,
    s: Any,
    size: int = 14,
    color: str = WHITE,
    weight: int = 400,
    anchor: str = "start",
) -> str:
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-family="{FONT}" '
        f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{esc(s)}</text>'
    )


def svg(w: int, h: int, body: str, delay: float = 0.0, font64: str = "", title: str = "") -> str:
    motion = ""
    if not STATIC:
        motion = (
            f"<style>"
            f"@keyframes enter{{from{{opacity:0;transform:translateY(14px)}}to{{opacity:1;transform:translateY(0)}}}}"
            f".card{{animation:enter .75s cubic-bezier(.2,.8,.2,1) {delay:.2f}s backwards}}"
            f"@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}"
            f"</style>"
        )
    fontcss = (
        f'<style>@font-face{{font-family:"Fira Code";'
        f"src:url(data:font/woff2;base64,{font64}) format(\"woff2\");"
        f"font-weight:400 700}}</style>"
        if font64
        else ""
    )
    svg_title = esc(title or f"{NAME} GitHub profile card")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{svg_title}">\n'
        f"<title>{svg_title}</title>{fontcss}{motion}\n"
        f'<defs><linearGradient id="bg" x2="1" y2="1">'
        f'<stop stop-color="{BG}"/><stop offset="1" stop-color="#102B42"/></linearGradient>'
        f'<linearGradient id="cyan"><stop stop-color="{CYAN}"/>'
        f'<stop offset="1" stop-color="#8BE9FF"/></linearGradient>'
        f'<pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">'
        f'<path d="M28 0H0V28" fill="none" stroke="{CYAN}" stroke-opacity=".08"/></pattern></defs>\n'
        f'<rect width="100%" height="100%" rx="22" fill="url(#bg)"/>'
        f'<rect width="100%" height="100%" rx="22" fill="url(#grid)"/>\n'
        f'<rect x="18" y="18" width="{w - 36}" height="{h - 36}" rx="16" '
        f'fill="{PANEL}" fill-opacity=".82" stroke="{CYAN}" stroke-opacity=".25"/>'
        f"{body}</svg>\n"
    )


def github_graphql(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-svg-cards",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.load(resp)
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))
    return result["data"]


def fetch() -> dict[str, Any]:
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if not token:
        if DATA.exists():
            print(f"No GITHUB_TOKEN found; using cached {DATA}")
            return json.loads(DATA.read_text(encoding="utf-8"))
        raise RuntimeError("No contribution JSON found. Run with GITHUB_TOKEN to fetch it.")

    query = """
    query($login:String!) {
      user(login:$login) {
        followers { totalCount }
        repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100, orderBy: {field: STARGAZERS, direction: DESC}) {
          totalCount
          nodes {
            name
            description
            stargazerCount
            forkCount
            url
            primaryLanguage { name }
            languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                weekday
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    try:
        data_root = github_graphql(query, {"login": USER}, token)
    except (urllib.error.URLError, RuntimeError, TimeoutError) as exc:
        if DATA.exists():
            print(f"Warning: GitHub API fetch failed ({exc}); falling back to cached {DATA}", file=sys.stderr)
            return json.loads(DATA.read_text(encoding="utf-8"))
        raise

    user = data_root.get("user")
    if not user:
        raise RuntimeError(f"GitHub user '{USER}' not found")

    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for week in cal["weeks"] for d in week["contributionDays"]]

    repo_nodes = user["repositories"]["nodes"] or []
    total_stars = sum(int(r.get("stargazerCount") or 0) for r in repo_nodes)
    total_forks = sum(int(r.get("forkCount") or 0) for r in repo_nodes)

    lang_sizes: Counter[str] = Counter()
    repos_by_name: dict[str, dict[str, Any]] = {}
    for r in repo_nodes:
        repos_by_name[r["name"].lower()] = {
            "name": r["name"],
            "description": r.get("description") or "",
            "stars": int(r.get("stargazerCount") or 0),
            "forks": int(r.get("forkCount") or 0),
            "language": (r.get("primaryLanguage") or {}).get("name") or "",
            "url": r.get("url") or f"{PROFILE}/{r['name']}",
        }
        for edge in (r.get("languages") or {}).get("edges") or []:
            lang_name = (edge.get("node") or {}).get("name")
            if lang_name:
                lang_sizes[lang_name] += int(edge.get("size") or 0)

    data: dict[str, Any] = {
        "username": USER,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_contributions": int(cal["totalContributions"]),
        "profile": {
            "followers": int(user["followers"]["totalCount"]),
            "public_repos": int(user["repositories"]["totalCount"]),
            "total_stars": total_stars,
            "total_forks": total_forks,
        },
        "top_languages": [
            {"name": name, "bytes": size}
            for name, size in lang_sizes.most_common(6)
        ],
        "repos": repos_by_name,
        "days": days,
    }
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def compute_stats(data: dict[str, Any]) -> dict[str, Any]:
    days = sorted(data.get("days", []), key=lambda d: d["date"])
    month_totals: defaultdict[tuple[int, int], int] = defaultdict(int)
    weekdays: Counter[str] = Counter()
    active_dates: set[dt.date] = set()

    for d in days:
        date = dt.date.fromisoformat(d["date"])
        count = int(d.get("contributionCount", 0))
        month_totals[(date.year, date.month)] += count
        if count > 0:
            active_dates.add(date)
            weekdays[date.strftime("%A")] += count

    # Anchor streak calculation to the latest available date (capped at today UTC)
    # so both live runs and cached previews produce consistent results.
    today_utc = dt.datetime.now(dt.timezone.utc).date()
    latest_date = dt.date.fromisoformat(days[-1]["date"]) if days else today_utc
    anchor = min(today_utc, latest_date)

    if anchor in active_dates:
        cur = anchor
    else:
        cur = anchor - dt.timedelta(days=1)

    streak = 0
    while cur in active_dates:
        streak += 1
        cur -= dt.timedelta(days=1)

    longest = run = 0
    for d in days:
        if int(d.get("contributionCount", 0)) > 0:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 0

    # Last 12 distinct (year, month) buckets in chronological order.
    ordered_months = sorted(month_totals.keys())[-12:]
    monthly_series = [
        (dt.date(year, month, 1).strftime("%b").upper(), month_totals[(year, month)])
        for year, month in ordered_months
    ]

    total = int(data.get("total_contributions", sum(int(d.get("contributionCount", 0)) for d in days)))
    updated_raw = data.get("updated_at", "")
    try:
        updated_label = dt.datetime.fromisoformat(updated_raw.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    except ValueError:
        updated_label = anchor.isoformat()

    return {
        "days": days,
        "monthly_series": monthly_series,
        "active": len(active_dates),
        "streak": streak,
        "longest": longest,
        "busy": weekdays.most_common(1)[0][0] if weekdays else "—",
        "total": total,
        "updated_label": updated_label,
        "profile": data.get("profile") or {},
        "top_languages": data.get("top_languages") or [],
        "repos": data.get("repos") or {},
    }


def compute_level(day: dict[str, Any], non_zero_sorted: list[int]) -> int:
    count = int(day.get("contributionCount", 0))
    if count <= 0:
        return 0
    raw_level = day.get("contributionLevel")
    if isinstance(raw_level, str) and raw_level in LEVEL_MAP:
        return LEVEL_MAP[raw_level]
    # Quartile fallback so a single outlier day doesn't wash out the heatmap.
    if not non_zero_sorted:
        return 1
    n = len(non_zero_sorted)
    q1 = non_zero_sorted[int(n * 0.25)]
    q2 = non_zero_sorted[int(n * 0.50)]
    q3 = non_zero_sorted[int(n * 0.75)]
    if count <= q1:
        return 1
    if count <= q2:
        return 2
    if count <= q3:
        return 3
    return 4


def font_subset() -> str:
    d = OUT / "_font"
    d.mkdir(parents=True, exist_ok=True)
    src = d / "FiraCode-Regular.ttf"
    dst = d / "FiraCode-subset.woff2"
    if not src.exists():
        try:
            req = urllib.request.Request(
                "https://github.com/tonsky/FiraCode/raw/master/distr/ttf/FiraCode-Regular.ttf",
                headers={"User-Agent": "profile-svg-cards"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                src.write_bytes(resp.read())
        except Exception:
            return ""
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "fontTools.subset",
                str(src),
                f"--output-file={dst}",
                "--flavor=woff2",
                "--unicodes=U+0000-00FF,U+2000-206F,U+2190-21FF,U+2318",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return base64.b64encode(dst.read_bytes()).decode("ascii")
    except Exception:
        return ""


def render_stats(m: dict[str, Any], f: str) -> None:
    profile = m.get("profile") or {}
    items = [
        ("CONTRIBUTIONS", f'{m["total"]:,}'),
        ("PUBLIC REPOS", f'{int(profile.get("public_repos", 0)):,}'),
        ("TOTAL STARS", f'{int(profile.get("total_stars", 0)):,}'),
        ("FOLLOWERS", f'{int(profile.get("followers", 0)):,}'),
        ("CURRENT STREAK", f'{m["streak"]} {"day" if m["streak"] == 1 else "days"}'),
        ("LONGEST STREAK", f'{m["longest"]} {"day" if m["longest"] == 1 else "days"}'),
    ]
    b = '<g class="card">'
    b += tx(36, 48, "GITHUB STATS", 16, WHITE, 700)
    b += tx(454, 48, f'Updated {m["updated_label"]}', 9, MUTED, 400, "end")
    for i, (label, val) in enumerate(items):
        col = i % 2
        row = i // 2
        x = 36 + col * 218
        y = 68 + row * 48
        b += f'<rect x="{x}" y="{y}" width="202" height="38" rx="9" fill="{CARD_BG}" stroke="{CYAN}" stroke-opacity=".2"/>'
        b += tx(x + 12, y + 24, label, 8, MUTED, 600)
        b += tx(x + 190, y + 25, val, 13, CYAN, 700, "end")
    OUT.joinpath("stats.svg").write_text(
        svg(490, 224, b + "</g>", 0.25, f, f"{NAME} GitHub stats"),
        encoding="utf-8",
    )


def render_languages(m: dict[str, Any], f: str) -> None:
    langs = m.get("top_languages") or []
    palette = [CYAN, "#38BDF8", "#818CF8", "#2DD4BF", "#A78BFA", "#60A5FA"]
    total_bytes = sum(int(x.get("bytes", 0)) for x in langs) or 1

    b = '<g class="card">'
    b += tx(36, 48, "TOP LANGUAGES", 16, WHITE, 700)
    b += tx(454, 48, "By repository bytes", 9, MUTED, 400, "end")

    # Stacked horizontal bar
    bar_x, bar_y, bar_w, bar_h = 36, 70, 418, 12
    b += '<clipPath id="langbar"><rect x="36" y="70" width="418" height="12" rx="6"/></clipPath>'
    b += '<g clip-path="url(#langbar)">'
    b += f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" fill="#142638"/>'
    cursor = float(bar_x)
    for i, item in enumerate(langs[:6]):
        frac = int(item.get("bytes", 0)) / total_bytes
        seg_w = max(3.0, bar_w * frac)
        b += f'<rect x="{cursor:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{palette[i % len(palette)]}"/>'
        cursor += seg_w
    b += "</g>"

    # 2-column legend
    for i, item in enumerate(langs[:6]):
        col = i % 2
        row = i // 2
        x = 36 + col * 218
        y = 112 + row * 34
        pct = int(item.get("bytes", 0)) / total_bytes * 100
        name = truncate(str(item.get("name", "Other")), 16)
        color = palette[i % len(palette)]
        b += f'<circle cx="{x + 6}" cy="{y - 4}" r="5" fill="{color}"/>'
        b += tx(x + 19, y, name, 11, WHITE, 500)
        b += tx(x + 200, y, f"{pct:.1f}%", 10, MUTED, 500, "end")

    if not langs:
        b += tx(245, 130, "Waiting for GitHub language data…", 11, MUTED, 400, "middle")

    OUT.joinpath("languages.svg").write_text(
        svg(490, 224, b + "</g>", 0.35, f, f"{NAME} top languages"),
        encoding="utf-8",
    )


def render_hero(m: dict[str, Any], f: str) -> None:
    profile = m.get("profile") or {}
    meta_parts = ["AI / ML", "Full Stack", "Game Development", "Cybersecurity"]
    if profile:
        meta_line = (
            f"{profile.get('public_repos', 0)} repos  ·  "
            f"{profile.get('followers', 0)} followers  ·  "
            f"{profile.get('total_stars', 0)} stars  ·  "
            f"{m['total']:,} contributions"
        )
    else:
        meta_line = "  ·  ".join(meta_parts)

    b = '<g class="card"><rect x="42" y="42" width="7" height="174" rx="3" fill="url(#cyan)"/>'
    b += tx(76, 105, NAME, 38, WHITE, 700)
    b += tx(78, 145, "Building intelligent products with thoughtful engineering.", 16, CYAN, 500)
    b += tx(78, 178, meta_line, 12, MUTED)
    b += (
        f'<a xlink:href="{PROFILE}">'
        f'<rect x="78" y="196" width="146" height="30" rx="15" fill="{CYAN}" fill-opacity=".14" stroke="{CYAN}"/>'
        f'{tx(151, 215, "GITHUB PROFILE", 10, CYAN, 600, "middle")}</a>'
    )
    portrait = os.getenv("PORTRAIT_URL", "")
    if portrait.startswith("https://"):
        b += (
            f'<clipPath id="pc"><circle cx="866" cy="130" r="75"/></clipPath>'
            f'<image xlink:href="{esc(portrait)}" x="791" y="55" width="150" height="150" '
            f'preserveAspectRatio="xMidYMid slice" clip-path="url(#pc)"/>'
            f'<circle cx="866" cy="130" r="77" fill="none" stroke="{CYAN}" stroke-width="2"/>'
        )
    else:
        b += (
            f'<circle cx="866" cy="130" r="75" fill="{CARD_BG}" stroke="{CYAN}"/>'
            f'{tx(866, 128, "SD", 38, CYAN, 700, "middle")}'
            f'{tx(866, 152, "ENGINEER", 9, MUTED, 500, "middle")}'
        )
    OUT.joinpath("hero.svg").write_text(
        svg(1000, 260, b + "</g>", 0.0, f, f"{NAME} profile hero"),
        encoding="utf-8",
    )


def render_links(f: str) -> None:
    tiles = [
        ("github", "GITHUB", "Code · Open source", PROFILE, "⌘"),
        ("linkedin", "LINKEDIN", "Connect · Collaborate", LINKEDIN, "in"),
        ("portfolio", "PORTFOLIO", "Selected work · Projects", PORTFOLIO, "↗"),
    ]
    for i, (slug, title, sub, url, symbol) in enumerate(tiles):
        # Outer frame is (18,18,288,82) inside (324,118); keep inner card aligned with it.
        body = (
            f'<a xlink:href="{url}"><g class="card">'
            f'<rect x="26" y="26" width="272" height="66" rx="12" fill="{CARD_BG}" stroke="{CYAN}" stroke-opacity=".35"/>'
            f'<circle cx="60" cy="59" r="20" fill="{CYAN}" fill-opacity=".13" stroke="{CYAN}"/>'
            f'{tx(60, 65, symbol, 16, CYAN, 700, "middle")}'
            f'{tx(94, 54, title, 14, WHITE, 700)}'
            f'{tx(94, 74, sub, 10, MUTED)}'
            f"</g></a>"
        )
        OUT.joinpath(f"link-{slug}.svg").write_text(
            svg(324, 118, body, 0.15 + i * 0.12, f, f"{title} link card"),
            encoding="utf-8",
        )


def render_activity(m: dict[str, Any], f: str) -> None:
    b = '<g class="card">'
    b += tx(42, 58, "CONTRIBUTION PULSE", 18, WHITE, 700)
    b += tx(42, 80, "A rolling 12-month view of consistent building.", 11, MUTED)
    b += tx(954, 58, f'{m["total"]:,} total', 12, CYAN, 700, "end")
    b += tx(954, 78, f'Updated {m["updated_label"]}', 9, MUTED, 400, "end")

    metrics = [
        ("CURRENT STREAK", f'{m["streak"]} {"day" if m["streak"] == 1 else "days"}'),
        ("LONGEST STREAK", f'{m["longest"]} {"day" if m["longest"] == 1 else "days"}'),
        ("ACTIVE DAYS", str(m["active"])),
        ("BUSIEST DAY", m["busy"]),
    ]
    for i, (label, val) in enumerate(metrics):
        x = 42 + i * 230
        b += f'<rect x="{x}" y="98" width="210" height="66" rx="10" fill="{CARD_BG}" stroke="{CYAN}" stroke-opacity=".22"/>'
        b += tx(x + 14, 123, label, 9, MUTED, 600)
        b += tx(x + 14, 148, val, 18, CYAN, 700)

    series = m["monthly_series"]
    mx = max([v for _, v in series] or [1]) or 1
    bar_bottom = 282
    max_bar_h = 80
    step = 76
    start_x = 52
    for i, (mo, v) in enumerate(series):
        x = start_x + i * step
        h = 3 if v == 0 else max(6, int(max_bar_h * v / mx))
        fill_opacity = "0.28" if v == 0 else "1"
        b += f'<rect x="{x}" y="{bar_bottom - h}" width="48" height="{h}" rx="5" fill="url(#cyan)" fill-opacity="{fill_opacity}"/>'
        b += tx(x + 24, 302, mo, 8, MUTED, 500, "middle")
        b += tx(x + 24, bar_bottom - h - 7, str(v), 8, WHITE if v > 0 else MUTED, 500, "middle")

    OUT.joinpath("activity.svg").write_text(
        svg(1000, 330, b + "</g>", 0.35, f, f"{NAME} contribution pulse"),
        encoding="utf-8",
    )


def render_repo(
    repo: tuple[str, str, str, str, str],
    repo_cache: dict[str, dict[str, Any]],
    i: int,
    f: str,
) -> None:
    display_name, slug, fallback_desc, fallback_stack, gh_name = repo
    live = repo_cache.get(gh_name.lower())
    desc = truncate((live or {}).get("description") or fallback_desc, 78)
    url = (live or {}).get("url") or f"{PROFILE}/{gh_name}"

    if live:
        parts = []
        if live.get("language"):
            parts.append(live["language"])
        parts.append(f"★ {live.get('stars', 0)}")
        parts.append(f"⑂ {live.get('forks', 0)}")
        stack = "  ·  ".join(parts)
    else:
        stack = fallback_stack

    b = f'<g class="card"><rect x="42" y="42" width="5" height="106" rx="2" fill="{CYAN}"/>'
    b += tx(68, 74, display_name, 22, WHITE, 700)
    b += tx(68, 105, desc, 12, MUTED)
    b += tx(68, 132, stack, 10, CYAN, 500)
    b += (
        f'<a xlink:href="{esc(url)}">'
        f'<rect x="798" y="76" width="150" height="38" rx="19" fill="{CYAN}" fill-opacity=".13" stroke="{CYAN}"/>'
        f'{tx(873, 99, "VIEW REPOSITORY  ↗", 9, CYAN, 700, "middle")}</a></g>'
    )
    filename = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-")
    OUT.joinpath(f"repo-{filename}.svg").write_text(
        svg(1000, 190, b, 0.55 + i * 0.12, f, f"{display_name} repository card"),
        encoding="utf-8",
    )


def render_graph(m: dict[str, Any], f: str) -> None:
    colors = ["#142638", "#07506A", "#08799B", "#00A6D6", CYAN]
    raw_days = m["days"][-371:]
    non_zero_sorted = sorted(int(d.get("contributionCount", 0)) for d in raw_days if int(d.get("contributionCount", 0)) > 0)

    padded: list[dict[str, Any] | None] = []
    if raw_days:
        first_date = dt.date.fromisoformat(raw_days[0]["date"])
        # GitHub heatmap starts on Sunday (row 0); Python weekday() has Monday=0..Sunday=6.
        pad = (first_date.weekday() + 1) % 7
        padded = [None] * pad + raw_days

    cell = 11
    gap = 3
    pitch = cell + gap
    origin_x = 122
    origin_y = 84

    b = '<g class="card">'
    b += tx(42, 54, "CONTRIBUTION MAP", 16, WHITE, 700)
    b += tx(954, 54, f'{m["total"]:,} contributions in the last year', 10, CYAN, 600, "end")

    # Day-of-week labels on the left
    for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        b += tx(origin_x - 10, origin_y + row * pitch + 9, label, 8, MUTED, 400, "end")

    last_month = None
    last_label_x = -100
    num_cols = (len(padded) + 6) // 7
    for col in range(num_cols):
        col_x = origin_x + col * pitch
        if col_x + cell > 958:
            break
        # Month label at the first day of a month appearing in this column
        for row in range(7):
            idx = col * 7 + row
            if idx >= len(padded) or padded[idx] is None:
                continue
            d = padded[idx]
            assert d is not None
            date = dt.date.fromisoformat(d["date"])
            if date.month != last_month and col_x - last_label_x >= 36:
                b += tx(col_x, origin_y - 10, date.strftime("%b"), 8, MUTED, 500)
                last_month = date.month
                last_label_x = col_x
            break

        for row in range(7):
            idx = col * 7 + row
            if idx >= len(padded):
                break
            d = padded[idx]
            if d is None:
                continue
            level = compute_level(d, non_zero_sorted)
            count = int(d.get("contributionCount", 0))
            tip = f'{d["date"]}: {count} {"contribution" if count == 1 else "contributions"}'
            y = origin_y + row * pitch
            b += f'<rect x="{col_x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{colors[level]}"><title>{esc(tip)}</title></rect>'

    # Legend cleanly positioned BELOW the 7-row grid (grid ends at y=84 + 6*14 + 11 = 179).
    legend_y = 196
    b += tx(origin_x, legend_y + 9, "Less", 8, MUTED)
    for i, c in enumerate(colors):
        b += f'<rect x="{origin_x + 30 + i * 15}" y="{legend_y}" width="10" height="10" rx="2" fill="{c}"/>'
    b += tx(origin_x + 30 + len(colors) * 15 + 4, legend_y + 9, "More", 8, MUTED)
    b += tx(954, legend_y + 9, f'Updated {m["updated_label"]}', 8, MUTED, 400, "end")

    OUT.joinpath("contributions.svg").write_text(
        svg(1000, 224, b + "</g>", 0.75, f, f"{NAME} contribution map"),
        encoding="utf-8",
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = fetch()
    m = compute_stats(data)
    f = "" if os.getenv("SKIP_FONT", "").lower() in ("1", "true", "yes") else font_subset()

    render_hero(m, f)
    render_links(f)
    render_stats(m, f)
    render_languages(m, f)
    render_activity(m, f)
    for i, r in enumerate(REPOS):
        render_repo(r, m["repos"], i, f)
    render_graph(m, f)

    print(
        f"Rendered {OUT}; contributions={m['total']}; "
        f"streak={m['streak']}; longest={m['longest']}; "
        f"active={m['active']}; busy={m['busy']}; STATIC={int(STATIC)}"
    )


if __name__ == "__main__":
    main()
