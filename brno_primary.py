"""Summarize first-choice applicants' first three programme choices."""

import csv
from collections import Counter
from pathlib import Path

import brno_data
import brno_sankey


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "comparison_2022_2026" / "primary_choices"
POOLED_YEAR = "2024–2026"
KKOV = "79-41-K/81"
SCHOOLS = {
    "600013405": "Bigy",
    "600013413": "Řečkovice",
    "600013481": "Jaroška",
    "600013626": "Lerch",
    "600013651": "P. Křížkovského",
    "600013677": "Moravské",
    "600013740": "Cyrilometodějské",
    "600013758": "EKO",
    "600013863": "Bystrc",
    "600024938": "AKADEMIA",
    "600013537": "Globe",
    "600013898": "PORG Brno",
}
SHARED_PORG = "600006018"


def _label(choice, brno_roster):
    redizo, kkov = choice
    if redizo is None and kkov is None:
        return "No choice"
    if redizo is None or kkov is None:
        return "Unidentified choice"
    if redizo == SHARED_PORG and kkov == KKOV:
        return "Shared PORG (campus unknown)"
    if kkov == KKOV and redizo in SCHOOLS and redizo in brno_roster:
        return SCHOOLS[redizo]
    if kkov == KKOV and redizo not in brno_roster:
        return "Outside Brno K/81"
    return "Other programme"


def _write_frequencies(filename, cohorts):
    with filename.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("year", "slot", "rank", "choice", "count", "share_percent", "denominator"))
        for year, paths in cohorts:
            for slot in range(3):
                counts = Counter()
                for path, count in paths.items():
                    counts[path[slot]] += count
                denominator = sum(counts.values())
                rank = 0
                previous_count = None
                for position, (choice, count) in enumerate(
                    sorted(counts.items(), key=lambda item: (-item[1], item[0])), 1
                ):
                    if count != previous_count:
                        rank = position
                    writer.writerow((
                        year, slot + 1, rank, choice, count,
                        100 * count / denominator if denominator else 0, denominator,
                    ))
                    previous_count = count


def _write_by_primary(filename, cohorts):
    with filename.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("year", "first", "slot", "rank", "choice", "count", "share_percent", "denominator"))
        for year, paths in cohorts:
            by_first = {}
            for path, count in paths.items():
                counts = by_first.setdefault(path[0], [Counter(), Counter()])
                counts[0][path[1]] += count
                counts[1][path[2]] += count
            for first, slots in sorted(by_first.items()):
                denominator = sum(slots[0].values())
                for slot, counts in enumerate(slots, 2):
                    rank = 0
                    previous_count = None
                    for position, (choice, count) in enumerate(
                        sorted(counts.items(), key=lambda item: (-item[1], item[0])), 1
                    ):
                        if count != previous_count:
                            rank = position
                        writer.writerow((
                            year, first, slot, rank, choice, count,
                            100 * count / denominator if denominator else 0, denominator,
                        ))
                        previous_count = count


def main():
    annual_paths = {}
    for year in range(2024, 2027):
        rows = []
        schools, _applicants = brno_data.load(year=year, primary_choice_rows=rows)
        roster = set(schools)
        counts = Counter(
            tuple(_label(choice, roster) for choice in row)
            for row in rows
        )
        annual_paths[year] = counts

    pooled = Counter()
    for counts in annual_paths.values():
        pooled.update(counts)
    cohorts = [(year, annual_paths[year]) for year in annual_paths]
    cohorts.append((POOLED_YEAR, pooled))

    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "paths.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("year", "first", "second", "third", "count"))
        for year, paths in cohorts:
            for path, count in sorted(paths.items()):
                writer.writerow((year, *path, count))

    _write_frequencies(OUTPUT / "frequencies.csv", cohorts)
    _write_by_primary(OUTPUT / "by_primary.csv", cohorts)
    for year, paths in cohorts:
        filename = f"sankey_{year}.svg" if year != POOLED_YEAR else "sankey_all.svg"
        brno_sankey.write_sankey(OUTPUT / filename, year, dict(paths))


if __name__ == "__main__":
    main()
