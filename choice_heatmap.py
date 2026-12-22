"""Build cumulative admission-threshold data and a standalone SVG heatmap."""

import csv
import html
from pathlib import Path


THRESHOLDS = (0, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90)
SCORED_TIERS = (
    "0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34",
    "35-39", "40-44", "45-49", "50-54", "55-59", "60-64",
    "65-69", "70-74", "75-79", "80-84", "85-89", "90-94", "95-100",
)
Z_95 = 1.959963984540054


def _wilson(successes: int, total: int) -> tuple[float, float]:
    proportion = successes / total
    denominator = 1 + Z_95**2 / total
    center = (proportion + Z_95**2 / (2 * total)) / denominator
    margin = Z_95 * ((proportion * (1 - proportion) / total + Z_95**2 / (4 * total**2)) ** 0.5) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def _tier_at_least(tier: str, threshold: int) -> bool:
    return tier != "missing" and int(tier.split("-", 1)[0]) >= threshold


def _color(percent: float) -> str:
    """Interpolate a perceptually clear red-to-green scale."""
    stops = ((0, (178, 52, 48)), (50, (242, 205, 91)), (100, (48, 132, 91)))
    for (low, color_a), (high, color_b) in zip(stops, stops[1:]):
        if percent <= high:
            fraction = (percent - low) / (high - low)
            rgb = tuple(round(a + (b - a) * fraction) for a, b in zip(color_a, color_b))
            return "#%02x%02x%02x" % rgb
    return "#30845b"


def write_heatmap(output: Path, year: int = 2026) -> None:
    """Write admission_thresholds.csv and admission_heatmap.svg to output dir."""
    data_dir = Path(output)
    score_rows = _read_csv(data_dir / "score_tiers.csv")
    score_any = [row for row in score_rows if row["slot"] == "any"]

    # Keep the source ordering, substituting optional local evidence where available.
    school_order: list[tuple[str, str]] = []
    for row in score_any:
        key = row["REDIZO"]
        if not any(existing == key for existing, _ in school_order):
            school_order.append((key, row["school"]))

    rows_by_school: list[dict[str, object]] = []
    for key, name in school_order:
        if key in {"600006018", "600013898"} and (key == "600006018" or (data_dir / "porg_local.csv").exists()):
            porg_path = data_dir / "porg_local.csv"
            if porg_path.exists():
                rows_by_school.append(_local_porg(_read_csv(porg_path)))
            # This workbook key combines campuses, so do not report it as PORG.
        elif key == "600013481":
            jaroska_path = data_dir / "jaroska_local.csv"
            if jaroska_path.exists():
                local = _read_csv(jaroska_path)
                rows_by_school.extend(_local_jaroska(local, "General"))
                rows_by_school.extend(_local_jaroska(local, "Math"))
            else:
                tiers: dict[str, tuple[int, int]] = {}
                for row in score_any:
                    if row["REDIZO"] != key:
                        continue
                    assigned = int(row["assigned_here"])
                    reached = int(row["reached"])
                    if not 0 <= assigned <= reached:
                        raise ValueError(
                            f"Invalid assigned/reached counts for {key} {row['tier']}: "
                            f"{assigned}/{reached}"
                        )
                    tiers[row["tier"]] = (assigned, reached)
                rows_by_school.append({
                    "school": name,
                    "source": "score_tiers.csv (pooled)",
                    "local": False,
                    "pooled": True,
                    "tiers": tiers,
                })
        else:
            tiers: dict[str, tuple[int, int]] = {}
            for row in score_any:
                if row["REDIZO"] != key:
                    continue
                assigned = int(row["assigned_here"])
                reached = int(row["reached"])
                if not 0 <= assigned <= reached:
                    raise ValueError(
                        f"Invalid assigned/reached counts for {key} {row['tier']}: "
                        f"{assigned}/{reached}"
                    )
                tiers[row["tier"]] = (assigned, reached)
            rows_by_school.append({
                "school": name,
                "source": "score_tiers.csv",
                "local": False,
                "tiers": tiers,
            })

    results: list[dict[str, object]] = []
    for school in rows_by_school:
        for threshold in THRESHOLDS:
            selected = [
                school["tiers"].get(tier, (0, 0))
                for tier in SCORED_TIERS if _tier_at_least(tier, threshold)
            ]
            numerator = sum(admitted for admitted, _ in selected)
            denominator = sum(not_displaced for _, not_displaced in selected)
            pct = numerator / denominator * 100 if denominator else None
            lower, upper = _wilson(numerator, denominator) if denominator else (None, None)
            results.append({
                "school": school["school"], "threshold": threshold,
                "numerator": numerator, "denominator": denominator,
                "pct": pct, "wilson_lower": lower * 100 if lower is not None else None,
                "wilson_upper": upper * 100 if upper is not None else None,
                "source": school["source"],
            })

    crossing_by_school: dict[str, tuple[int | None, float | None, bool]] = {}
    for school in rows_by_school:
        name = str(school["school"])
        cells = [
            row for row in results
            if row["school"] == name and int(row["denominator"]) > 0
        ]
        first_high = next((
            row for row in cells
            if int(row["numerator"]) / int(row["denominator"]) > 0.9
        ), None)
        if first_high is None:
            crossing_by_school[name] = (None, None, False)
            continue

        first_threshold = int(first_high["threshold"])
        lower = next((
            row for row in reversed(cells)
            if int(row["threshold"]) < first_threshold
            and int(row["numerator"]) / int(row["denominator"]) <= 0.9
        ), None)
        if lower is None:
            crossing_by_school[name] = (first_threshold, float(first_threshold), False)
        else:
            x_low = int(lower["threshold"])
            x_high = first_threshold
            y_low = int(lower["numerator"]) / int(lower["denominator"]) * 100
            y_high = int(first_high["numerator"]) / int(first_high["denominator"]) * 100
            crossing = x_low + (90 - y_low) / (y_high - y_low) * (x_high - x_low)
            crossing_by_school[name] = (first_threshold, crossing, True)
    rows_by_school.sort(key=lambda school: (
        crossing_by_school[str(school["school"])][1] is None,
        -(crossing_by_school[str(school["school"])][1] or 0),
        str(school["school"]).casefold(),
    ))
    school_order = {str(school["school"]): index for index, school in enumerate(rows_by_school)}
    results.sort(key=lambda row: (
        school_order[str(row["school"])], int(row["threshold"])
    ))

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "admission_thresholds.csv"
    fields = ("school", "threshold", "numerator", "denominator", "pct",
              "wilson_lower", "wilson_upper", "source")
    with csv_path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        for row in results:
            writer.writerow({key: ("" if value is None else value) for key, value in row.items()})

    svg_path = output / "admission_heatmap.svg"
    _write_svg(svg_path, rows_by_school, results, crossing_by_school, year=year)


def _local_porg(rows: list[dict[str, str]]) -> dict[str, object]:
    tiers = {
        row["tier"]: (int(row["assigned_here"]), int(row["not_displaced"]))
        for row in rows if row["tier"] in SCORED_TIERS
    }
    return {"school": "PORG Brno", "source": "porg_local.csv",
            "local": True, "tiers": tiers}


def _local_jaroska(rows: list[dict[str, str]], track: str) -> list[dict[str, object]]:
    tiers = {
        row["tier"]: (int(row["assigned_here"]), int(row["not_displaced"]))
        for row in rows if row["track"] == track and row["tier"] in SCORED_TIERS
    }
    return [{"school": f"Gymnázium třída Kapitána Jaroše — {track}",
             "source": f"jaroska_local.csv, {track} track",
             "local": True, "tiers": tiers}]


def _write_svg(
    path: Path,
    schools: list[dict[str, object]],
    results: list[dict[str, object]],
    crossing_by_school: dict[str, tuple[int | None, float | None, bool]],
    year: int = 2026,
) -> None:
    cell_w, cell_h, label_w, top, bottom = 76, 35, 465, 120, 74
    width = label_w + cell_w * len(THRESHOLDS) + 30
    height = top + cell_h * len(schools) + bottom
    by_school_threshold = {(row["school"], row["threshold"]): row for row in results}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" '
        f'fill="#202b36" '
        f'viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'<title id="title">{year} cumulative admission outcomes by score threshold</title>',
        '<desc id="desc">For each school or local track and minimum five-point score tier, '
        'the share assigned there among scored applicants not placed higher. Cells show '
        'percent and admitted over denominator. Blank cells have no observations. '
        'Some rows may use optional local data.</desc>',
        '<style>text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif}'
        '.head{font-size:13px;font-weight:650}.row{font-size:12px}.cell{font-size:10px;font-weight:600}'
        '.threshold{font-size:11px;font-weight:650}.note{font-size:12px;fill:#45515e}</style>',
        f'<rect width="100%" height="100%" fill="#fff"/>',
        f'<text class="head" x="22" y="27">Cumulative {year} assignments among scored applicants not placed higher</text>',
        f'<text class="note" x="22" y="49">Observed {year} outcomes only — not a forecast. Threshold = minimum score tier (≥); each band is counted once.</text>',
        '<text class="note" x="22" y="68">Hardest first: higher interpolated JPZ at 90%. Unranked rows never exceed 90%.</text>',
        f'<text class="head" x="{label_w - 155}" y="98" text-anchor="end">School / track</text>',
        f'<text class="head" x="{label_w - 10}" y="98" text-anchor="end">90% crossing</text>',
    ]
    for index, threshold in enumerate(THRESHOLDS):
        x = label_w + index * cell_w + cell_w / 2
        label = "≥0" if threshold == 0 else f"≥{threshold}"
        parts.append(f'<text class="head" x="{x}" y="98" text-anchor="middle">{label}</text>')
    for row_index, school in enumerate(schools):
        y = top + row_index * cell_h
        suffix = "  [pooled]" if school.get("pooled") else ""
        school_label = str(school["school"]) + suffix
        parts.append(f'<text class="row" x="{label_w - 155}" y="{y + 22}" text-anchor="end">{html.escape(school_label)}</text>')
        first_threshold, crossing, bracketed = crossing_by_school[str(school["school"])]
        if first_threshold is None:
            threshold_label = "No &gt;90% crossing"
        elif bracketed:
            threshold_label = f"≈{crossing:.1f}"
        else:
            threshold_label = f"≤{first_threshold}"
        parts.append(f'<text class="threshold" x="{label_w - 10}" y="{y + 22}" text-anchor="end">{threshold_label}</text>')
        for column, threshold in enumerate(THRESHOLDS):
            result = by_school_threshold[(school["school"], threshold)]
            x = label_w + column * cell_w
            denominator = int(result["denominator"])
            if not denominator:
                parts.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cell_w - 4}" height="{cell_h - 4}" rx="3" fill="#f4f6f8" stroke="#d5dbe0"/>')
                continue
            percent = float(result["pct"])
            fill = _color(percent)
            text_color = "#17212b" if percent < 62 else "#ffffff"
            label = f"{percent:.0f}% · {result['numerator']}/{denominator}"
            parts.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cell_w - 4}" height="{cell_h - 4}" rx="3" fill="{fill}" stroke="#ffffff"><title>{html.escape(str(school["school"]))}, ≥{threshold}: {result["numerator"]}/{denominator} ({percent:.1f}%)</title></rect>')
            parts.append(f'<text class="cell" x="{x + cell_w / 2}" y="{y + 22}" text-anchor="middle" fill="{text_color}">{label}</text>')
    legend_y = top + cell_h * len(schools) + 28
    parts.extend([
        f'<text class="note" x="22" y="{legend_y}">Color: 0% (red) → 50% (gold) → 100% (green)</text>',
        f'<text class="note" x="22" y="{legend_y + 20}">Wilson 95% bounds are included in admission_thresholds.csv.</text>',
        '</svg>',
    ])
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
