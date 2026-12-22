"""Plot raw JPZ score exceedance among Brno K/81 applicants, not admits."""

import csv
from bisect import bisect_left
from pathlib import Path

import brno_data


OUTPUT = Path(__file__).resolve().parent / "comparison_2022_2026"
YEARS = (2024, 2025, 2026)
STYLES = {
    2024: ("#1565a0", ""),
    2025: ("#b34c24", "10 5"),
    2026: ("#42762b", "3 5"),
}


def load_cohorts():
    cohorts = {}
    for year in YEARS:
        _, applicants = brno_data.load(year=year)
        scores = sorted(score for score, _choices, _assigned in applicants if score is not None)
        if not scores:
            raise ValueError(f"No scored applicants for {year}")
        cohorts[year] = scores
    return cohorts


def make_rows(cohorts, max_score=100):
    rows = []
    for year, scores in cohorts.items():
        for threshold in range(max_score + 1):
            count = len(scores) - bisect_left(scores, threshold)
            rows.append((year, threshold, len(scores), count, 100 * count / len(scores)))
    return rows


def write_svg(path, rows, share, max_score=100, label="JPZ score",
              highlight_thresholds=(70, 75, 80)):
    # Reserve space beneath the plot for exact tail values at selected thresholds.
    left, top, width, height = 100, 175, 930, 390
    bottom = top + height
    ymax = 100 if share else ((max(row[2] for row in rows) + 199) // 200) * 200
    ystep = 20 if share else ymax // 8

    def x_pos(value):
        return left + width * value / max_score

    def y_pos(value):
        return bottom - height * value / ymax

    by_year = {year: [row for row in rows if row[0] == year] for year in YEARS}
    title = "Share of scored applicants" if share else "Number of scored applicants"
    unit = "% of scored cohort" if share else "Applicants"
    low, middle, high = highlight_thresholds
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="790" viewBox="0 0 1100 790" role="img" aria-labelledby="title desc">',
        f'<title id="title">{label} exceedance: {title}</title>',
        f'<desc id="desc">Brno K/81 applicants, not admits. Curves show {label.lower()} scores greater than or equal to each threshold; denominators are scored applicants in each year. The {low} to {high} point band is highlighted.</desc>',
        '<rect width="1100" height="790" fill="white"/>',
        '<g font-family="Arial, sans-serif" fill="#202833">',
        f'<text x="100" y="38" font-size="25" font-weight="bold">{label} exceedance — {title}</text>',
        '<text x="100" y="65" font-size="16">Brno K/81 applicants, not admits · raw score ≥ threshold · scored applicants only</text>',
        f'<rect x="{x_pos(low):.1f}" y="{top}" width="{x_pos(high) - x_pos(low):.1f}" height="{height}" fill="#f7edc1"/>',
        f'<text x="{x_pos(middle):.1f}" y="{top + 17}" text-anchor="middle" font-size="12" fill="#75662d">{low}–{high}</text>',
        f'<text x="{left}" y="{top - 12}" font-size="14">{unit}</text>',
    ]
    for year, x in zip(YEARS, (100, 410, 720)):
        color, dash = STYLES[year]
        denominator = by_year[year][0][2]
        parts.append(f'<line x1="{x}" y1="105" x2="{x + 42}" y2="105" stroke="{color}" stroke-width="3" stroke-dasharray="{dash}"/>')
        parts.append(f'<text x="{x + 50}" y="110" font-size="16">{year} (n={denominator:,})</text>')

    for value in range(0, ymax + 1, ystep):
        y = y_pos(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + width}" y2="{y:.1f}" stroke="#dde2e7"/>')
        parts.append(f'<text x="{left - 12}" y="{y + 5:.1f}" text-anchor="end" font-size="13">{value:,}</text>')
    tick_step = max_score // 10
    for value in range(0, max_score + 1, tick_step):
        x = x_pos(value)
        parts.append(f'<line x1="{x:.1f}" y1="{bottom}" x2="{x:.1f}" y2="{bottom + 6}" stroke="#374151"/>')
        parts.append(f'<text x="{x:.1f}" y="{bottom + 24}" text-anchor="middle" font-size="14">{value}</text>')
    parts.append(f'<path d="M {left} {top} V {bottom} H {left + width}" fill="none" stroke="#374151"/>')
    parts.append(f'<text x="{left + width / 2}" y="{bottom + 49}" text-anchor="middle" font-size="16">Raw {label.lower()} threshold (0–{max_score})</text>')

    for year in YEARS:
        color, dash = STYLES[year]
        points = by_year[year]
        coords = " ".join(f'{x_pos(row[1]):.1f},{y_pos(row[4] if share else row[3]):.1f}' for row in points)
        parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3" stroke-dasharray="{dash}"/>')
        for threshold in highlight_thresholds:
            row = points[threshold]
            parts.append(f'<circle cx="{x_pos(threshold):.1f}" cy="{y_pos(row[4] if share else row[3]):.1f}" r="4" fill="{color}" stroke="white" stroke-width="1"/>')

    parts.append(f'<text x="100" y="655" font-size="15" font-weight="bold">Highlighted thresholds ({label.lower()} ≥ x)</text>')
    for x, heading in zip((100, 510, 700, 890), ("Year (denominator)", *(f"≥ {value}" for value in highlight_thresholds))):
        parts.append(f'<text x="{x}" y="680" font-size="14" font-weight="bold">{heading}</text>')
    for index, year in enumerate(YEARS):
        y = 705 + index * 23
        points = by_year[year]
        color, _ = STYLES[year]
        parts.append(f'<text x="100" y="{y}" font-size="14" fill="{color}">{year} (n={points[0][2]:,})</text>')
        for x, threshold in zip((510, 700, 890), highlight_thresholds):
            row = points[threshold]
            value = f'{row[4]:.1f}%' if share else f'{row[3]:,}'
            parts.append(f'<text x="{x}" y="{y}" font-size="14" fill="{color}">{value}</text>')
    parts.append('</g></svg>')
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main():
    cohorts = {"total": {}, "math": {}, "czech": {}}
    for year in YEARS:
        subject_scores = []
        _, applicants = brno_data.load(year=year, subject_scores=subject_scores)
        scored = [score for score, _choices, _assigned in applicants if score is not None]
        if not scored:
            raise ValueError(f"No scored applicants for {year}")
        cohorts["total"][year] = sorted(scored)
        cohorts["czech"][year] = sorted(czech for czech, _math in subject_scores)
        cohorts["math"][year] = sorted(math for _czech, math in subject_scores)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    outputs = (
        ("jpz", cohorts["total"], 100, "JPZ score", (70, 75, 80)),
        ("jpz_math", cohorts["math"], 50, "Math score", (35, 38, 40)),
        ("jpz_czech", cohorts["czech"], 50, "Czech score", (35, 38, 40)),
    )
    for prefix, series, max_score, label, highlights in outputs:
        rows = make_rows(series, max_score=max_score)
        with (OUTPUT / f"{prefix}_exceedance.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("year", "threshold", "denominator", "count", "share_percent"))
            writer.writerows((year, threshold, denominator, count, f"{share:.6f}")
                             for year, threshold, denominator, count, share in rows)
        write_svg(OUTPUT / f"{prefix}_exceedance_count.svg", rows, share=False,
                  max_score=max_score, label=label, highlight_thresholds=highlights)
        write_svg(OUTPUT / f"{prefix}_exceedance_share.svg", rows, share=True,
                  max_score=max_score, label=label, highlight_thresholds=highlights)


if __name__ == "__main__":
    main()
