"""Standalone SVG scatterplots for one school's aggregated exam outcomes."""

from html import escape
from math import sqrt
from pathlib import Path


def write_scatter(path, year, school, source, points, contour):
    """Write a square Czech-versus-maths score plot with count-scaled bubbles."""
    width, height = 850, 760
    left, top, size = 88, 125, 560
    right, bottom = left + size, top + size
    colors = {
        "assigned": "#218c5a",
        "not_assigned": "#c84b45",
        "higher": "#a5a9ad",
    }
    labels = {
        "assigned": "Assigned",
        "not_assigned": "Not assigned",
        "higher": "Higher preference",
    }

    def sx(value):
        return left + float(value) * size / 50

    def sy(value):
        return bottom - float(value) * size / 50

    def text(value):
        return escape(str(value), quote=True)

    totals = {outcome: sum(count for _, _, kind, count in points if kind == outcome)
              for outcome in colors}
    subtitle = (
        "Estimated 50% among reached (not official)"
        if contour
        else "Estimated 50% among reached (not official): insufficient supported crossing"
    )
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{left}" y="38" font-family="sans-serif" font-size="24" font-weight="bold">{text(school)} — {text(year)}</text>',
        f'<text x="{left}" y="67" font-family="sans-serif" font-size="14" fill="#444">{text(subtitle)}</text>',
        f'<text x="{left}" y="91" font-family="sans-serif" font-size="12" fill="#666">Source: {text(source)}</text>',
    ]

    # Grid and numeric axes use the same score scale in both directions.
    for tick in range(0, 51, 10):
        x, y = sx(tick), sy(tick)
        parts.extend([
            f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{bottom}" stroke="#e5e7e9"/>',
            f'<line x1="{left}" y1="{y:.2f}" x2="{right}" y2="{y:.2f}" stroke="#e5e7e9"/>',
            f'<text x="{x:.2f}" y="{bottom + 22}" text-anchor="middle" font-family="sans-serif" font-size="12">{tick}</text>',
            f'<text x="{left - 12}" y="{y + 4:.2f}" text-anchor="end" font-family="sans-serif" font-size="12">{tick}</text>',
        ])
    parts.extend([
        f'<rect x="{left}" y="{top}" width="{size}" height="{size}" fill="none" stroke="#555"/>',
        f'<text x="{left + size / 2}" y="{bottom + 53}" text-anchor="middle" font-family="sans-serif" font-size="14">Czech score (0–50)</text>',
        f'<text x="24" y="{top + size / 2}" text-anchor="middle" transform="rotate(-90 24 {top + size / 2})" font-family="sans-serif" font-size="14">Maths score (0–50)</text>',
    ])

    if contour:
        path_data = " ".join(
            f"M {sx(x1):.2f},{sy(y1):.2f} L {sx(x2):.2f},{sy(y2):.2f}"
            for x1, y1, x2, y2 in contour
        )
        parts.append(f'<path d="{path_data}" fill="none" stroke="#202428" stroke-width="3" stroke-linejoin="round"/>')
        parts.append(f'<text x="{left + 10}" y="{top + 20}" font-family="sans-serif" font-size="12" fill="#202428">Estimated 50% contour</text>')

    # Larger bubbles go first so exact-coordinate overlaps remain visible as
    # concentric, outlined markers without moving any score coordinates.
    for czech, maths, outcome, count in sorted(points, key=lambda point: point[3], reverse=True):
        color = colors.get(outcome, "#777777")
        radius = sqrt(max(0, float(count))) * 2.2
        label = labels.get(outcome, str(outcome))
        title = f"Czech {czech}, maths {maths}; {label}; count {count}"
        stroke = "#60656a" if outcome == "higher" else color
        parts.append(
            f'<circle cx="{sx(czech):.2f}" cy="{sy(maths):.2f}" r="{radius:.2f}" '
            f'fill="{color}" fill-opacity="0.58" stroke="{stroke}" stroke-width="1.7">'
            f'<title>{text(title)}</title></circle>'
        )

    legend_x, legend_y = 680, 148
    parts.append(f'<text x="{legend_x}" y="{legend_y}" font-family="sans-serif" font-size="15" font-weight="bold">Outcome</text>')
    for index, outcome in enumerate(colors):
        y = legend_y + 27 + index * 28
        parts.extend([
            f'<circle cx="{legend_x + 8}" cy="{y - 5}" r="7" fill="{colors[outcome]}" fill-opacity="0.65" stroke="{colors[outcome]}"/>',
            f'<text x="{legend_x + 22}" y="{y}" font-family="sans-serif" font-size="12">{text(labels[outcome])} ({totals[outcome]})</text>',
        ])
    parts.extend([
        f'<line x1="{legend_x}" y1="{legend_y + 122}" x2="{legend_x + 28}" y2="{legend_y + 122}" stroke="#202428" stroke-width="3"/>',
        f'<text x="{legend_x + 35}" y="{legend_y + 126}" font-family="sans-serif" font-size="12">50% contour</text>',
        f'<text x="{legend_x}" y="{legend_y + 164}" font-family="sans-serif" font-size="13" font-weight="bold">Bubble area = count</text>',
    ])
    for index, count in enumerate((1, 10, 50)):
        x = legend_x + 17 + index * 58
        radius = sqrt(count) * 2.2
        y = legend_y + 204
        parts.extend([
            f'<circle cx="{x}" cy="{y}" r="{radius:.2f}" fill="#8b9095" fill-opacity="0.45" stroke="#60656a"/>',
            f'<text x="{x}" y="{y + 26}" text-anchor="middle" font-family="sans-serif" font-size="11">{count}</text>',
        ])
    parts.append('</svg>')
    Path(path).write_text("\n".join(parts) + "\n", encoding="utf-8")
