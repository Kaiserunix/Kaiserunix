#!/usr/bin/env python3
"""
Self-hosted GitHub Telemetry SVG Generator ("Borderless Chrono-Valve x Symbolic Blueprint").

Composites slender Gothic horological crystal Nixie tubes (Dark Obsidian & White-Gold
editions) and matching blueprint panel textures with real-time GitHub API metrics,
flowing electric conduits, and seamless edge feathering into standalone Light & Dark SVGs.

Pure Python 3 standard library — zero external dependencies.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = os.getenv("GITHUB_USERNAME", "Kaiserunix")
ORGS = [o.strip() for o in os.getenv("GITHUB_ORGS", "ketherworks").split(",") if o.strip()]
ORG_DISPLAY = os.getenv("GITHUB_ORG_DISPLAY", "ctxworks")
TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
FIXED_DIVERGENCE = os.getenv("FIXED_DIVERGENCE", "").strip()  # e.g. "1.048596" to lock on Steins Gate line

WIDTH = 1200
HEIGHT = 400

LANG_COLORS = {
    "TypeScript": "#2B7A9E",
    "Python": "#C97A16",
    "JavaScript": "#B89352",
    "HTML": "#A85852",
    "CSS": "#6D7C99",
    "Go": "#2F8F83",
    "Rust": "#B5543E",
    "Shell": "#7A8699",
    "C++": "#4B7EA8",
}


def api_request(url: str, payload: dict[str, Any] | None = None) -> Any:
    headers = {
        "User-Agent": "Kaiserunix-Profile-Telemetry/3.0",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_graphql_contributions(username: str) -> dict[str, int] | None:
    if not TOKEN:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          contributionCalendar {
            totalContributions
          }
        }
        pullRequests(states: MERGED) {
          totalCount
        }
      }
    }
    """
    try:
        res = api_request("https://api.github.com/graphql", {"query": query, "variables": {"login": username}})
        user = res.get("data", {}).get("user")
        if not user:
            return None
        cc = user["contributionsCollection"]
        return {
            "contributions": int(cc["contributionCalendar"]["totalContributions"]),
            "merged_prs": int(user["pullRequests"]["totalCount"]),
        }
    except Exception:
        return None


def fetch_public_year_contributions(username: str) -> int | None:
    try:
        req = urllib.request.Request(
            f"https://github.com/users/{username}/contributions",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", "ignore")
        m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
        return int(m.group(1).replace(",", "")) if m else None
    except Exception:
        return None


def fetch_github_telemetry() -> dict[str, Any]:
    user = api_request(f"https://api.github.com/users/{USERNAME}")
    user_repos = api_request(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner")

    org_repos: list[dict[str, Any]] = []
    for org in ORGS:
        try:
            repos = api_request(f"https://api.github.com/orgs/{org}/repos?per_page=100")
            if isinstance(repos, list):
                org_repos.extend(repos)
        except Exception:
            pass

    seen: set[str] = set()
    original_repos: list[dict[str, Any]] = []
    for repo in [*user_repos, *org_repos]:
        full_name = repo.get("full_name", "")
        if not full_name or full_name in seen:
            continue
        seen.add(full_name)
        if repo.get("fork"):
            continue
        original_repos.append(repo)

    total_stars = sum(int(r.get("stargazers_count", 0)) for r in original_repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in original_repos)

    lang_bytes: dict[str, int] = {}
    for repo in original_repos:
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        try:
            langs = api_request(lang_url)
            for k, v in langs.items():
                lang_bytes[k] = lang_bytes.get(k, 0) + int(v)
        except Exception:
            primary = repo.get("language")
            if primary:
                lang_bytes[primary] = lang_bytes.get(primary, 0) + 10000

    if not lang_bytes:
        for repo in original_repos:
            primary = repo.get("language")
            if primary:
                lang_bytes[primary] = lang_bytes.get(primary, 0) + 1

    total_bytes = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)
    top_langs: list[tuple[str, float, str]] = []
    other_pct = 0.0
    for idx, (lang, val) in enumerate(sorted_langs):
        pct = (val / total_bytes) * 100.0
        if idx < 4 and pct >= 1.0:
            top_langs.append((lang, pct, LANG_COLORS.get(lang, "#7A8699")))
        else:
            other_pct += pct
    if other_pct >= 0.5:
        top_langs.append(("Other", other_pct, "#64748B"))

    pct_sum = sum(x[1] for x in top_langs) or 100.0
    top_langs = [(name, pct * 100.0 / pct_sum, color) for name, pct, color in top_langs]

    gql = fetch_graphql_contributions(USERNAME)
    if gql:
        contributions = gql["contributions"]
        merged_prs = gql["merged_prs"]
        contrib_label = "YEAR CONTRIBUTIONS"
        contrib_sub = f"{merged_prs} merged PRs" if merged_prs else "Last 12 months"
    else:
        pub_year = fetch_public_year_contributions(USERNAME)
        if pub_year is not None:
            contributions = pub_year
            contrib_label = "YEAR CONTRIBUTIONS"
            contrib_sub = "Last 12 months"
        else:
            contrib_est = 0
            try:
                events = api_request(f"https://api.github.com/users/{USERNAME}/events/public?per_page=100")
                for ev in events:
                    if ev.get("type") == "PushEvent":
                        contrib_est += max(1, len(ev.get("payload", {}).get("commits", [])))
                    elif ev.get("type") in {"PullRequestEvent", "IssuesEvent", "CreateEvent"}:
                        contrib_est += 1
            except Exception:
                pass
            contributions = max(contrib_est, len(original_repos) * 8)
            contrib_label = "RECENT SIGNALS"
            contrib_sub = "GraphQL synced in Actions"

    mcp_count = sum(
        1
        for r in original_repos
        if "mcp" in (r.get("name", "").lower() + " " + " ".join(r.get("topics") or []).lower())
    )

    if FIXED_DIVERGENCE:
        divergence = FIXED_DIVERGENCE
    else:
        delta_micro = (total_stars * 37 + len(original_repos) * 101 + contributions * 3) % 9000
        divergence = f"1.{(48596 + delta_micro) % 1000000:06d}"

    return {
        "username": USERNAME,
        "org_display": ORG_DISPLAY,
        "original_repos": len(original_repos),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "followers": int(user.get("followers", 0)),
        "contributions": contributions,
        "contrib_label": contrib_label,
        "contrib_sub": contrib_sub,
        "mcp_count": mcp_count,
        "top_langs": top_langs,
        "divergence": divergence,
        "synced_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d UTC"),
    }


def fmt(n: float) -> str:
    return f"{n:.2f}".rstrip("0").rstrip(".")


def load_b64_jpg(path: Path) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


# Authentic hand-bent single-wire Nixie cathode filament geometry (box: x in [-13, 13], y in [-31, 31])
NIXIE_WIRE_PATHS: dict[str, str] = {
    "0": "M 0 -30 C 11 -30 13 -16 13 0 C 13 16 11 30 0 30 C -11 30 -13 16 -13 0 C -13 -16 -11 -30 0 -30 Z",
    "1": "M -6 -21 L 1 -30 L 1 30 M -7 30 L 8 30",
    "2": "M -11 -18 C -11 -27 -5 -30 1 -30 C 9 -30 12 -24 12 -16 C 12 -6 4 1 -12 30 L 13 30",
    "3": "M -11 -29 L 11 -29 L -2 -4 C 8 -4 13 3 13 13 C 13 24 7 30 -1 30 C -8 30 -12 26 -13 20",
    "4": "M 6 30 L 6 -30 L -13 10 L 13 10",
    "5": "M 11 -29 L -9 -29 L -11 -4 C -7 -8 -3 -9 2 -9 C 9 -9 13 -2 13 11 C 13 24 7 30 -1 30 C -8 30 -12 26 -13 20",
    "6": "M 9 -29 C -5 -26 -13 -12 -13 8 C -13 23 -7 30 1 30 C 9 30 13 23 13 12 C 13 1 8 -5 0 -5 C -7 -5 -12 0 -13 8",
    "7": "M -12 -29 L 12 -29 C 5 -10 -1 9 -4 30",
    "8": "M 0 -30 C 8 -30 11 -24 11 -17 C 11 -9 6 -4 0 -3 C -7 -4 -11 -9 -11 -17 C -11 -24 -8 -30 0 -30 Z M 0 -3 C 9 -2 13 5 13 14 C 13 24 8 30 0 30 C -8 30 -13 24 -13 14 C -13 5 -9 -2 0 -3 Z",
    "9": "M -9 29 C 5 26 13 12 13 -8 C 13 -23 7 -30 -1 -30 C -9 -30 -13 -23 -13 -12 C -13 -1 -8 5 0 5 C 7 5 12 0 13 -8",
}


def build_nixie_array(value: str, start_x: float, top_y: float, is_dark: bool) -> str:
    """Place 8 borderless Gothic crystal tubes with authentic bent single-wire Nixie filaments & unstable voltage."""
    tube_w = 62.0
    tube_h = 190.0
    gap = 4.0
    parts: list[str] = []

    blend_cls = "tube-blend-dark" if is_dark else "tube-blend-light"
    pin_dot_color = "#FFD080" if is_dark else "#D98A1C"
    dot_outer = "#FF7B1A" if is_dark else "#E08B19"
    dot_core = "#FFF7E2" if is_dark else "#8C4200"

    # Stacked unlit background wire digits & crosstalk transient ghost digits
    ghost_digits = ["8", "", "3", "6", "8", "2", "0", "9"]
    flicker_classes = ["volt-a", "volt-dot", "volt-b", "volt-glitch", "volt-c", "volt-a", "volt-d", "volt-glitch2"]
    # Slight physical depth/hand-bent offsets & subtle tube-to-tube brightness variance
    micro_offsets = [(-0.4, 0.0, 1.0), (0.0, 0.0, 0.96), (0.5, -0.8, 0.94), (-0.7, 0.6, 0.88), (0.3, -0.4, 1.0), (0.5, 0.5, 0.95), (-0.4, -0.6, 0.92), (0.6, 0.4, 0.84)]

    centers: list[float] = []
    for idx, ch in enumerate(value):
        x = start_x + idx * (tube_w + gap)
        cx = x + tube_w / 2.0
        centers.append(cx)
        mesh_cy = top_y + 78.0
        dx, dy, base_op = micro_offsets[idx % len(micro_offsets)]
        wx = cx + dx
        wy = mesh_cy + dy
        f_cls = flicker_classes[idx % len(flicker_classes)]
        ghost_ch = ghost_digits[idx % len(ghost_digits)]

        if ch == ".":
            lit = (
                f'<g class="{f_cls}">'
                f'<ellipse cx="{fmt(cx)}" cy="{fmt(top_y + 104)}" rx="15" ry="15" fill="url(#plasma-halo)" opacity="{"0.78" if is_dark else "0.52"}"/>'
                f'<circle cx="{fmt(cx)}" cy="{fmt(top_y + 104)}" r="5.2" fill="{dot_outer}" filter="url(#plasma-arc)"/>'
                f'<circle cx="{fmt(cx)}" cy="{fmt(top_y + 104)}" r="2.2" fill="{dot_core}"/>'
                f'</g>'
            )
        else:
            d_path = NIXIE_WIRE_PATHS.get(ch, NIXIE_WIRE_PATHS["0"])
            g_path = NIXIE_WIRE_PATHS.get(ghost_ch, NIXIE_WIRE_PATHS["8"])
            # Crosstalk ghost: briefly flashes another cathode wire on unstable tubes (#4 and #8)
            crosstalk_svg = ""
            if idx in (3, 7):
                ct_cls = "crosstalk-a" if idx == 3 else "crosstalk-b"
                crosstalk_svg = (
                    f'<path d="{g_path}" transform="translate({fmt(wx - 1.4)} {fmt(wy + 0.8)})" '
                    f'class="wire-crosstalk {ct_cls}" filter="url(#nixie-tight)"/>'
                )

            ion_shift = "2.2" if idx in (3, 7) else "1.1"
            ion_op = "0.48" if idx in (3, 7) else "0.22"
            lit = (
                f'<g opacity="{fmt(base_op)}">'
                f'<g class="{f_cls}">'
                f'<ellipse cx="{fmt(cx)}" cy="{fmt(mesh_cy)}" rx="19" ry="42" fill="url(#plasma-halo)" opacity="{"0.74" if is_dark else "0.42"}"/>'
                # Stacked unlit wire cathodes behind active filament
                f'<path d="{g_path}" transform="translate({fmt(cx + 0.8)} {fmt(mesh_cy - 0.5)})" class="cathode-unlit"/>'
                # Transient unstable crosstalk ghost wire
                f'{crosstalk_svg}'
                # Slightly displaced ionized plasma afterimage (unstable voltage feel even in static frame)
                f'<path d="{d_path}" transform="translate({fmt(wx + float(ion_shift))} {fmt(wy - 0.9)})" class="ion-ghost" opacity="{ion_op}" filter="url(#plasma-arc)"/>'
                # Primary single-wire filament: plasma turbulence aura -> bright glow -> incandescent core
                f'<path d="{d_path}" transform="translate({fmt(wx)} {fmt(wy)})" class="wire-plasma" filter="url(#plasma-arc)"/>'
                f'<path d="{d_path}" transform="translate({fmt(wx)} {fmt(wy)})" class="wire-glow" filter="url(#nixie-tight)"/>'
                f'<path d="{d_path}" transform="translate({fmt(wx)} {fmt(wy)})" class="wire-core"/>'
                f'</g></g>'
            )

        pin_y = top_y + tube_h - 3.0
        parts.append(
            f'    <g>\n'
            f'      <use href="#chrono-tube" x="{fmt(x)}" y="{fmt(top_y)}" class="{blend_cls}"/>\n'
            f'      {lit}\n'
            f'      <circle cx="{fmt(cx)}" cy="{fmt(pin_y)}" r="2.0" fill="{pin_dot_color}" opacity="0.82"/>\n'
            f'    </g>'
        )

    rail_y = top_y + tube_h - 3.0
    x_first = centers[0] - 20.0
    x_last = centers[-1] + 20.0

    if is_dark:
        rail_base = "rgba(229,164,77,0.32)"
        rail_pulse = "#FFD27D"
        rail_node = "#E5A44D"
        spark_col = "#FFE8B8"
    else:
        rail_base = "rgba(184, 134, 43, 0.36)"
        rail_pulse = "#D98A1C"
        rail_node = "#B88428"
        spark_col = "#D97706"

    arc_y = top_y + 114.0
    micro_sparks = (
        f'<path d="M {fmt(centers[3] - 6)} {fmt(arc_y)} L {fmt(centers[3] - 2)} {fmt(arc_y - 11)} L {fmt(centers[3] + 4)} {fmt(arc_y - 6)} L {fmt(centers[3] + 8)} {fmt(arc_y - 19)}" '
        f'fill="none" stroke="{spark_col}" stroke-width="0.9" class="spark-a" filter="url(#nixie-tight)"/>'
        f'<path d="M {fmt(centers[7] + 5)} {fmt(arc_y + 2)} L {fmt(centers[7] + 1)} {fmt(arc_y - 10)} L {fmt(centers[7] - 5)} {fmt(arc_y - 5)} L {fmt(centers[7] - 8)} {fmt(arc_y - 18)}" '
        f'fill="none" stroke="{spark_col}" stroke-width="0.9" class="spark-b" filter="url(#nixie-tight)"/>'
    )

    conduit_overlay = f'''    <g class="electric-layer">
      {micro_sparks}
      <line x1="{fmt(x_first)}" y1="{fmt(rail_y)}" x2="{fmt(x_last)}" y2="{fmt(rail_y)}" stroke="{rail_base}" stroke-width="1.1"/>
      <line x1="{fmt(x_first)}" y1="{fmt(rail_y)}" x2="{fmt(x_last)}" y2="{fmt(rail_y)}" stroke="{rail_pulse}" stroke-width="1.7" class="rail-pulse" filter="url(#nixie-tight)"/>
      <circle cx="{fmt(x_first)}" cy="{fmt(rail_y)}" r="2.6" fill="none" stroke="{rail_node}" stroke-width="1.05"/>
      <circle cx="{fmt(x_last)}" cy="{fmt(rail_y)}" r="2.6" fill="none" stroke="{rail_node}" stroke-width="1.05"/>
    </g>'''

    parts.append(conduit_overlay)
    return "\n".join(parts)


def render_telemetry_svg(data: dict[str, Any], theme: str, textures_dir: Path) -> str:
    is_dark = theme == "dark"
    panel_b64 = load_b64_jpg(textures_dir / f"panel-{theme}.jpg")
    tube_b64 = load_b64_jpg(textures_dir / f"nixie-tube-{theme}.jpg")

    if is_dark:
        page_bg = "#0D1117"
        hairline = "rgba(180, 198, 220, 0.16)"
        hairline_gold = "rgba(229, 164, 77, 0.42)"
        text_primary = "#F3EFE6"
        text_secondary = "#9BA9BC"
        text_muted = "#7A899E"
        title_gold = "#D4A359"
        accent_gold = "#E5A44D"
        bar_track = "rgba(148, 163, 184, 0.14)"
        scrim_color = "rgba(13, 17, 23, 0.68)"
        # Dark glowing filament
        f_bloom, f_mid, f_core, f_stroke = "#FF6A00", "#FFB042", "#FFF8E6", "#FFBC54"
        halo_0, halo_55 = "#FF7A18", "#FF4500"
    else:
        page_bg = "#FFFFFF"
        hairline = "rgba(180, 134, 48, 0.22)"
        hairline_gold = "rgba(186, 130, 38, 0.52)"
        text_primary = "#171410"
        text_secondary = "#5C5346"
        text_muted = "#857662"
        title_gold = "#A66E1C"
        accent_gold = "#C6831E"
        bar_track = "rgba(180, 134, 48, 0.13)"
        scrim_color = "rgba(255, 255, 255, 0.78)"
        # White-and-Gold glowing amber filament (rich molten gold core for crisp legibility on crystal white)
        f_bloom, f_mid, f_core, f_stroke = "#F59E0B", "#D97706", "#8C4200", "#F5A623"
        halo_0, halo_55 = "#F5B041", "#E68A00"

    # Right open Swiss drafting 2x2 grid (x=646..1110)
    rx = 646
    rw = 464
    mid_x = rx + rw / 2  # 878
    row1_y = 96
    row2_y = 186

    metrics = [
        (rx + 6, row1_y, "ORIGINAL REPOS", str(data["original_repos"]), f"@{data['username']} · {data['org_display']}"),
        (mid_x + 22, row1_y, "TOTAL STARS", str(data["total_stars"]), f"{data['total_forks']} forks · {data['followers']} followers"),
        (rx + 6, row2_y, data["contrib_label"], str(data["contributions"]), data["contrib_sub"]),
        (mid_x + 22, row2_y, "MCP ECOSYSTEM", str(data["mcp_count"]), "Model Context Protocol"),
    ]

    metric_svgs: list[str] = []
    for mx, my, label, val, sub in metrics:
        metric_svgs.append(
            f'    <g>\n'
            f'      <text x="{fmt(mx)}" y="{fmt(my + 12)}" class="m-label">{label}</text>\n'
            f'      <text x="{fmt(mx)}" y="{fmt(my + 52)}" class="m-val">{val}</text>\n'
            f'      <text x="{fmt(mx)}" y="{fmt(my + 70)}" class="m-sub">{sub}</text>\n'
            f'    </g>'
        )

    bar_x = rx + 6
    bar_y = 304
    bar_w = rw - 12
    bar_h = 6
    seg_svgs: list[str] = []
    leg_svgs: list[str] = []
    cur_x = float(bar_x)
    leg_x = float(bar_x)
    for idx, (lang, pct, color) in enumerate(data["top_langs"]):
        w = max(4.0, bar_w * (pct / 100.0))
        if idx == len(data["top_langs"]) - 1:
            w = max(2.0, (bar_x + bar_w) - cur_x)
        seg_svgs.append(
            f'<rect x="{fmt(cur_x)}" y="{bar_y}" width="{fmt(max(1.5, w - 2.0))}" height="{bar_h}" rx="1.5" fill="{color}"/>'
        )
        cur_x += w

        leg_svgs.append(
            f'<rect x="{fmt(leg_x)}" y="{bar_y + 21}" width="6" height="6" rx="1" fill="{color}"/>'
            f'<text x="{fmt(leg_x + 11)}" y="{bar_y + 27}" class="lang-txt">{lang} {pct:.1f}%</text>'
        )
        leg_x += max(74.0, len(f"{lang} {pct:.1f}%") * 5.8 + 16.0)

    caliper_ticks = "\n      ".join(
        f'<line x1="{fmt(bar_x + i * (bar_w / 24.0))}" y1="{bar_y + bar_h + 2}" '
        f'x2="{fmt(bar_x + i * (bar_w / 24.0))}" y2="{bar_y + bar_h + (7 if i % 6 == 0 else 4)}" '
        f'stroke="{text_muted}" stroke-width="0.65" opacity="0.55"/>'
        for i in range(25)
    )

    # 8 floating borderless tubes centered over x=68..592 (w=524 -> 8*62 + 7*4 = 524)
    nixie_array = build_nixie_array(data["divergence"], start_x=68.0, top_y=94.0, is_dark=is_dark)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" role="img" aria-label="Kaiserunix Live GitHub Telemetry">
  <defs>
    <image id="chrono-tube" href="{tube_b64}" width="62" height="190" preserveAspectRatio="xMidYMid meet"/>

    <radialGradient id="plasma-halo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{halo_0}" stop-opacity="0.60"/>
      <stop offset="55%" stop-color="{halo_55}" stop-opacity="0.20"/>
      <stop offset="100%" stop-color="{halo_55}" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="left-stage-soft" cx="50%" cy="50%" r="52%">
      <stop offset="0%" stop-color="{page_bg}" stop-opacity="0.72"/>
      <stop offset="72%" stop-color="{page_bg}" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="{page_bg}" stop-opacity="0"/>
    </radialGradient>

    <linearGradient id="right-scrim" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{scrim_color}"/>
      <stop offset="86%" stop-color="{scrim_color}"/>
      <stop offset="100%" stop-color="{page_bg}" stop-opacity="0"/>
    </linearGradient>

    <!-- Seamless edge feathering into native GitHub canvas (eliminates hard boxy border) -->
    <linearGradient id="fade-top" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{page_bg}" stop-opacity="1"/>
      <stop offset="100%" stop-color="{page_bg}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="fade-bottom" x1="0%" y1="100%" x2="0%" y2="0%">
      <stop offset="0%" stop-color="{page_bg}" stop-opacity="1"/>
      <stop offset="100%" stop-color="{page_bg}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="fade-left" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{page_bg}" stop-opacity="1"/>
      <stop offset="100%" stop-color="{page_bg}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="fade-right" x1="100%" y1="0%" x2="0%" y2="0%">
      <stop offset="0%" stop-color="{page_bg}" stop-opacity="1"/>
      <stop offset="100%" stop-color="{page_bg}" stop-opacity="0"/>
    </linearGradient>

    <!-- High-voltage plasma turbulence filter: gives digits an organic, unstable ionized-gas edge -->
    <filter id="plasma-arc" x="-60%" y="-60%" width="220%" height="220%">
      <feTurbulence type="fractalNoise" baseFrequency="0.09 0.24" numOctaves="2" seed="7" result="noise"/>
      <feDisplacementMap in="SourceGraphic" in2="noise" scale="3.4" xChannelSelector="R" yChannelSelector="G" result="jitter"/>
      <feGaussianBlur in="jitter" stdDeviation="3.4" result="outerGlow"/>
      <feGaussianBlur in="jitter" stdDeviation="1.0" result="midGlow"/>
      <feMerge>
        <feMergeNode in="outerGlow"/>
        <feMergeNode in="midGlow"/>
        <feMergeNode in="jitter"/>
      </feMerge>
    </filter>

    <filter id="nixie-tight" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="0.9" result="b"/>
      <feMerge>
        <feMergeNode in="b"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <style>
    .tube-blend-dark  {{ mix-blend-mode: screen; }}
    .tube-blend-light {{ mix-blend-mode: multiply; }}

    .hdr-meta {{
      font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
      font-size: 10.5px;
      letter-spacing: 1.7px;
      fill: {text_muted};
    }}
    .nixie-title {{
      font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
      font-size: 10.5px;
      letter-spacing: 1.8px;
      fill: {title_gold};
    }}
    .nixie-foot {{
      font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
      font-size: 9.5px;
      letter-spacing: 1.3px;
      fill: {text_muted};
    }}

    /* Authentic single-stroke hand-bent Nixie wire cathodes */
    .cathode-unlit {{
      fill: none;
      stroke: {"rgba(215, 175, 125, 0.16)" if is_dark else "rgba(165, 125, 65, 0.18)"};
      stroke-width: 1.0px;
      stroke-linecap: round;
      stroke-linejoin: round;
    }}
    .wire-crosstalk {{
      fill: none;
      stroke: {f_mid};
      stroke-width: 1.5px;
      stroke-linecap: round;
      stroke-linejoin: round;
      opacity: 0;
    }}
    .ion-ghost {{
      fill: none;
      stroke: {f_bloom};
      stroke-width: 2.2px;
      stroke-linecap: round;
      stroke-dasharray: 11 4 5 3;
    }}
    .wire-plasma {{
      fill: none;
      stroke: {f_bloom};
      stroke-width: {"6.4px" if is_dark else "5.4px"};
      stroke-linecap: round;
      stroke-linejoin: round;
      opacity: {"0.94" if is_dark else "0.58"};
    }}
    .wire-glow {{
      fill: none;
      stroke: {f_mid};
      stroke-width: {"3.2px" if is_dark else "3.1px"};
      stroke-linecap: round;
      stroke-linejoin: round;
    }}
    .wire-core {{
      fill: none;
      stroke: {f_core};
      stroke-width: {"1.35px" if is_dark else "1.65px"};
      stroke-linecap: round;
      stroke-linejoin: round;
    }}

    /* Non-periodic unstable high-voltage flicker and transient cathode crosstalk */
    .volt-a       {{ animation: voltFlickerA 2.9s steps(1, end) infinite; }}
    .volt-b       {{ animation: voltFlickerB 4.1s steps(1, end) infinite; }}
    .volt-c       {{ animation: voltFlickerC 3.5s steps(1, end) infinite; }}
    .volt-d       {{ animation: voltFlickerD 5.3s steps(1, end) infinite; }}
    .volt-dot     {{ animation: voltFlickerC 2.3s steps(1, end) infinite; }}
    .volt-glitch  {{ animation: voltDropout1 4.4s linear infinite; }}
    .volt-glitch2 {{ animation: voltDropout2 5.9s linear infinite; }}
    .crosstalk-a  {{ animation: crosstalkA 4.4s steps(1, end) infinite; }}
    .crosstalk-b  {{ animation: crosstalkB 5.9s steps(1, end) infinite; }}

    .rail-pulse {{
      stroke-dasharray: 66 500;
      animation: currentSweep 3.2s linear infinite;
    }}
    .spark-a {{ animation: sparkA 4.8s ease-in-out infinite; }}
    .spark-b {{ animation: sparkB 6.7s ease-in-out infinite; }}

    .m-label {{
      font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
      font-size: 10px;
      letter-spacing: 1.6px;
      fill: {text_muted};
    }}
    .m-val {{
      font-family: "Didot", "Bodoni MT", "Georgia", "Times New Roman", serif;
      font-size: 40px;
      font-weight: 600;
      fill: {text_primary};
    }}
    .m-sub {{
      font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
      font-size: 10.5px;
      fill: {text_secondary};
    }}
    .lang-txt {{
      font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
      font-size: 10px;
      fill: {text_secondary};
    }}

    @keyframes voltFlickerA {{
      0%, 100% {{ opacity: 1; }}
      18%      {{ opacity: 0.90; }}
      20%      {{ opacity: 1; }}
      61%      {{ opacity: 0.84; }}
      63%      {{ opacity: 0.97; }}
      65%      {{ opacity: 0.78; }}
      67%      {{ opacity: 1; }}
    }}
    @keyframes voltFlickerB {{
      0%, 100% {{ opacity: 0.98; }}
      33%      {{ opacity: 0.82; }}
      35%      {{ opacity: 1; }}
      82%      {{ opacity: 0.88; }}
      84%      {{ opacity: 0.74; }}
      86%      {{ opacity: 1; }}
    }}
    @keyframes voltFlickerC {{
      0%, 100% {{ opacity: 1; }}
      47%      {{ opacity: 0.86; }}
      49%      {{ opacity: 0.99; }}
      51%      {{ opacity: 0.80; }}
      53%      {{ opacity: 1; }}
    }}
    @keyframes voltFlickerD {{
      0%, 100% {{ opacity: 0.97; }}
      24%      {{ opacity: 0.76; }}
      26%      {{ opacity: 1; }}
      71%      {{ opacity: 0.89; }}
      73%      {{ opacity: 1; }}
    }}
    @keyframes voltDropout1 {{
      0%, 71%, 100% {{ opacity: 1; transform: translate(0px, 0px); }}
      72%           {{ opacity: 0.34; transform: translate(-0.8px, 0.4px); }}
      73.5%         {{ opacity: 0.96; transform: translate(0.7px, -0.3px); }}
      75%           {{ opacity: 0.46; transform: translate(-0.5px, 0px); }}
      76.5%         {{ opacity: 1; transform: translate(0px, 0px); }}
      78%           {{ opacity: 0.78; transform: translate(0.4px, 0.2px); }}
      79.5%         {{ opacity: 1; transform: translate(0px, 0px); }}
    }}
    @keyframes voltDropout2 {{
      0%, 34%, 100% {{ opacity: 1; transform: translate(0px, 0px); }}
      35%           {{ opacity: 0.40; transform: translate(0.8px, -0.4px); }}
      36.5%         {{ opacity: 1; transform: translate(-0.6px, 0.3px); }}
      38%           {{ opacity: 0.52; transform: translate(0.4px, 0px); }}
      40%           {{ opacity: 1; transform: translate(0px, 0px); }}
    }}
    @keyframes currentSweep {{
      from {{ stroke-dashoffset: 566; }}
      to   {{ stroke-dashoffset: 0; }}
    }}
    @keyframes sparkA {{
      0%, 70%, 100% {{ opacity: 0; }}
      72%           {{ opacity: 0.95; }}
      75%           {{ opacity: 0.25; }}
      77%           {{ opacity: 0.90; }}
      80%           {{ opacity: 0; }}
    }}
    @keyframes sparkB {{
      0%, 33%, 100% {{ opacity: 0; }}
      35%           {{ opacity: 0.95; }}
      37.5%         {{ opacity: 0.30; }}
      39%           {{ opacity: 0.85; }}
      42%           {{ opacity: 0; }}
    }}
    @keyframes crosstalkA {{
      0%, 71%, 77%, 100% {{ opacity: 0; }}
      72%                {{ opacity: 0.62; }}
      74%                {{ opacity: 0.22; }}
      75.5%              {{ opacity: 0.48; }}
    }}
    @keyframes crosstalkB {{
      0%, 34%, 40%, 100% {{ opacity: 0; }}
      35%                {{ opacity: 0.58; }}
      37%                {{ opacity: 0.18; }}
      38.5%              {{ opacity: 0.45; }}
    }}
  </style>

  <!-- Seamless canvas matching native GitHub page color -->
  <rect width="{WIDTH}" height="{HEIGHT}" fill="{page_bg}"/>
  <image href="{panel_b64}" x="0" y="0" width="{WIDTH}" height="{HEIGHT}" preserveAspectRatio="xMidYMid slice" opacity="{"0.92" if is_dark else "0.88"}"/>

  <!-- Soft radial breathing backdrop under the floating crystal tubes (no box, no heavy frame) -->
  <ellipse cx="330" cy="198" rx="300" ry="155" fill="url(#left-stage-soft)"/>

  <!-- Left module: Borderless Floating 8-Cell Chrono-Valve Array -->
  <circle cx="76" cy="66" r="2.7" fill="{accent_gold}" filter="url(#nixie-tight)"/>
  <text x="88" y="70" class="nixie-title">CHRONO-VALVE // DIVERGENCE TELEMETRY</text>
  <text x="586" y="70" text-anchor="end" class="hdr-meta">8-CELL ARRAY</text>
  <line x1="72" y1="81" x2="588" y2="81" stroke="{hairline_gold}" stroke-width="0.9"/>

{nixie_array}

  <text x="330" y="314" text-anchor="middle" class="nixie-foot">WORLDLINE INDEX · ANCHOR 1.048596 + LIVE GITHUB DELTA</text>
  <text x="330" y="332" text-anchor="middle" class="nixie-foot" opacity="0.68">AUTO-SYNCED DAILY · @{data['username']} &amp; {data['org_display'].upper()}</text>

  <!-- Soft translucent scrim behind right open Swiss metrics -->
  <rect x="634" y="48" width="498" height="304" rx="10" fill="url(#right-scrim)"/>

  <!-- Right module: Open Swiss Drafting Telemetry Grid -->
  <text x="{rx + 6}" y="70" class="hdr-meta">LIVE METRICS · @{data['username'].upper()}</text>
  <text x="{rx + rw - 6}" y="70" text-anchor="end" class="hdr-meta">SYNCED · {data['synced_utc']}</text>
  <line x1="{rx + 6}" y1="81" x2="{rx + rw - 6}" y2="81" stroke="{hairline_gold}" stroke-width="0.9"/>

  <line x1="{fmt(mid_x)}" y1="94" x2="{fmt(mid_x)}" y2="262" stroke="{hairline}" stroke-width="0.85"/>
  <line x1="{rx + 6}" y1="176" x2="{rx + rw - 6}" y2="176" stroke="{hairline}" stroke-width="0.85"/>
  <polygon points="{fmt(mid_x)},172 {fmt(mid_x + 4)},176 {fmt(mid_x)},180 {fmt(mid_x - 4)},176" fill="{accent_gold}"/>

{"".join(metric_svgs)}

  <line x1="{rx + 6}" y1="274" x2="{rx + rw - 6}" y2="274" stroke="{hairline}" stroke-width="0.85"/>
  <text x="{bar_x}" y="294" class="m-label">LANGUAGE SPECTRUM · VERIFIED BYTES</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="1.5" fill="{bar_track}"/>
  {"".join(seg_svgs)}
  {caliper_ticks}
  {"".join(leg_svgs)}

  <!-- Seamless perimeter feathering into GitHub canvas (zero hard card border) -->
  <rect x="0" y="0" width="{WIDTH}" height="32" fill="url(#fade-top)"/>
  <rect x="0" y="{HEIGHT - 32}" width="{WIDTH}" height="32" fill="url(#fade-bottom)"/>
  <rect x="0" y="0" width="32" height="{HEIGHT}" fill="url(#fade-left)"/>
  <rect x="{WIDTH - 32}" y="0" width="32" height="{HEIGHT}" fill="url(#fade-right)"/>
</svg>
'''


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets_dir = root / "assets"
    textures_dir = assets_dir / "textures"
    cache_path = assets_dir / "telemetry-cache.json"
    assets_dir.mkdir(parents=True, exist_ok=True)

    data: dict[str, Any] | None = None
    try:
        fetched = fetch_github_telemetry()
        if ORGS and fetched["original_repos"] <= 7 and not TOKEN and cache_path.exists():
            print("Detected unauthenticated GitHub API rate-limit partial response; using cached complete telemetry.")
            data = json.loads(cache_path.read_text(encoding="utf-8"))
        else:
            data = fetched
            cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        if cache_path.exists():
            print(f"API fetch failed ({exc}); falling back to cached telemetry.")
            data = json.loads(cache_path.read_text(encoding="utf-8"))
        else:
            raise

    print("Telemetry:", json.dumps(data, ensure_ascii=False, indent=2))

    for theme in ("light", "dark"):
        svg = render_telemetry_svg(data, theme, textures_dir)
        out = assets_dir / f"telemetry-{theme}.svg"
        out.write_text(svg, encoding="utf-8")
        print(f"Generated {out} ({len(svg):,} bytes)")


if __name__ == "__main__":
    main()
