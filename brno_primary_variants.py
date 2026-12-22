"""Summarize first-listed Brno applicants in score-based cohorts."""

import csv
from collections import Counter
from math import ceil

import brno_data
import brno_primary
import brno_sankey


VARIANTS = (
    "all_candidates",
    "top25_candidates",
    "top50_candidates",
    "top25_first_assigned",
    "top50_first_assigned",
)


def main():
    annual_records = {}
    annual_rosters = {}
    cutoffs = {}
    for year in range(2024, 2027):
        records = []
        schools, _applicants = brno_data.load(year=year, first_listed_rows=records)
        annual_records[year] = records
        annual_rosters[year] = set(schools)
        scored = sorted((score for score, _preferences, _slot in records if score is not None), reverse=True)
        cutoffs[year] = {
            "top25": scored[ceil(len(scored) / 4) - 1],
            "top50": scored[ceil(len(scored) / 2) - 1],
        }

    cohort_rows = []
    for variant in VARIANTS:
        annual_paths = {}
        annual_selected = {}
        for year, records in annual_records.items():
            if variant == "all_candidates":
                selected = records
                minimum = None
            else:
                percentile = "top25" if "top25" in variant else "top50"
                minimum = cutoffs[year][percentile]
                selected = [
                    record for record in records
                    if record[0] is not None and record[0] >= minimum
                ]
                if variant.endswith("first_assigned"):
                    selected = [record for record in selected if record[2] == 1]

            paths = Counter(
                tuple(brno_primary._label(choice, annual_rosters[year]) for choice in preferences)
                for _score, preferences, _slot in selected
            )
            annual_selected[year] = selected
            annual_paths[year] = paths
            cohort_rows.append((
                variant, year, sum(score is not None for score, _prefs, _slot in records),
                minimum, len(selected), sum(score is not None for score, _prefs, _slot in selected),
                sum(slot == 1 for _score, _prefs, slot in selected),
            ))

        pooled = Counter()
        for paths in annual_paths.values():
            pooled.update(paths)
        cohorts = [(year, annual_paths[year]) for year in annual_paths]
        cohorts.append((brno_primary.POOLED_YEAR, pooled))
        pooled_selected = [record for records in annual_selected.values() for record in records]
        reference_scored_n = sum(
            score is not None
            for records in annual_records.values()
            for score, _preferences, _slot in records
        )
        cohort_rows.append((
            variant, brno_primary.POOLED_YEAR, reference_scored_n, None,
            len(pooled_selected),
            sum(score is not None for score, _prefs, _slot in pooled_selected),
            sum(slot == 1 for _score, _prefs, slot in pooled_selected),
        ))

        output = brno_primary.OUTPUT / variant
        output.mkdir(parents=True, exist_ok=True)
        with (output / "paths.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(("year", "first", "second", "third", "count"))
            for year, paths in cohorts:
                for path, count in sorted(paths.items()):
                    writer.writerow((year, *path, count))

        brno_primary._write_frequencies(output / "frequencies.csv", cohorts)
        brno_primary._write_by_primary(output / "by_primary.csv", cohorts)
        for year, paths in cohorts:
            filename = f"sankey_{year}.svg" if year != brno_primary.POOLED_YEAR else "sankey_all.svg"
            brno_sankey.write_sankey(
                output / filename, year, dict(paths), first_label="1st listed",
                cohort_label=variant.replace("_", " "),
            )

    brno_primary.OUTPUT.mkdir(parents=True, exist_ok=True)
    with (brno_primary.OUTPUT / "variant_cohorts.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow((
            "variant", "year", "reference_scored_n", "min_jpz", "applicants",
            "scored_applicants", "assigned_first",
        ))
        writer.writerows(cohort_rows)


if __name__ == "__main__":
    main()
