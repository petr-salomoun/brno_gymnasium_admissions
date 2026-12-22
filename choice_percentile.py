"""Cumulative admission rates at fixed midpoint Brno JPZ percentiles.

Percentiles use the empirical midpoint (less than + half tied) in the scored
central applicant cohort. SVG column cutoffs are the first *whole* score in
0..100 attaining the percentile; the CSV instead reports the first exact
observed central or supplied local score attaining it. P0 uses zero for both.
The cutoffs are explanatory: membership always uses the exact score itself.
"""

import csv
import html
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from pathlib import Path

from choice_heatmap import _color
from choice_profiles import _rank


PERCENTILES = (0, 25, 50, 60, 65, 70, 75, 80, 85, 90, 95)
LOCAL_NAMES = {
    "PORG Brno": "PORG Brno",
    "Jaroška — General": "Gymnázium třída Kapitána Jaroše — General",
    "Jaroška — Math": "Gymnázium třída Kapitána Jaroše — Math",
}
HIGHER = {"assigned_higher", "assigned_higher_elsewhere"}


def _score(value):
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _midpoint(reference, score):
    return 50 * (bisect_left(reference, score) + bisect_right(reference, score)) / len(reference)


def write_percentile(output, year, schools, applicants, local_programmes):
    """Write percentile CSV and SVG using central and optional local records.

    Local entries replace their pooled central school when supplied; unrelated
    programmes in the mapping are ignored. Missing scores never enter rates.
    """
    applicants = list(applicants)
    reference = sorted(s for score, _, _ in applicants if (s := _score(score)) is not None)
    local = {key: list(local_programmes[key]) for key in LOCAL_NAMES if key in local_programmes}
    observed = set(reference)
    for records in local.values():
        observed.update(s for score, _rank_value, _outcome in records if (s := _score(score)) is not None)
    observed = sorted(observed)

    listings = defaultdict(list)
    for score, choices, assigned_slot in applicants:
        score = _score(score)
        if score is None:
            continue
        assigned = _rank(assigned_slot)
        for key, slot, admitted, _reason in choices:
            slot = _rank(slot)
            if not admitted and assigned is not None and slot is not None and assigned < slot:
                continue
            listings[str(key)].append((score, bool(admitted)))

    groups = []
    has_porg = "PORG Brno" in local
    has_jaroska = any(key.startswith("Jaroška — ") for key in local)
    for key, school in schools.items():
        key = str(key)
        if key == "600006018" or (has_porg and key == "600013898") or (has_jaroska and key == "600013481"):
            continue
        groups.append((school["name"], "central pooled" if key == "600013481" else "central", listings[key]))
    for key, records in local.items():
        rows = []
        for score, _rank_value, outcome in records:
            score = _score(score)
            if score is not None and outcome not in HIGHER:
                rows.append((score, outcome == "assigned_here"))
        groups.append((LOCAL_NAMES[key], f"local: {key}", rows))
    def first_reaching(values, threshold):
        return next((value for value in values if _midpoint(reference, value) >= threshold), "")

    exact = {}
    whole = {}
    for threshold in PERCENTILES:
        exact[threshold] = 0 if threshold == 0 else first_reaching(observed, threshold) if reference else ""
        whole[threshold] = 0 if threshold == 0 else first_reaching(range(101), threshold) if reference else ""

    results = []
    for name, source, entries in groups:
        for threshold in PERCENTILES:
            selected = [(score, admitted) for score, admitted in entries
                        if reference and _midpoint(reference, score) >= threshold]
            numerator = sum(admitted for _, admitted in selected)
            denominator = len(selected)
            results.append({
                "year": year, "school": name, "percentile_threshold": threshold,
                "raw_min_exact_observed": exact[threshold], "numerator": numerator,
                "denominator": denominator, "pct": 100 * numerator / denominator if denominator else "",
                "source": source, "cohort_n": len(reference),
            })

    crossing_by_group = []
    for row_index in range(len(groups)):
        cells = [
            row for row in results[row_index * len(PERCENTILES):(row_index + 1) * len(PERCENTILES)]
            if row["denominator"] > 0
        ]
        first_high = next((row for row in cells if row["pct"] > 90), None)
        if first_high is None:
            crossing_by_group.append((None, "No >90% crossing"))
            continue
        lower = next((
            row for row in reversed(cells)
            if row["percentile_threshold"] < first_high["percentile_threshold"]
            and row["pct"] <= 90
        ), None)
        if lower is None:
            crossing_by_group.append((float(first_high["percentile_threshold"]), f'≤{first_high["percentile_threshold"]}'))
        else:
            x_low = lower["percentile_threshold"]
            x_high = first_high["percentile_threshold"]
            crossing = x_low + (90 - lower["pct"]) / (first_high["pct"] - lower["pct"]) * (x_high - x_low)
            crossing_by_group.append((crossing, f"≈{crossing:.1f}"))

    order = sorted(range(len(groups)), key=lambda index: (
        crossing_by_group[index][0] is None,
        -(crossing_by_group[index][0] or 0),
        groups[index][0].casefold(), groups[index][0], groups[index][1],
    ))
    groups = [groups[index] for index in order]
    crossing_by_group = [crossing_by_group[index] for index in order]
    results = [
        row
        for index in order
        for row in results[index * len(PERCENTILES):(index + 1) * len(PERCENTILES)]
    ]

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    fields = ("year", "school", "percentile_threshold", "raw_min_exact_observed",
              "numerator", "denominator", "pct", "source", "cohort_n")
    with (output / "admission_percentile_thresholds.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    label_w, cell_w, cell_h, top = 485, 88, 34, 125
    width = label_w + cell_w * len(PERCENTILES) + 20
    height = top + cell_h * len(groups) + 80
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<title id="title">Brno admission rates by JPZ percentile, {html.escape(str(year))}</title>',
        '<desc id="desc">Cumulative admission rates among reached scored applicants, at or above each midpoint percentile. Higher percentile is better. Empty cells have no observations.</desc>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#17212b}.title{font-size:20px;font-weight:bold}.row{font-size:12px}.head{font-size:12px;font-weight:bold}.cell{font-size:11px;font-weight:bold}.note{font-size:12px}</style>',
        f'<text class="title" x="20" y="30">Brno admission rates by JPZ percentile — {html.escape(str(year))}</text>',
        f'<text class="note" x="20" y="54">At or above each Brno JPZ percentile; reference n={len(reference)}. Cells: % assigned and assigned / not placed higher.</text>',
        '<text class="note" x="20" y="74">Raw cutoff below is the smallest whole score reaching the percentile; exact scores determine membership.</text>',
        f'<text class="head" x="330" y="113" text-anchor="end">School / track</text>',
        f'<text class="head" x="475" y="113" text-anchor="end">90% crossing</text>',
    ]
    for col, threshold in enumerate(PERCENTILES):
        x = label_w + col * cell_w + cell_w / 2
        cutoff = whole[threshold] if whole[threshold] != "" else "—"
        parts.append(f'<text class="head" x="{x}" y="96" text-anchor="middle">P{threshold}</text>')
        parts.append(f'<text class="note" x="{x}" y="113" text-anchor="middle">≥ {cutoff}</text>')
    for row_index, (name, source, _entries) in enumerate(groups):
        y = top + row_index * cell_h
        suffix = " [pooled]" if source == "central pooled" else ""
        parts.append(f'<text class="row" x="330" y="{y + 22}" text-anchor="end">{html.escape(str(name) + suffix)}</text>')
        parts.append(f'<text class="note" x="475" y="{y + 22}" text-anchor="end">{html.escape(crossing_by_group[row_index][1])}</text>')
        for col, threshold in enumerate(PERCENTILES):
            result = results[row_index * len(PERCENTILES) + col]
            x = label_w + col * cell_w
            if not result["denominator"]:
                parts.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cell_w - 4}" height="{cell_h - 4}" fill="#f2f2f2"/>')
                continue
            pct = result["pct"]
            detail = f'{name}, P{threshold}, {source}: {result["numerator"]}/{result["denominator"]} ({pct:.1f}%)'
            parts.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cell_w - 4}" height="{cell_h - 4}" rx="3" fill="{_color(pct)}"><title>{html.escape(detail)}</title></rect>')
            color = "#17212b" if pct < 62 else "#ffffff"
            parts.append(f'<text class="cell" x="{x + cell_w / 2}" y="{y + 22}" text-anchor="middle" style="fill:{color}">{pct:.0f}% · {result["numerator"]}/{result["denominator"]}</text>')
    parts.append(f'<text class="note" x="20" y="{top + cell_h * len(groups) + 30}">Red = 0%, gold = 50%, green = 100%. CSV raw cutoff uses exact observed scores, which may be fractional.</text>')
    parts.append('</svg>')
    (output / "admission_percentile_heatmap.svg").write_text("\n".join(parts), encoding="utf-8")
