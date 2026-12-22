"""Write annual fallback-threshold, outcome, and vacancy summaries."""

import csv
from collections import Counter

import brno_data
import brno_fallback_metrics
import brno_fallback_seats
import brno_primary
import brno_sankey


SUMMARY_COLUMNS = (
    "year", "applicants", "unassigned", "comparable_2", "comparable_3",
    "uphill_2", "uphill_3", "reached_2", "reached_3",
    "assigned_uphill_2", "assigned_uphill_3", "failed_2", "failed_3",
    "below_both_2", "below_both_3", "exposed_any", "failed_any",
    "below_both_any", "uphill_unassigned", "below_both_unassigned",
    "alternative_score_fit", "vacancy_matches",
)
THRESHOLD_COLUMNS = (
    "year", "redizo", "school", "cutoff", "tail_n", "tail_admits",
    "capacity", "assigned", "apparent_vacancies", "matched",
)
YEARS = range(2024, 2027)


def main():
    output = brno_primary.OUTPUT / "fallback_thresholds"
    output.mkdir(parents=True, exist_ok=True)
    annual_summary = []

    with (output / "thresholds.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(THRESHOLD_COLUMNS)
        for year in YEARS:
            records = []
            schools, applicants = brno_data.load(year=year, first_listed_rows=records)
            schools.pop(brno_primary.SHARED_PORG, None)
            thresholds = brno_fallback_metrics.annual_thresholds(schools, applicants)
            counts, options = brno_fallback_metrics.analyze(
                records, applicants,
                {school: result[0] for school, result in thresholds.items()},
            )

            assigned = Counter(
                school
                for _score, choices, _assignment_slot in applicants
                for school, _slot, admitted, _reason in choices
                if admitted
            )
            vacancies = {
                school: max(details["capacity"] - assigned[school], 0)
                for school, details in schools.items()
            }
            matched = brno_fallback_seats.vacancy_matches(options, vacancies)

            roster = set(schools)
            paths = Counter(
                tuple(brno_primary._label(choice, roster) for choice in preferences)
                for _score, preferences, _assignment_slot in records
            )
            display_thresholds = {
                brno_primary.SCHOOLS[school]: result[0]
                for school, result in thresholds.items()
                if school in brno_primary.SCHOOLS and result[0] is not None
            }
            brno_sankey.write_sankey(
                output / f"sankey_{year}.svg", year, dict(paths),
                first_label="1st listed",
                cohort_label="All candidates · same-year JPZ proxy",
                thresholds=display_thresholds,
            )

            for school, details in sorted(schools.items()):
                cutoff, tail_n, tail_admits = thresholds[school]
                writer.writerow((
                    year, school, details["name"], cutoff, tail_n, tail_admits,
                    details["capacity"], assigned[school], vacancies[school], matched[school],
                ))

            row = {column: counts[column] for column in SUMMARY_COLUMNS[1:-1]}
            row["vacancy_matches"] = sum(matched.values())
            annual_summary.append((year, row))

    with (output / "summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        for year, row in annual_summary:
            writer.writerow({"year": year, **row})
        totals = {
            column: sum(row[column] for _year, row in annual_summary)
            for column in SUMMARY_COLUMNS[1:]
        }
        writer.writerow({"year": "2024–2026", **totals})


if __name__ == "__main__":
    main()
