from __future__ import annotations

import json
import math
import os
import sys
import urllib.request
from typing import Any

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

THEMES = {
    "light": {
        "bg_start": "#F2FAFD",
        "bg_mid": "#F9F5FC",
        "bg_end": "#FFF3F7",
        "border": "#88CCE9",
        "border_op": "0.38",
        "title": "#3C7EA4",
        "counter": "#C26785",
        "sub": "#6D7F9E",
        "dots": ["#EAF2F8", "#C8E8F8", "#95D2F1", "#F6B4C8", "#E682A4"],
        "ripple": "#69BFE8",
        "ripple_alt": "#EB8CA9",
        "plus_text": "#C96686",
        "bar_bg": "#E3EFF7",
        "koi_body": "#F7A6BF",
        "koi_head": "#FFF5F8",
        "koi_fin": "#85D0F2",
        "koi_accent": "#B9A8F0",
        "koi_eye": "#2B3A5E",
    },
    "dark": {
        "bg_start": "#121A2D",
        "bg_mid": "#18243E",
        "bg_end": "#202A47",
        "border": "#9AD6F5",
        "border_op": "0.22",
        "title": "#A4DBF8",
        "counter": "#F7B8CA",
        "sub": "#8FA3C4",
        "dots": ["#1B263F", "#254066", "#3B6FA0", "#8ED6F5", "#F7B2C4"],
        "ripple": "#8ED6F5",
        "ripple_alt": "#F7B2C4",
        "plus_text": "#FFD0DE",
        "bar_bg": "#21304F",
        "koi_body": "#F9B6CB",
        "koi_head": "#FFF7FA",
        "koi_fin": "#8ED6F5",
        "koi_accent": "#C8B8F7",
        "koi_eye": "#172036",
    },
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            contributionLevel
            date
          }
        }
      }
    }
  }
}
"""


def fetch_calendar(username: str, token: str) -> dict[str, Any]:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Watatsumi-Koi-Generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def build_demo_calendar() -> dict[str, Any]:
    weeks = []
    total = 0
    for w in range(53):
        days = []
        for d in range(7):
            count = 0
            lvl = "NONE"
            if w in (20, 28, 32, 36, 44) and d in (1, 3, 5):
                count = 4
                lvl = "SECOND_QUARTILE"
            elif w >= 49:
                count = (w - 48) * 5 + (d % 4) * 3
                lvl = "FOURTH_QUARTILE" if count >= 14 else "THIRD_QUARTILE"
            total += count
            days.append({"contributionCount": count, "contributionLevel": lvl, "date": f"2026-01-01"})
        weeks.append({"contributionDays": days})
    return {"totalContributions": total, "weeks": weeks}


def plan_koi_tour(active: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not active:
        return []
    remaining = list(active)
    remaining.sort(key=lambda c: (c["col"], c["row"]))
    tour = [remaining.pop(0)]
    while remaining:
        last = tour[-1]
        best_idx = min(
            range(len(remaining)),
            key=lambda i: (remaining[i]["x"] - last["x"]) ** 2 + (remaining[i]["y"] - last["y"]) ** 2,
        )
        tour.append(remaining.pop(best_idx))
    return tour


def select_plus_popups(tour: list[dict[str, Any]], max_popups: int = 16) -> set[int]:
    ranked = sorted(range(len(tour)), key=lambda i: (-tour[i]["count"], i))
    chosen: list[int] = []
    for idx in ranked:
        if len(chosen) >= max_popups:
            break
        c = tour[idx]
        if c["count"] <= 0:
            continue
        too_close = any(
            abs(c["t"] - tour[j]["t"]) < 2.8 and math.hypot(c["x"] - tour[j]["x"], c["y"] - tour[j]["y"]) < 42
            for j in chosen
        )
        if not too_close:
            chosen.append(idx)
    return set(chosen)


def _smooth_tour_points(tour: list[dict[str, Any]], max_out: int = 120) -> list[tuple[float, float, float]]:
    pts = [(float(c["x"]), float(c["y"]), float(c["t"])) for c in tour]
    if len(pts) < 3:
        return pts
    for _ in range(2):
        nxt: list[tuple[float, float, float]] = [pts[0]]
        for i in range(len(pts) - 1):
            x0, y0, t0 = pts[i]
            x1, y1, t1 = pts[i + 1]
            nxt.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1, 0.75 * t0 + 0.25 * t1))
            nxt.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1, 0.25 * t0 + 0.75 * t1))
        nxt.append(pts[-1])
        pts = nxt
    if len(pts) > max_out:
        step = (len(pts) - 1) / float(max_out - 1)
        pts = [pts[round(i * step)] for i in range(max_out)]
    return pts


def generate_svg(calendar: dict[str, Any], mode: str) -> str:
    th = THEMES[mode]
    weeks = calendar.get("weeks", [])[-53:]
    total_all = int(calendar.get("totalContributions", 0))

    grid_x = 25.0
    grid_y = 48.0
    cell = 11.8
    step = 15.7
    dur = 24.0

    base_rects: list[str] = []
    active: list[dict[str, Any]] = []

    for col, week in enumerate(weeks):
        for row, day in enumerate(week.get("contributionDays", [])):
            cx = grid_x + col * step
            cy = grid_y + row * step
            base_rects.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="3" fill="{th["dots"][0]}"/>'
            )
            lvl = LEVEL_MAP.get(day.get("contributionLevel", "NONE"), 0)
            cnt = int(day.get("contributionCount", 0))
            if lvl > 0 or cnt > 0:
                lvl = max(1, min(4, lvl if lvl > 0 else 1))
                active.append(
                    {
                        "col": col,
                        "row": row,
                        "x": cx + cell / 2.0,
                        "y": cy + cell / 2.0,
                        "rx": cx,
                        "ry": cy,
                        "count": cnt,
                        "lvl": lvl,
                    }
                )

    tour = plan_koi_tour(active)
    sum_active = sum(c["count"] for c in tour)
    display_total = max(total_all, sum_active)

    t_start = 4.0
    t_end = 88.0

    if len(tour) == 1:
        tour[0]["t"] = (t_start + t_end) / 2.0
    elif len(tour) > 1:
        dists = [0.0]
        for i in range(1, len(tour)):
            d = math.hypot(tour[i]["x"] - tour[i - 1]["x"], tour[i]["y"] - tour[i - 1]["y"])
            dists.append(dists[-1] + max(18.0, d))
        total_dist = dists[-1] or 1.0
        for i, c in enumerate(tour):
            c["t"] = t_start + (dists[i] / total_dist) * (t_end - t_start)

    css_rules: list[str] = [
        "@keyframes bodySway { 0%, 100% { transform: rotate(-3.5deg); } 50% { transform: rotate(3.5deg); } }",
        "@keyframes tailWag { 0%, 100% { transform: rotate(-18deg); } 50% { transform: rotate(18deg); } }",
        "@keyframes finL { 0%, 100% { transform: rotate(-10deg); } 50% { transform: rotate(12deg); } }",
        "@keyframes finR { 0%, 100% { transform: rotate(10deg); } 50% { transform: rotate(-12deg); } }",
        "@keyframes haloBreath { 0%, 100% { transform: scale(0.92); opacity: 0.22; } 50% { transform: scale(1.18); opacity: 0.36; } }",
        "@keyframes bubDrift1 { 0% { transform: translate(0px, 0px) scale(0.7); opacity: 0; } 25% { opacity: 0.65; } 100% { transform: translate(-18px, -7px) scale(1.2); opacity: 0; } }",
        "@keyframes bubDrift2 { 0% { transform: translate(0px, 0px) scale(0.6); opacity: 0; } 30% { opacity: 0.58; } 100% { transform: translate(-16px, 8px) scale(1.15); opacity: 0; } }",
        ".koi-body { transform-origin: 4px 0px; animation: bodySway 0.62s ease-in-out infinite; }",
        ".koi-tail { transform-origin: -8px 0px; animation: tailWag 0.62s ease-in-out 0.14s infinite; }",
        ".koi-fin-l { transform-origin: 4px -4.5px; animation: finL 0.88s ease-in-out infinite; }",
        ".koi-fin-r { transform-origin: 4px 4.5px; animation: finR 0.88s ease-in-out infinite; }",
        ".koi-halo { transform-origin: -2px 0px; animation: haloBreath 1.9s ease-in-out infinite; }",
        ".koi-bub1 { animation: bubDrift1 1.6s ease-out infinite; }",
        ".koi-bub2 { animation: bubDrift2 1.9s ease-out 0.7s infinite; }",
        f"@keyframes barFill {{ 0%, {t_start:.1f}% {{ transform: scaleX(0); }} {t_end:.1f}%, 96% {{ transform: scaleX(1); }} 100% {{ transform: scaleX(0); }} }}",
        f".prog-bar {{ transform-origin: 25px 173px; animation: barFill {dur:.0f}s linear infinite; }}",
    ]

    if tour:
        kf_lines: list[str] = []
        smooth_pts = _smooth_tour_points(tour, max_out=120)
        fx, fy, _ft = smooth_pts[0]
        lx, ly, _lt = smooth_pts[-1]
        kf_lines.append(
            f"0% {{ transform: translate({fx - 26:.1f}px, {fy:.1f}px) rotate(0deg); opacity: 0; }}"
        )
        kf_lines.append(
            f"{t_start - 1.5:.2f}% {{ transform: translate({fx - 10:.1f}px, {fy:.1f}px) rotate(0deg); opacity: 1; }}"
        )
        prev_angle = 0.0
        for i, (px, py, pt) in enumerate(smooth_pts):
            p_prev = smooth_pts[max(0, i - 1)]
            p_next = smooth_pts[min(len(smooth_pts) - 1, i + 1)]
            dx = p_next[0] - p_prev[0]
            dy = p_next[1] - p_prev[1]
            if math.hypot(dx, dy) > 0.01:
                raw_angle = math.degrees(math.atan2(dy, dx))
                diff = (raw_angle - prev_angle + 180.0) % 360.0 - 180.0
                angle = prev_angle + diff * 0.85
                prev_angle = angle
            else:
                angle = prev_angle
            kf_lines.append(
                f"{pt:.2f}% {{ transform: translate({px:.1f}px, {py:.1f}px) rotate({angle:.1f}deg); opacity: 1; }}"
            )
        kf_lines.append(
            f"{t_end + 3.5:.2f}% {{ transform: translate({lx + 24:.1f}px, {ly:.1f}px) rotate({prev_angle:.1f}deg); opacity: 0; }}"
        )
        kf_lines.append(
            f"100% {{ transform: translate({lx + 24:.1f}px, {ly:.1f}px) rotate({prev_angle:.1f}deg); opacity: 0; }}"
        )
        css_rules.append("@keyframes koiSwim { " + " ".join(kf_lines) + " }")
        css_rules.append(f".koi-wrap {{ animation: koiSwim {dur:.0f}s linear infinite; }}")
    else:
        css_rules.append(
            "@keyframes koiIdle { 0% { transform: translate(40px, 102px); opacity: 0; } 10%, 90% { opacity: 1; } 100% { transform: translate(840px, 102px); opacity: 0; } }"
        )
        css_rules.append(f".koi-wrap {{ animation: koiIdle {dur:.0f}s ease-in-out infinite; }}")

    active_rects: list[str] = []
    ripples: list[str] = []
    popups: list[str] = []

    ripple_step = max(1, len(tour) // 70)
    popup_indices = select_plus_popups(tour, max_popups=16)

    for i, c in enumerate(tour):
        t = c["t"]
        t_pre = max(0.0, t - 0.35)
        t_post = min(96.0, t + 0.55)
        css_rules.append(
            f"@keyframes e{i} {{ 0%, {t_pre:.2f}% {{ opacity: 1; }} {t_post:.2f}%, 96.5% {{ opacity: 0; }} 99.5%, 100% {{ opacity: 1; }} }}"
        )
        active_rects.append(
            f'<rect x="{c["rx"]:.1f}" y="{c["ry"]:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="3" '
            f'fill="{th["dots"][c["lvl"]]}" style="animation:e{i} {dur:.0f}s linear infinite"/>'
        )

        if i % ripple_step == 0 or c["lvl"] >= 3:
            r_end = min(97.0, t + 4.8)
            r_mid = min(96.5, t + 1.4)
            col_r = th["ripple_alt"] if c["lvl"] >= 3 else th["ripple"]
            css_rules.append(
                f"@keyframes r{i} {{ 0%, {t_pre:.2f}% {{ transform: scale(0.35); opacity: 0; }} "
                f"{r_mid:.2f}% {{ opacity: 0.78; }} {r_end:.2f}%, 100% {{ transform: scale(2.5); opacity: 0; }} }}"
            )
            ripples.append(
                f'<g transform="translate({c["x"]:.1f},{c["y"]:.1f})">'
                f'<circle r="6" fill="none" stroke="{col_r}" stroke-width="1.25" '
                f'style="opacity:0;animation:r{i} {dur:.0f}s ease-out infinite"/></g>'
            )

        if i in popup_indices:
            p_mid = min(96.0, t + 1.3)
            p_end = min(97.5, t + 5.5)
            css_rules.append(
                f"@keyframes p{i} {{ 0%, {t_pre:.2f}% {{ transform: translateY(2px); opacity: 0; }} "
                f"{p_mid:.2f}% {{ transform: translateY(-5px); opacity: 0.92; }} "
                f"{p_end:.2f}%, 100% {{ transform: translateY(-14px); opacity: 0; }} }}"
            )
            popups.append(
                f'<g transform="translate({c["x"]:.1f},{c["y"] - 6:.1f})">'
                f'<text text-anchor="middle" font-size="9.5" font-weight="600" fill="{th["plus_text"]}" '
                f'style="opacity:0;animation:p{i} {dur:.0f}s ease-out infinite">+{c["count"]}</text></g>'
            )

    counter_elems: list[str] = []
    if tour and display_total > 0:
        milestones: list[tuple[float, int]] = [(0.0, 0)]
        cum = 0
        stride = max(1, len(tour) // 18)
        for i, c in enumerate(tour):
            cum += c["count"]
            if i % stride == 0 or i == len(tour) - 1:
                val = display_total if i == len(tour) - 1 else min(display_total, cum)
                if val > milestones[-1][1]:
                    milestones.append((c["t"], val))
        if milestones[-1][1] != display_total:
            milestones.append((t_end, display_total))

        for m_i, (mt, mval) in enumerate(milestones):
            next_t = milestones[m_i + 1][0] if m_i + 1 < len(milestones) else 97.5
            s0 = max(0.0, mt - 0.05)
            s1 = min(99.5, next_t - 0.05)
            if m_i == 0:
                css_rules.append(
                    f"@keyframes c{m_i} {{ 0%, {s1:.2f}% {{ opacity: 1; }} {next_t:.2f}%, 97.5% {{ opacity: 0; }} 99%, 100% {{ opacity: 1; }} }}"
                )
            else:
                css_rules.append(
                    f"@keyframes c{m_i} {{ 0%, {s0:.2f}% {{ opacity: 0; }} {mt:.2f}%, {s1:.2f}% {{ opacity: 1; }} {next_t:.2f}%, 100% {{ opacity: 0; }} }}"
                )
            counter_elems.append(
                f'<text x="854" y="28" text-anchor="end" font-size="11.5" font-weight="600" fill="{th["counter"]}" '
                f'style="opacity:0;animation:c{m_i} {dur:.0f}s linear infinite">{mval} / {display_total} ripples</text>'
            )
    else:
        counter_elems.append(
            f'<text x="854" y="28" text-anchor="end" font-size="11.5" font-weight="600" fill="{th["counter"]}">{display_total} ripples</text>'
        )

    legend_dots = "".join(
        f'<rect x="{772 + idx * 14}" y="168.5" width="9.5" height="9.5" rx="2.5" fill="{col}"/>'
        for idx, col in enumerate(th["dots"])
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 192" width="880" height="192" role="img" aria-label="Watatsumi Koi Contribution Ripples">
  <defs>
    <style>
      text {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif; }}
      {"".join(css_rules)}
    </style>
    <linearGradient id="bgKoi" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{th['bg_start']}"/>
      <stop offset="50%" stop-color="{th['bg_mid']}"/>
      <stop offset="100%" stop-color="{th['bg_end']}"/>
    </linearGradient>
    <linearGradient id="barGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#8ED6F5"/>
      <stop offset="55%" stop-color="#C8B6F6"/>
      <stop offset="100%" stop-color="#F7A6BF"/>
    </linearGradient>
    <linearGradient id="koiBodyGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{th['koi_fin']}"/>
      <stop offset="55%" stop-color="{th['koi_body']}"/>
      <stop offset="100%" stop-color="{th['koi_head']}"/>
    </linearGradient>
    <clipPath id="koiCardClip">
      <rect x="0" y="0" width="880" height="192" rx="18" ry="18"/>
    </clipPath>
  </defs>

  <g clip-path="url(#koiCardClip)">
    <rect width="880" height="192" fill="url(#bgKoi)"/>

    <circle cx="31" cy="24" r="4.2" fill="{th['koi_head']}" stroke="{th['koi_body']}" stroke-width="1.2"/>
    <text x="42" y="28" font-size="10.5" font-weight="600" letter-spacing="1.4" fill="{th['title']}">WATATSUMI KOI · COMMIT RIPPLES</text>
    {"".join(counter_elems)}

    <g>{"".join(base_rects)}</g>
    <g>{"".join(active_rects)}</g>
    <g>{"".join(ripples)}</g>

    <g class="koi-wrap">
      <ellipse class="koi-halo" cx="-2" cy="0" rx="17" ry="10" fill="{th['koi_fin']}" fill-opacity="0.24"/>
      <circle class="koi-bub1" cx="-16" cy="-4" r="1.8" fill="{th['koi_fin']}" fill-opacity="0.62"/>
      <circle class="koi-bub2" cx="-20" cy="4" r="1.4" fill="{th['koi_body']}" fill-opacity="0.58"/>
      <g class="koi-body">
        <g class="koi-tail">
          <path d="M-8 0 C-14 -5.5 -19 -8.5 -24 -6.2 C-20.5 -2 -20.5 2 -24 6.2 C-19 8.5 -14 5.5 -8 0 Z" fill="{th['koi_fin']}" fill-opacity="0.78"/>
        </g>
        <path class="koi-fin-l" d="M-1 -5 C1 -9.5 5.5 -9.5 6.2 -4.4" fill="{th['koi_accent']}" fill-opacity="0.70"/>
        <path class="koi-fin-r" d="M-1 5 C1 9.5 5.5 9.5 6.2 4.4" fill="{th['koi_accent']}" fill-opacity="0.70"/>
        <path d="M-10 0 C-7 -5.8 2 -6.8 10 -3.2 C13.5 -1.6 14.5 1.6 10 3.2 C2 6.8 -7 5.8 -10 0 Z" fill="url(#koiBodyGrad)"/>
        <ellipse cx="2" cy="0" rx="3.5" ry="1.8" fill="{th['koi_body']}" fill-opacity="0.88"/>
        <circle cx="8.8" cy="-1.7" r="1.15" fill="{th['koi_eye']}"/>
        <circle cx="8.8" cy="1.7" r="1.15" fill="{th['koi_eye']}"/>
      </g>
    </g>

    <g>{"".join(popups)}</g>

    <rect x="25" y="171.5" width="690" height="3.5" rx="2" fill="{th['bar_bg']}"/>
    <rect class="prog-bar" x="25" y="171.5" width="690" height="3.5" rx="2" fill="url(#barGrad)"/>
    <text x="764" y="176.5" text-anchor="end" font-size="9.5" fill="{th['sub']}">Less</text>
    {legend_dots}
    <text x="846" y="176.5" font-size="9.5" fill="{th['sub']}">More</text>
  </g>

  <rect x="0.75" y="0.75" width="878.5" height="190.5" rx="17.5" ry="17.5" fill="none" stroke="{th['border']}" stroke-opacity="{th['border_op']}" stroke-width="1.2"/>
</svg>
"""
    return svg


def main() -> None:
    os.makedirs("dist", exist_ok=True)
    if "--demo" in sys.argv:
        calendar = build_demo_calendar()
    else:
        username = os.environ.get("GITHUB_USERNAME", "Miinitss")
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        if not token:
            raise SystemExit("Missing GH_TOKEN or GITHUB_TOKEN")
        calendar = fetch_calendar(username, token)

    for mode in ("light", "dark"):
        out_path = f"dist/watatsumi-koi-{mode}.svg"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(generate_svg(calendar, mode))
        print(f"Generated {out_path} ({os.path.getsize(out_path)} bytes)")


if __name__ == "__main__":
    main()
