"""Rebuild the aggregate Brno tables from the two Cermat workbooks."""

import csv
from math import ceil

from brno_data import BASE, load
from brno_pairs import write_pairs
from brno_summary import write_summary


def main():
    schools, applicants = load()
    scored = sorted((row[0] for row in applicants if row[0] is not None), reverse=True)
    cohorts = {"all": applicants}
    rows = [("all", len(applicants), "", len(scored))]
    for label, fraction in [("top10", .10), ("top25", .25), ("top33", 1/3)]:
        cutoff = scored[ceil(len(scored) * fraction) - 1]
        cohorts[label] = [row for row in applicants if row[0] is not None and row[0] >= cutoff]
        rows.append((label, len(cohorts[label]), cutoff, len(cohorts[label])))

    output = BASE / "analysis_2026"
    rankable = {key: school for key, school in schools.items()
                if school["municipalities"] == ["Brno"]}
    for key, school in rankable.items():
        observed = sum(choice[0] == key and choice[1] == 1
                       for _, choices, _ in applicants for choice in choices)
        official = sum(track["first"] for track in school["tracks"])
        if observed != official:
            raise ValueError(f"First-choice mismatch for {school['name']}: {observed} vs {official}")
    edges = write_pairs(rankable, cohorts, output)
    write_summary(rankable, cohorts, applicants, output, edges)
    with (output / "roster.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("redizo", "school", "track", "capacity", "applications", "first_choices",
                         "municipalities_sharing_key", "included_in_applicant_analysis"))
        for key, school in schools.items():
            for track in school["tracks"]:
                writer.writerow((key, school["name"], track["specialization"], track["capacity"],
                                 track["applications"], track["first"],
                                 "; ".join(school["municipalities"]), key in rankable))
    with (output / "cohorts.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("cohort", "applicants", "minimum_score", "with_both_scores"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()
