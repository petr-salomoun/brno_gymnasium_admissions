"""Supported, kernel-smoothed assignment boundary on the 0--50 grid."""

from math import ceil, floor, hypot


def segments(points):
    """Return 50% assignment contour segments, in Czech/Math coordinates.

    Only reached applicants (assigned or not_assigned) contribute. Each
    person's tricube weight is (1 - (distance / 7)**3)**3 for distance < 7.
    Vertices require 12 reached, two of each outcome, and effective weighted
    sample size >= 8. Only cells with four supported vertices are contoured.
    """
    size = 51
    radius = 7
    # Counts and weighted sums are accumulated separately by outcome. The
    # squared-weight sum is per person, not per aggregated point.
    assigned = [0] * (size * size)
    rejected = [0] * (size * size)
    wa = [0.0] * (size * size)
    wr = [0.0] * (size * size)
    w2 = [0.0] * (size * size)
    total_a = total_r = 0

    for x, y, outcome, count in points:
        if outcome == 'higher':
            continue
        if outcome == 'assigned':
            counts, weights = assigned, wa
            total_a += count
        elif outcome == 'not_assigned':
            counts, weights = rejected, wr
            total_r += count
        else:
            raise ValueError('unknown outcome: {!r}'.format(outcome))
        for gy in range(max(0, ceil(y - radius)), min(50, floor(y + radius)) + 1):
            for gx in range(max(0, ceil(x - radius)), min(50, floor(x + radius)) + 1):
                distance = hypot(gx - x, gy - y)
                if distance >= radius:
                    continue
                weight = (1 - (distance / radius) ** 3) ** 3
                i = gy * size + gx
                counts[i] += count
                weights[i] += count * weight
                w2[i] += count * weight * weight

    if total_a < 10 or total_r < 10:
        return []

    values = [None] * (size * size)
    for i in range(size * size):
        total_weight = wa[i] + wr[i]
        if (assigned[i] >= 2 and rejected[i] >= 2
                and assigned[i] + rejected[i] >= 12
                and w2[i] > 0 and total_weight * total_weight >= 8 * w2[i]):
            # Twice the smoothed proportion minus one, for interpolation.
            values[i] = (wa[i] - wr[i]) / total_weight

    result = []
    seen = set()

    def add(a, b):
        if a == b:
            return
        key = tuple(sorted((a, b)))
        if key not in seen:
            seen.add(key)
            result.append((key[0][0], key[0][1], key[1][0], key[1][1]))

    for y in range(50):
        for x in range(50):
            # Corners go counter-clockwise from bottom left. Edges use a
            # consistent global direction so shared intersections agree.
            corners = ((x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1))
            v = (values[y * size + x], values[y * size + x + 1],
                 values[(y + 1) * size + x + 1], values[(y + 1) * size + x])
            if any(value is None for value in v):
                continue
            edges = ((0, 1), (1, 2), (3, 2), (0, 3))
            zero_edges = [e for e, (a, b) in enumerate(edges) if v[a] == v[b] == 0]
            if zero_edges:
                for e in zero_edges:
                    a, b = edges[e]
                    add(corners[a], corners[b])
                # With exactly one zero edge, a crossing of the opposite
                # edge forms a second branch ending on that zero edge.
                if len(zero_edges) == 1:
                    e = zero_edges[0]
                    opposite = (e + 2) % 4
                    a, b = edges[opposite]
                    if v[a] * v[b] < 0:
                        t = v[a] / (v[a] - v[b])
                        p = tuple(corners[a][j] + t * (corners[b][j] - corners[a][j]) for j in (0, 1))
                        c, d = edges[e]
                        q = tuple(corners[c][j] + t * (corners[d][j] - corners[c][j]) for j in (0, 1))
                        add(p, q)
                continue

            crossings = {}
            for e, (a, b) in enumerate(edges):
                if v[a] * v[b] < 0:
                    t = v[a] / (v[a] - v[b])
                    crossings[e] = tuple(corners[a][j] + t * (corners[b][j] - corners[a][j]) for j in (0, 1))
            # A zero corner participates only when its adjacent corners have
            # opposite signs; otherwise it is an isolated contour point.
            hits = list(crossings.values())
            for c in range(4):
                if v[c] == 0 and v[(c - 1) % 4] * v[(c + 1) % 4] < 0:
                    hits.append(corners[c])
            if len(hits) == 2:
                add(hits[0], hits[1])
            elif len(crossings) == 4:
                # Resolve a saddle by the bilinear value at the cell center;
                # on an exact tie, connect around corners 1 and 3.
                center = sum(v)
                if center == 0 or (center > 0) == (v[0] > 0):
                    pairs = ((0, 1), (2, 3))
                else:
                    pairs = ((0, 3), (1, 2))
                for a, b in pairs:
                    add(crossings[a], crossings[b])
    return result
