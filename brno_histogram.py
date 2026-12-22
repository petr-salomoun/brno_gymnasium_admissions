#!/usr/bin/env python3
"""Build exact JPZ score-bin counts and SVGs from Brno exceedance data."""

import csv
import html
import math
from pathlib import Path


BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "comparison_2022_2026"
YEARS = (2024, 2025, 2026)
COLORS = {2024: "#4e79a7", 2025: "#f28e2b", 2026: "#59a14f"}
METRICS = ("jpz", "jpz_math", "jpz_czech")
METRIC_LABELS = {"jpz": "Combined JPZ", "jpz_math": "Mathematics", "jpz_czech": "Czech"}
MAX_SCORES = {"jpz": 100, "jpz_math": 50, "jpz_czech": 50}


def load_exceedance(metric):
    values = {}
    denominators = {}
    with (DATA_DIR / f"{metric}_exceedance.csv").open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            year = int(row["year"])
            threshold = int(row["threshold"])
            if year in YEARS:
                values[year, threshold] = int(row["count"])
                denominators[year] = int(row["denominator"])

    for year in YEARS:
        if year not in denominators or any(
            (year, threshold) not in values for threshold in range(MAX_SCORES[metric] + 1)
        ):
            raise ValueError(f"Missing denominator or threshold data for {metric} in {year}")
    return values, denominators


def derive_bins(values, denominators, metric):
    rows = []
    maximum = MAX_SCORES[metric]
    for year in YEARS:
        for lower in range(maximum):
            count = values[year, lower] - values[year, lower + 1]
            rows.append({
                "year": year,
                "lower": lower,
                "upper": lower + 1,
                "interval": f"[{lower},{lower + 1})",
                "count": count,
                "denominator": denominators[year],
                "percent": 100 * count / denominators[year],
                "is_singleton": "false",
            })
        rows.append({
            "year": year,
            "lower": maximum,
            "upper": maximum,
            "interval": f"{{{maximum}}}",
            "count": values[year, maximum],
            "denominator": denominators[year],
            "percent": 100 * values[year, maximum] / denominators[year],
            "is_singleton": "true",
        })
    return rows


def write_csv(rows, metric):
    with (DATA_DIR / f"{metric}_histogram.csv").open("w", newline="", encoding="utf-8") as output:
        fields = ("year", "lower", "upper", "interval", "count", "denominator", "percent", "is_singleton")
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "percent": f"{row['percent']:.6f}"})


def svg_text(x, y, text, *, size=12, anchor="middle", fill="#263238", weight="normal"):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}">{html.escape(str(text))}</text>'
    )


def write_svg(rows, metric):
    width, height = 1080, 670
    left, right, top = 78, 78, 110
    panel_h = 175
    plot_x = left
    plot_w = width - left - right
    bucket_count = MAX_SCORES[metric] + 1
    max_count = max(row["count"] for row in rows)
    y_max = max(1, math.ceil(max_count / 10) * 10)
    bar_w = plot_w / bucket_count
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff" />',
        svg_text(width / 2, 30, f"Brno {METRIC_LABELS[metric]} scores by year", size=22, weight="bold"),
        svg_text(width / 2, 52, "Count by score; exact integer buckets, with interval and cohort share in each bar tooltip.", size=12),
    ]

    for panel_index, year in enumerate(YEARS):
        plot_y = top + panel_index * panel_h
        plot_h = panel_h - 52
        year_rows = [row for row in rows if row["year"] == year]
        denominator = year_rows[0]["denominator"]
        parts.append(svg_text(plot_x, plot_y - 19, f"{year} (n={denominator:,})", anchor="start", size=14, weight="bold"))
        parts.append(svg_text(plot_x - 8, plot_y - 7, "Count", anchor="end", size=10))
        parts.append(svg_text(plot_x + plot_w + 8, plot_y - 7, "Cohort %", anchor="start", size=10))
        for tick in range(6):
            value = y_max * tick / 5
            y = plot_y + plot_h * (1 - tick / 5)
            parts.append(f'<line x1="{plot_x}" y1="{y:.1f}" x2="{plot_x + plot_w}" y2="{y:.1f}" stroke="#e1e5e8" />')
            parts.append(svg_text(plot_x - 8, y + 4, f"{value:.0f}", size=10, anchor="end", fill="#52606d"))
            parts.append(svg_text(plot_x + plot_w + 8, y + 4, f"{100 * value / denominator:.1f}%", size=10, anchor="start", fill="#52606d"))
        for row in year_rows:
            x = plot_x + row["lower"] * bar_w
            bar_h = plot_h * row["count"] / y_max
            title = (f"{year} · {row['interval']}: {row['count']} applicants, "
                     f"{row['percent']:.6f}% of cohort (n={row['denominator']})")
            parts.append(
                f'<rect x="{x + 0.5:.2f}" y="{plot_y + plot_h - bar_h:.2f}" width="{bar_w - 1:.2f}" '
                f'height="{bar_h:.2f}" fill="{COLORS[year]}"><title>{html.escape(title)}</title></rect>'
            )
        for score in range(0, MAX_SCORES[metric] + 1, 10):
            x = plot_x + (score + 0.5) * bar_w
            parts.append(svg_text(x, plot_y + plot_h + 16, score, size=10, fill="#52606d"))
        parts.append(f'<line x1="{plot_x}" y1="{plot_y + plot_h}" x2="{plot_x + plot_w}" y2="{plot_y + plot_h}" stroke="#66717a" />')

    parts.append(svg_text(width / 2, height - 16, f"Raw score (0–{MAX_SCORES[metric]})", size=12))
    parts.append("</svg>")
    (DATA_DIR / f"{metric}_histogram.svg").write_text("\n".join(parts) + "\n", encoding="utf-8")


def main():
    for metric in METRICS:
        values, denominators = load_exceedance(metric)
        rows = derive_bins(values, denominators, metric)
        write_csv(rows, metric)
        write_svg(rows, metric)


if __name__ == "__main__":
    main()
