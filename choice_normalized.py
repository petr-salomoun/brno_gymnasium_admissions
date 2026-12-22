"""Compare local published standing with JPZ-only standing in the same pool.

Percentile standings are empirical midpoint CDFs, not admission probabilities.
Only rows with both a valid score and an explicit numeric rank enter the local
pool; the third source field is deliberately not interpreted as an assignment.
"""

from bisect import bisect_left, bisect_right
import csv
import html
import math
from pathlib import Path
from statistics import mean


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _midpoint(sorted_values, value):
    """Empirical midpoint CDF, including for values outside the sample."""
    return 50 * (bisect_left(sorted_values, value) + bisect_right(sorted_values, value)) / len(sorted_values)


def _isotonic(points):
    """PAVA on score groups, weighted by their number of observations."""
    grouped = {}
    for score, standing in points:
        grouped.setdefault(score, []).append(standing)
    blocks = []
    for score, values in sorted(grouped.items()):
        blocks.append([sum(values), len(values), [score]])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            right = blocks.pop()
            left = blocks.pop()
            blocks.append([left[0] + right[0], left[1] + right[1], left[2] + right[2]])
    return {score: total / count for total, count, scores in blocks for score in scores}


def _color(shift):
    # Fixed diverging scale, with a neutral center and saturated ends.
    t = max(-1, min(1, shift / 25))
    center = (245, 245, 242)
    end = (178, 52, 48) if t < 0 else (48, 132, 91)
    return '#%02x%02x%02x' % tuple(round(a + abs(t) * (b - a)) for a, b in zip(center, end))


def _escape(value):
    # XML 1.0 disallows control characters even when escaped.
    text = ''.join(c for c in str(value) if c in '\t\n\r' or 0x20 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
    return html.escape(text)


def write_normalized(output: Path, year: int, global_scores: list[float],
                     programmes: dict[str, list[tuple[float | None, int | None, str]]]) -> None:
    """Write normalized_rank.csv and normalized_heatmap.svg in output.

    Each programme has ten rows, including empty bands. If the official cohort
    is unavailable, band counts and statistics are blank, rather than zero.
    Source and paired counts remain available in every programme row.
    """
    cohort = sorted(score for score in global_scores if _number(score) and 0 <= score <= 100)
    rows = []
    for name, source in programmes.items():
        paired = [(score, rank) for score, rank, _ in source
                  if _number(score) and 0 <= score <= 100 and _number(rank)]
        scores = sorted(score for score, _ in paired)
        ranks = sorted(-rank for _, rank in paired)
        points = [(score, _midpoint(ranks, -rank)) for score, rank in paired]
        fit = _isotonic(points)
        bands = [[] for _ in range(10)]
        if cohort:
            for score, published in points:
                global_standing = _midpoint(cohort, score)
                band = min(9, int(global_standing // 10))
                bands[band].append((global_standing, published, _midpoint(scores, score), fit[score]))
        for index, values in enumerate(bands):
            n = len(values) if cohort else None
            averages = [mean(column) for column in zip(*values)] if values else [None] * 4
            global_mean, local_mean, jpz_mean, fit_mean = averages
            rows.append({
                'year': year, 'programme': name, 'band_low': index * 10,
                'band_high': (index + 1) * 10, 'source_n': len(source),
                'paired_n': len(paired), 'cohort_n': len(cohort), 'n': n,
                'small_n': n < 10 if n is not None else None,
                'mean_global': global_mean, 'mean_observed_local': local_mean,
                'mean_jpz_only_local': jpz_mean,
                'observed_shift': local_mean - jpz_mean if values else None,
                'mean_fit_local': fit_mean,
                'status': 'ok' if values else 'empty_band' if cohort else 'cohort_unavailable',
            })

    fields = ('year', 'programme', 'band_low', 'band_high', 'source_n', 'paired_n',
              'cohort_n', 'n', 'small_n', 'mean_global', 'mean_observed_local',
              'mean_jpz_only_local', 'observed_shift', 'mean_fit_local', 'status')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'normalized_rank.csv').open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        if rows:
            writer.writerows(rows)
        else:
            writer.writerow({'year': year, 'cohort_n': len(cohort), 'status': 'no_programmes'})
    _write_svg(output / 'normalized_heatmap.svg', year, programmes, cohort, rows)


def _write_svg(path, year, programmes, cohort, rows):
    cell_w, cell_h, top = 112, 64, 162
    label_w = max(240, max((len(str(name)) for name in programmes), default=0) * 8 + 30)
    width = max(1050, label_w + 10 * cell_w + 22)
    height = top + max(1, len(programmes)) * cell_h + 100
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'<title id="title">{year} normalized local standings</title>',
        '<desc id="desc">Cells show fitted local standing, observed shift and count by global JPZ percentile band. Empty cells have no observations.</desc>',
        '<style>text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;fill:#202b36}.head{font-size:15px;font-weight:650}.row{font-size:13px}.cell{font-size:12px;font-weight:600}.note{font-size:13px;fill:#45515e}</style>',
        '<rect width="100%" height="100%" fill="#fff"/>',
        f'<text class="head" x="22" y="27">{year} published standing vs JPZ-only standing</text>',
        '<text class="note" x="22" y="50">Shift = observed published standing minus JPZ-only standing, in the same paired ranked pool.</text>',
        '<text class="note" x="22" y="70">Brno official year cohort, not national; standings and shifts are not admission probabilities.</text>',
        '<text class="note" x="22" y="90">Cell: fitted local standing / observed shift / n. * means n &lt; 10; interpret small samples cautiously.</text>',
        f'<text class="head" x="{label_w}" y="116">Global Brno JPZ percentile band (higher is better)</text>',
        f'<text class="head" x="22" y="145">Programme</text>',
    ]
    for i in range(10):
        label = f'{10*i}–{10*(i+1)}' + (']' if i == 9 else ')')
        parts.append(f'<text class="row" x="{label_w + (i + .5) * cell_w}" y="145" text-anchor="middle">[{label}</text>')
    if not programmes:
        parts.append(f'<text class="row" x="22" y="{top + 28}">Unavailable: no programmes provided.</text>')
    for row_index, name in enumerate(programmes):
        y = top + row_index * cell_h
        parts.append(f'<text class="row" x="22" y="{y + 27}">{_escape(name)}</text>')
        parts.append(f'<text class="note" x="22" y="{y + 47}">paired n={rows[row_index * 10]["paired_n"]}; source n={rows[row_index * 10]["source_n"]}</text>')
        for i, row in enumerate(rows[row_index * 10:row_index * 10 + 10]):
            x = label_w + i * cell_w
            n = row['n']
            fill = _color(row['observed_shift']) if n else '#f4f6f8'
            parts.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cell_w - 4}" height="{cell_h - 4}" rx="3" fill="{fill}" stroke="#d5dbe0"/>')
            if n:
                text_color = '#fff' if abs(row['observed_shift']) >= 16 else '#202b36'
                parts.append(f'<text class="cell" x="{x + cell_w / 2}" y="{y + 23}" text-anchor="middle" style="fill:{text_color}">Fit {row["mean_fit_local"]:.1f}</text>')
                parts.append(f'<text class="cell" x="{x + cell_w / 2}" y="{y + 42}" text-anchor="middle" style="fill:{text_color}">Δ {row["observed_shift"]:+.1f} · n={n}{"*" if n < 10 else ""}</text>')
            else:
                label = 'Unavailable' if n is None else 'n=0*'
                parts.append(f'<text class="cell" x="{x + cell_w / 2}" y="{y + 35}" text-anchor="middle">{label}</text>')
    footer = top + max(1, len(programmes)) * cell_h + 24
    parts.append(f'<text class="note" x="22" y="{footer}">Shift color: −25 or less (red) · 0 (neutral) · +25 or more (green), in standing points.</text>')
    if not cohort:
        parts.append(f'<text class="note" x="22" y="{footer + 22}">Unavailable: no valid official cohort scores; bands cannot be calculated.</text>')
    parts.append('</svg>')
    path.write_text('\n'.join(parts) + '\n', encoding='utf-8')
