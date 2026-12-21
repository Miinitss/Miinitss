from __future__ import annotations

import math
from typing import Any


def plan_koi_tour(active: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not active:
        return []
    by_col: dict[int, list[dict[str, Any]]] = {}
    for c in active:
        by_col.setdefault(int(c["col"]), []).append(c)
    tour: list[dict[str, Any]] = []
    for col in sorted(by_col.keys()):
        tour.extend(sorted(by_col[col], key=lambda item: item["row"]))
    return tour


def _build_band_anchors(
    cols: list[int],
    by_col: dict[int, list[dict[str, Any]]],
    band: str,
) -> list[tuple[float, float, float]]:
    anchors: list[tuple[float, float, float]] = []
    phase = 0.0 if band == "upper" else math.pi * 0.65
    for col in cols:
        grp = by_col[col]
        cx = sum(float(g["x"]) for g in grp) / len(grp)
        ys = sorted(float(g["y"]) for g in grp)
        y_lo = ys[0]
        y_hi = ys[-1]
        y_mid = sum(ys) / len(ys)
        span_y = y_hi - y_lo
        if span_y >= 28.0:
            half = len(ys) // 2
            slice_ys = ys[: max(1, half + (1 if len(ys) % 2 == 1 and band == "upper" else 0))] if band == "upper" else ys[half:]
            band_y = sum(slice_ys) / len(slice_ys)
            band_y += math.sin(phase) * min(10.0, span_y * 0.12)
        else:
            offset = -8.0 if band == "upper" else 8.0
            band_y = y_mid + offset + math.sin(phase) * 4.5
        phase += 0.52
        density = min(1.0, (len(grp) - 1) / 5.0)
        anchors.append((cx, max(54.0, min(149.0, band_y)), density))
    return anchors


def _sample_catmull_rom(
    anchors: list[tuple[float, float, float]],
) -> list[tuple[float, float, float]]:
    dense: list[tuple[float, float, float]] = []
    if len(anchors) == 2:
        for k in range(40):
            u = k / 39.0
            dense.append((
                anchors[0][0] + u * (anchors[1][0] - anchors[0][0]),
                anchors[0][1] + u * (anchors[1][1] - anchors[0][1]),
                anchors[0][2] + u * (anchors[1][2] - anchors[0][2]),
            ))
        return dense
    for i in range(len(anchors) - 1):
        p0 = anchors[max(0, i - 1)]
        p1 = anchors[i]
        p2 = anchors[i + 1]
        p3 = anchors[min(len(anchors) - 1, i + 2)]
        span = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(8, int(span / 8.0))
        for k in range(steps):
            u = k / float(steps)
            u2 = u * u
            u3 = u2 * u
            x = p1[0] + u * (p2[0] - p1[0])
            y = 0.5 * (
                (2 * p1[1])
                + (-p0[1] + p2[1]) * u
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3
            )
            dens = p1[2] + u * (p2[2] - p1[2])
            dense.append((x, max(54.0, min(149.0, y)), dens))
    dense.append(anchors[-1])
    return dense


def _resample_weighted(
    dense: list[tuple[float, float, float]],
    t_start: float,
    t_end: float,
    samples: int,
) -> list[tuple[float, float, float]]:
    weighted = [0.0]
    for i in range(1, len(dense)):
        ds = math.hypot(dense[i][0] - dense[i - 1][0], dense[i][1] - dense[i - 1][1])
        avg_dens = 0.5 * (dense[i][2] + dense[i - 1][2])
        weighted.append(weighted[-1] + ds * (1.0 + 0.55 * avg_dens))
    total_w = weighted[-1] or 1.0

    uniform: list[tuple[float, float, float]] = []
    j = 0
    for s in range(samples):
        target_w = (s / float(samples - 1)) * total_w
        while j < len(weighted) - 2 and weighted[j + 1] < target_w:
            j += 1
        seg = (weighted[j + 1] - weighted[j]) or 1.0
        frac = max(0.0, min(1.0, (target_w - weighted[j]) / seg))
        ux = dense[j][0] + frac * (dense[j + 1][0] - dense[j][0])
        uy = dense[j][1] + frac * (dense[j + 1][1] - dense[j][1])
        ut = t_start + (s / float(samples - 1)) * (t_end - t_start)
        uniform.append((ux, uy, ut))
    return uniform


def _smooth_headings(
    uniform: list[tuple[float, float, float]],
) -> list[tuple[float, float, float, float]]:
    raw_angles = [
        max(
            -38.0,
            min(
                38.0,
                math.degrees(
                    math.atan2(
                        uniform[min(len(uniform) - 1, i + 3)][1] - uniform[max(0, i - 3)][1],
                        max(1.0, uniform[min(len(uniform) - 1, i + 3)][0] - uniform[max(0, i - 3)][0]),
                    )
                ),
            ),
        )
        for i in range(len(uniform))
    ]
    smoothed: list[tuple[float, float, float, float]] = []
    ema = raw_angles[0]
    for i, (ux, uy, ut) in enumerate(uniform):
        ema = 0.80 * ema + 0.20 * raw_angles[i]
        smoothed.append((ux, uy, ut, ema))
    return smoothed


def build_twin_koi_paths(
    tour: list[dict[str, Any]],
    t_start: float,
    t_end: float,
    samples: int = 100,
) -> tuple[
    list[tuple[float, float, float, float]],
    list[tuple[float, float, float, float]],
    dict[int, float],
]:
    by_col: dict[int, list[dict[str, Any]]] = {}
    for idx, c in enumerate(tour):
        by_col.setdefault(int(c["col"]), []).append({"idx": idx, **c})

    cols = sorted(by_col.keys())
    if not cols:
        return [], [], {}

    def _build(band: str, lag: float) -> list[tuple[float, float, float, float]]:
        anchors = _build_band_anchors(cols, by_col, band)
        fx, fy, _ = anchors[0]
        lx, ly, _ = anchors[-1]
        padded = [(max(28.0, fx - 38.0), fy, 0.0)] + anchors + [(min(852.0, lx + 38.0), ly, 0.0)]
        return _smooth_headings(_resample_weighted(_sample_catmull_rom(padded), t_start + lag, t_end + lag, samples))

    upper_pts = _build("upper", 0.0)
    lower_pts = _build("lower", 1.1)

    t_cap = min(92.0, t_end + 3.0)
    timing: dict[int, float] = {}
    for idx, c in enumerate(tour):
        gx = float(c["x"])
        gy = float(c["y"])
        best_u = min(upper_pts, key=lambda p: math.hypot(p[0] - gx, p[1] - gy))
        best_l = min(lower_pts, key=lambda p: math.hypot(p[0] - gx, p[1] - gy))
        dist_u = math.hypot(best_u[0] - gx, best_u[1] - gy)
        dist_l = math.hypot(best_l[0] - gx, best_l[1] - gy)
        chosen = best_u if dist_u <= dist_l else best_l
        timing[idx] = max(t_start, min(t_cap, chosen[2]))
    return upper_pts, lower_pts, timing


def select_plus_popups(tour: list[dict[str, Any]], max_popups: int = 14) -> set[int]:
    ranked = sorted(range(len(tour)), key=lambda i: (-tour[i]["count"], i))
    chosen: list[int] = []
    for idx in ranked:
        if len(chosen) >= max_popups:
            break
        c = tour[idx]
        if c["count"] <= 0:
            continue
        too_close = any(
            abs(c["t"] - tour[j]["t"]) < 3.4 and math.hypot(c["x"] - tour[j]["x"], c["y"] - tour[j]["y"]) < 46
            for j in chosen
        )
        if not too_close:
            chosen.append(idx)
    return set(chosen)


def select_ripple_indices(tour: list[dict[str, Any]], max_ripples: int = 42) -> set[int]:
    chosen: list[int] = []
    for idx, c in enumerate(tour):
        if len(chosen) >= max_ripples:
            break
        too_close = any(
            abs(c["t"] - tour[j]["t"]) < 1.8 and math.hypot(c["x"] - tour[j]["x"], c["y"] - tour[j]["y"]) < 30.0
            for j in chosen
        )
        if not too_close:
            chosen.append(idx)
    return set(chosen)


def build_twin_koi_css(
    upper_pts: list[tuple[float, float, float, float]],
    lower_pts: list[tuple[float, float, float, float]],
    dur: float,
) -> list[str]:
    rules: list[str] = []
    if upper_pts and lower_pts:
        for name, pts, cls_name, enter_pad in (
            ("koiSwimA", upper_pts, ".koi-wrap-a", 1.5),
            ("koiSwimB", lower_pts, ".koi-wrap-b", 1.5),
        ):
            kf_lines: list[str] = []
            fx, fy, ft, fang = pts[0]
            lx, ly, lt, lang = pts[-1]
            kf_lines.append(f"0% {{ transform: translate({fx - 26:.1f}px, {fy:.1f}px) rotate({fang:.1f}deg); opacity: 0; }}")
            kf_lines.append(f"{max(0.1, ft - enter_pad):.2f}% {{ transform: translate({fx - 10:.1f}px, {fy:.1f}px) rotate({fang:.1f}deg); opacity: 1; }}")
            for px, py, pt, pang in pts:
                kf_lines.append(f"{pt:.2f}% {{ transform: translate({px:.1f}px, {py:.1f}px) rotate({pang:.1f}deg); opacity: 1; }}")
            kf_lines.append(f"{min(97.5, lt + 3.5):.2f}% {{ transform: translate({lx + 24:.1f}px, {ly:.1f}px) rotate({lang:.1f}deg); opacity: 0; }}")
            kf_lines.append(f"100% {{ transform: translate({lx + 24:.1f}px, {ly:.1f}px) rotate({lang:.1f}deg); opacity: 0; }}")
            rules.append(f"@keyframes {name} {{ " + " ".join(kf_lines) + " }")
            rules.append(f"{cls_name} {{ animation: {name} {dur:.0f}s linear infinite; }}")
    else:
        rules.append(
            "@keyframes koiIdle { 0% { transform: translate(40px, 102px); opacity: 0; } 10%, 90% { opacity: 1; } 100% { transform: translate(840px, 102px); opacity: 0; } }"
        )
        rules.append(f".koi-wrap-a {{ animation: koiIdle {dur:.0f}s ease-in-out infinite; }}")
    return rules
