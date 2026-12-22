"""Descriptive 2024–26 K/81 trends; run with the dependencies of brno_data.

Each applicant is one workbook row. Official totals count Brno track records,
including shared REDIZO campuses; strict cohorts are those returned by load().
The loader excludes the shared PORG REDIZO without a proxy; the distinct
2025 Brno PORG key is included in that year's strict cohort.
The matched cohort lists at least one of the ten identifiable common schools.
Jaroška tracks are pooled. P10 is the linear empirical quantile of scored
assignments, not a guarantee or an admission threshold.

Percentiles use linear interpolation between distinct scores and their tie
midpercentiles; the end segments are extrapolated when necessary, so the
forward and inverse functions remain inverses. Decomposition is descriptive,
not a causal estimate of examination difficulty or school selectivity.
"""

import csv
from bisect import bisect_right
from collections import Counter
from pathlib import Path

from brno_data import load


YEARS = (2024, 2025, 2026)
OUTPUT = Path(__file__).resolve().parent / "comparison_2022_2026"


def quantile(values, p):
    values = sorted(values)
    if not values:
        return None
    index = (len(values) - 1) * p
    left = int(index)
    right = min(left + 1, len(values) - 1)
    return values[left] + (values[right] - values[left]) * (index - left)


def interpolate(xs, ys, value):
    if len(xs) < 2:
        raise ValueError("At least two distinct scores are needed for interpolation")
    i = max(0, min(bisect_right(xs, value) - 1, len(xs) - 2))
    return ys[i] + (ys[i + 1] - ys[i]) * (value - xs[i]) / (xs[i + 1] - xs[i])


def distribution(values):
    counts = Counter(values)
    scores = sorted(counts)
    n = len(values)
    below = 0
    midpoints = []
    for score in scores:
        midpoints.append(100 * (below + counts[score] / 2) / n)
        below += counts[score]
    if len(scores) < 2:
        raise ValueError("At least two distinct scores are needed for percentile mapping")
    return scores, midpoints


def totals(schools, keys):
    return (
        sum(schools[k]["capacity"] for k in keys),
        sum(schools[k]["track_apps"] for k in keys),
        sum(t["first"] for k in keys for t in schools[k]["tracks"]),
    )


def write_csv(name, rows):
    with (OUTPUT / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    data = {}
    for year in YEARS:
        national = {}
        schools, applicants = load(year=year, national_stats=national)
        data[year] = (schools, applicants, national)

    common = set.intersection(*(
        {k for k, s in data[y][0].items() if s["municipalities"] == ["Brno"]}
        for y in YEARS
    ))
    if len(common) != 10:
        raise ValueError(f"Expected 10 identifiable common institutions, got {len(common)}")

    cohort_rows, school_rows = [], []
    distributions = {}
    school_index = {}
    for year in YEARS:
        schools, applicants, national = data[year]
        matched = [a for a in applicants if any(c[0] in common for c in a[1])]
        national_scores = national["scores"]
        strict_scores = [score for score, _, _ in applicants if score is not None]
        matched_scores = [score for score, _, _ in matched if score is not None]
        national_dist = distribution(national_scores)
        matched_dist = distribution(matched_scores)
        distributions[year] = national_dist
        official_cap, official_apps, official_first = totals(schools, schools)
        cap, apps, first = totals(schools, common)
        row = {
            "year": year,
            "national_unique_applicants": national["applicants"],
            "national_scored": len(national_scores),
        }
        for label, scores in (("national", national_scores), ("brno_strict", strict_scores)):
            if label == "brno_strict":
                row["brno_strict_unique_applicants"] = len(applicants)
                row["brno_strict_scored"] = len(scores)
            for p in (25, 50, 75, 90):
                row[f"{label}_raw_p{p}"] = quantile(scores, p / 100)
        row.update({
            "official_all_brno_capacity": official_cap,
            "official_all_brno_applications": official_apps,
            "official_all_brno_first_choices": official_first,
            "matched_capacity": cap, "matched_applications": apps,
            "matched_first_choices": first,
            "matched_unique_applicants": len(matched), "matched_scored": len(matched_scores),
            "matched_unique_applicants_per_seat": len(matched) / cap if cap else None,
            "matched_applications_per_seat": apps / cap if cap else None,
            "matched_first_choices_per_seat": first / cap if cap else None,
            "strict_cohort_note": "2026 strict cohort excludes shared PORG REDIZO, not identifiable by campus; 2025 distinct Brno PORG is included. Official totals include Brno PORG tracks when present.",
        })
        cohort_rows.append(row)

        for key in sorted(common):
            listed = [a for a in matched if any(c[0] == key for c in a[1])]
            assigned = [a for a in listed if any(c[0] == key and c[2] for c in a[1])]
            scores = [a[0] for a in assigned if a[0] is not None]
            p10 = quantile(scores, .1)
            school = schools[key]
            row = {
                "year": year, "REDIZO": key, "school": school["name"],
                "capacity": school["capacity"], "applications": school["track_apps"],
                "first_choices": sum(t["first"] for t in school["tracks"]),
                "unique_listings": len(listed), "assigned": len(assigned),
                "assigned_scored": len(scores), "assigned_raw_min": min(scores) if scores else None,
                "assigned_raw_p10": p10, "assigned_raw_median": quantile(scores, .5),
                "p10_national_midpercentile": interpolate(*national_dist, p10) if p10 is not None else None,
                "p10_common_brno_midpercentile": interpolate(*matched_dist, p10) if p10 is not None else None,
            }
            school_rows.append(row)
            school_index[year, key] = row

    decomposition = []
    for start, end in ((2024, 2025), (2024, 2026), (2025, 2026)):
        for key in sorted(common):
            a, b = school_index[start, key], school_index[end, key]
            old, new = a["assigned_raw_p10"], b["assigned_raw_p10"]
            old_pct, new_pct = a["p10_national_midpercentile"], b["p10_national_midpercentile"]
            counterfactual = interpolate(*reversed(distributions[end]), old_pct) if old_pct is not None else None
            available = old is not None and new is not None
            decomposition.append({
                "baseline_year": start, "comparison_year": end, "REDIZO": key,
                "school": b["school"], "baseline_raw_p10": old, "comparison_raw_p10": new,
                "baseline_national_midpercentile": old_pct, "comparison_national_midpercentile": new_pct,
                "comparison_raw_at_baseline_percentile": counterfactual,
                "raw_p10_change": new - old if available else None,
                "national_distribution_component": counterfactual - old if available else None,
                "remaining_percentile_component": new - counterfactual if available else None,
                "interpretation": "Descriptive accounting, not causal",
            })
    write_csv("trend_cohorts.csv", cohort_rows)
    write_csv("trend_schools.csv", school_rows)
    write_csv("trend_decomposition.csv", decomposition)
    for row in cohort_rows:
        print(f"{row['year']}: national {row['national_unique_applicants']} (scored {row['national_scored']}), strict Brno {row['brno_strict_unique_applicants']}, matched {row['matched_unique_applicants']}/{row['matched_capacity']} seats")
    for start, end in ((2024, 2025), (2024, 2026), (2025, 2026)):
        changes = [r["raw_p10_change"] for r in decomposition if r["baseline_year"] == start and r["comparison_year"] == end and r["raw_p10_change"] is not None]
        print(f"{start}–{end} raw P10: {sum(x > 0 for x in changes)} up, {sum(x < 0 for x in changes)} down, {sum(x == 0 for x in changes)} unchanged")


if __name__ == "__main__":
    main()
