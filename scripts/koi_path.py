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


def _build_spine_anchors(
    cols: list[int],
    by_col: dict[int, list[dict[str, Any]]],
) -> list[tuple[float, float, float]]:
    anchors: list[tuple[float, float, float]] = []
    dense_phase = 0.0
    last_idx = len(cols) - 1
    for i, col in enumerate(cols):
        grp = by_col[col]
        cx = sum(float(g["x"]) for g in grp) / len(grp)
        ys = [float(g["y"]) for g in grp]
        y_lo = min(ys)
        y_hi = max(ys)
        y_mid = sum(ys) / len(ys)
        span_y = y_hi - y_lo
        if len(grp) >= 3 and span_y >= 24.0:
            wave = math.sin(dense_phase)
            dense_phase += 0.72
            end_damp = 0.45 if i == last_idx else (0.75 if i == last_idx - 1 else 1.0)
            target_y = y_mid + wave * (span_y * 0.30 * end_damp)
        else:
            target_y = y_mid
        density = min(1.0, (len(grp) - 1) / 5.0)
        anchors.append((cx, max(56.0, min(148.0, target_y)), density))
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
            dens = p1[2] + u * (p2[2] - p1[2])
            dense.append((x, max(56.0, min(148.0, y)), dens))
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
        weighted.append(weighted[-1] + ds * (1.0 + 0.65 * avg_dens))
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
    anchors = _build_spine_anchors(cols, by_col)
    if not anchors:
        return [], {}

    first_x, first_y, _ = anchors[0]
    last_x, last_y, _ = anchors[-1]
    padded = [(max(28.0, first_x - 38.0), first_y, 0.0)] + anchors + [(min(852.0, last_x + 38.0), last_y, 0.0)]
    uniform = _resample_weighted(_sample_catmull_rom(padded), t_start, t_end, samples)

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

    t_cap = min(92.0, t_end + 4.0)
    timing: dict[int, float] = {}
    for idx, c in enumerate(tour):
        gx = float(c["x"])
        gy = float(c["y"])
        best_p = min(smoothed_pts, key=lambda p: math.hypot(p[0] - gx, p[1] - gy))
        cross_p = min(smoothed_pts, key=lambda p: abs(p[0] - gx))
        dist = math.hypot(best_p[0] - gx, best_p[1] - gy)
        wake_delay = 0.0 if dist <= 18.0 else min(1.15, (dist - 16.0) * 0.018)
        raw_t = best_p[2] + wake_delay
        max_lag_t = cross_p[2] + 1.05
        timing[idx] = max(t_start, min(t_cap, min(raw_t, max_lag_t)))
    return smoothed_pts, timing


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
