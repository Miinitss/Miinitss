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
    for idx, col in enumerate(sorted(by_col.keys())):
        grp = sorted(by_col[col], key=lambda item: item["row"], reverse=(idx % 2 == 1))
        tour.extend(grp)
    return tour


def _sample_catmull_rom(anchors: list[tuple[float, float]]) -> list[tuple[float, float]]:
    dense: list[tuple[float, float]] = []
    if len(anchors) == 2:
        for k in range(40):
            u = k / 39.0
            dense.append((
                anchors[0][0] + u * (anchors[1][0] - anchors[0][0]),
                anchors[0][1] + u * (anchors[1][1] - anchors[0][1]),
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
            x = 0.5 * (
                (2 * p1[0])
                + (-p0[0] + p2[0]) * u
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * u2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * u3
            )
            y = 0.5 * (
                (2 * p1[1])
                + (-p0[1] + p2[1]) * u
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3
            )
            dense.append((x, max(56.0, min(148.0, y))))
    dense.append(anchors[-1])
    return dense


def _resample_uniform(
    dense: list[tuple[float, float]],
    t_start: float,
    t_end: float,
    samples: int,
) -> list[tuple[float, float, float]]:
    arc = [0.0]
    for i in range(1, len(dense)):
        arc.append(arc[-1] + math.hypot(dense[i][0] - dense[i - 1][0], dense[i][1] - dense[i - 1][1]))
    total_len = arc[-1] or 1.0

    uniform: list[tuple[float, float, float]] = []
    j = 0
    for s in range(samples):
        target_d = (s / float(samples - 1)) * total_len
        while j < len(arc) - 2 and arc[j + 1] < target_d:
            j += 1
        seg = (arc[j + 1] - arc[j]) or 1.0
        frac = max(0.0, min(1.0, (target_d - arc[j]) / seg))
        ux = dense[j][0] + frac * (dense[j + 1][0] - dense[j][0])
        uy = dense[j][1] + frac * (dense[j + 1][1] - dense[j][1])
        ut = t_start + (s / float(samples - 1)) * (t_end - t_start)
        uniform.append((ux, uy, ut))
    return uniform


def build_graceful_koi_path(
    tour: list[dict[str, Any]],
    t_start: float,
    t_end: float,
    samples: int = 120,
) -> tuple[list[tuple[float, float, float, float]], dict[int, float]]:
    by_col: dict[int, list[dict[str, Any]]] = {}
    for idx, c in enumerate(tour):
        by_col.setdefault(int(c["col"]), []).append({"idx": idx, **c})

    cols = sorted(by_col.keys())
    anchors = [
        (
            sum(float(g["x"]) for g in by_col[col]) / len(by_col[col]),
            sum(float(g["y"]) for g in by_col[col]) / len(by_col[col]),
        )
        for col in cols
    ]
    if not anchors:
        return [], {}

    first_x, first_y = anchors[0]
    last_x, last_y = anchors[-1]
    anchors = [(max(28.0, first_x - 38.0), first_y)] + anchors + [(min(852.0, last_x + 38.0), last_y)]
    uniform = _resample_uniform(_sample_catmull_rom(anchors), t_start, t_end, samples)

    raw_angles = [
        max(
            -42.0,
            min(
                42.0,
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

    smoothed_pts: list[tuple[float, float, float, float]] = []
    ema = raw_angles[0]
    for i, (ux, uy, ut) in enumerate(uniform):
        ema = 0.80 * ema + 0.20 * raw_angles[i]
        smoothed_pts.append((ux, uy, ut, ema))

    timing: dict[int, float] = {}
    for col in cols:
        grp = by_col[col]
        cx = sum(float(g["x"]) for g in grp) / len(grp)
        base_t = min(smoothed_pts, key=lambda p: abs(p[0] - cx))[2]
        for k, g in enumerate(grp):
            offset = (k - (len(grp) - 1) / 2.0) * 0.22
            timing[int(g["idx"])] = max(t_start, min(t_end, base_t + offset))
    return smoothed_pts, timing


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
