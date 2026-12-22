"""Per-programme Brno JPZ subject-score scatterplots and coverage totals."""

import csv
import math
from collections import Counter, defaultdict
from pathlib import Path

import brno_data
import brno_boundary
import brno_scatter_svg
from choice_jaroska import jaroska_records
from choice_porg import porg_records


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "comparison_2022_2026" / "score_scatter"
LOCAL_NAMES = {
    "jaroska_general": "Gymnázium třída Kapitána Jaroše — General",
    "jaroska_math": "Gymnázium třída Kapitána Jaroše — Math",
    "porg": "PORG Brno",
}
OUTCOMES = ("assigned", "not_assigned", "higher")


def _pair(czech, maths):
    if czech is None or maths is None:
        return None
    czech, maths = float(czech), float(maths)
    if not (math.isfinite(czech) and math.isfinite(maths)
            and 0 <= czech <= 50 and 0 <= maths <= 50):
        raise ValueError("JPZ subject score outside 0–50")
    return czech, maths


def _central_groups(year, schools, applicants, subject_pairs):
    grouped = defaultdict(list)
    missing = Counter()
    scored_applicants = [(score, choices, assigned) for score, choices, assigned in applicants
                         if score is not None]
    for score, choices, _assigned in applicants:
        if score is None:
            for key, _slot, _admitted, _reason in choices:
                missing[str(key)] += 1
    for (score, choices, assigned), pair in zip(scored_applicants, subject_pairs, strict=True):
        pair = _pair(*pair)
        if pair is None:
            raise ValueError("Scored applicant is missing raw subject scores")
        czech, maths = pair
        for key, slot, admitted, _reason in choices:
            key = str(key)
            if admitted:
                outcome = "assigned"
            elif assigned is not None and slot is not None and assigned < slot:
                outcome = "higher"
            else:
                outcome = "not_assigned"
            grouped[key].append((czech, maths, outcome))

    rows = {}
    for key, school in schools.items():
        key = str(key)
        entries = grouped[key]
        rows[key] = (
            school["name"], "central pooled" if key == "600013481" else "central",
            entries, missing[key],
        )
    return rows


def _local_group(records, *, jaroska_math_year=None):
    entries = []
    missing = 0
    for czech, maths, _rank, status in records:
        if czech is None or maths is None:
            missing += 1
            continue
        if jaroska_math_year is not None:
            czech, maths = float(czech), float(maths)
            if not (math.isfinite(czech) and math.isfinite(maths)
                    and 0 <= czech <= 50 and 0 <= maths <= 60):
                raise ValueError("Published Jaroška score outside expected range")
            czech = round(czech / 0.8, 9)
            maths = round(maths / 1.2, 9)
            if not czech.is_integer():
                missing += 1
                continue
            pair = _pair(czech, maths)
        else:
            pair = _pair(czech, maths)
            if pair is None:
                missing += 1
                continue
        outcome = ("assigned" if status == "assigned_here" else
                   "higher" if status in ("assigned_higher", "assigned_higher_elsewhere") else
                   "not_assigned")
        entries.append((*pair, outcome))
    return entries, missing


def _summarize(entries, missing):
    points = Counter(entries)
    plotted = [(czech, maths, outcome, count)
               for (czech, maths, outcome), count in sorted(points.items())]
    counts = Counter(outcome for _czech, _maths, outcome in entries)

    def means(outcome=None):
        selected = [(czech, maths) for czech, maths, kind in entries
                    if outcome is None or kind == outcome]
        if not selected:
            return "", ""
        return (sum(pair[0] for pair in selected) / len(selected),
                sum(pair[1] for pair in selected) / len(selected))

    all_c, all_m = means()
    assigned_c, assigned_m = means("assigned")
    rejected_c, rejected_m = means("not_assigned")
    return plotted, {
        "assigned": counts["assigned"],
        "not_assigned": counts["not_assigned"],
        "higher": counts["higher"],
        "missing_pairs": missing,
        "mean_czech_all": all_c,
        "mean_math_all": all_m,
        "mean_czech_assigned": assigned_c,
        "mean_math_assigned": assigned_m,
        "mean_czech_not_assigned": rejected_c,
        "mean_math_not_assigned": rejected_m,
    }


def main():
    coverage = []
    for year in range(2024, 2027):
        subject_pairs = []
        schools, applicants = brno_data.load(year=year, subject_scores=subject_pairs)
        groups = _central_groups(year, schools, applicants, subject_pairs)
        local_groups = {}
        if year in (2025, 2026):
            for track, key in (("General", "jaroska_general"), ("Math", "jaroska_math")):
                records = jaroska_records(year, track, subject_pairs=True)
                if track == "Math":
                    entries, missing = _local_group(records, jaroska_math_year=year)
                    source = (f"local: {key}; unweighted 40/60 components; "
                              "excluded noninteger inversions")
                else:
                    entries, missing = _local_group(records)
                    source = f"local: {key}"
                local_groups[key] = (LOCAL_NAMES[key], source, entries, missing)
            entries, missing = _local_group(porg_records(year, subject_pairs=True))
            local_groups["porg"] = (LOCAL_NAMES["porg"], "local: porg", entries, missing)
            for key in ("600013481", "600013898", "600006018"):
                groups.pop(key, None)

        year_dir = OUTPUT / str(year)
        year_dir.mkdir(parents=True, exist_ok=True)
        combined = dict(groups)
        combined.update(local_groups)
        for key, (school, source, entries, missing) in combined.items():
            points, totals = _summarize(entries, missing)
            contour = brno_boundary.segments(points)
            path = year_dir / f"{key}.svg"
            brno_scatter_svg.write_scatter(path, year, school, source, points, contour)
            coverage.append({
                "year": year, "key": key, "school": school, "source": source,
                "path": path.relative_to(BASE).as_posix(),
                **totals, "contour_segments": len(contour),
            })

    output = OUTPUT / "coverage.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = (
        "year", "key", "school", "source", "path", "assigned", "not_assigned",
        "higher", "missing_pairs", "contour_segments", "mean_czech_all", "mean_math_all",
        "mean_czech_assigned", "mean_math_assigned", "mean_czech_not_assigned",
        "mean_math_not_assigned",
    )
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(coverage)


if __name__ == "__main__":
    main()
