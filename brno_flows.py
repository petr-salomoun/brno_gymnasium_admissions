"""Aggregate scored Brno choices into a stable-school ledger and flows.

Run with the workbooks used by brno_data.load. Percentiles use all scored
applicants returned by the loader, not just those listing the stable panel.
Jaroška is pooled; the loader retains only identifiable Brno K/81 choices,
so assignments outside those choices have an unresolved destination. The
loader also retains the earliest slot when multiple tracks share a REDIZO.
Seats are the full advertised capacity, repeated for each cumulative band.
"""

import csv
from collections import Counter
from pathlib import Path

from brno_data import load
from choice_percentile import _midpoint, _score


YEARS = (2024, 2025, 2026)
BANDS = (0, 75, 80, 85, 90)
TOP_GROUP = frozenset({
    "600013626", "600013481", "600013413",
    "600013863", "600013740", "600013405",
})
UNRESOLVED = "other/unresolved"
OUTPUT = Path(__file__).resolve().parent / "comparison_2022_2026"


def rejection(reason):
    """Classify a reached, unassigned listing by its reported reason."""
    text = str(reason or "").casefold()
    if any(part in text for part in ("kapacit", "capacity")):
        return "rejected_capacity"
    if any(part in text for part in (
        "podmín", "podmin", "nespl", "kritéri", "kriteri", "condition",
    )):
        return "rejected_conditions"
    return "rejected_other"


def concentration(counts):
    total = sum(counts.values())
    if not total:
        return "", ""
    return (sum((count / total) ** 2 for count in counts.values()),
            sum(sorted(counts.values(), reverse=True)[:3]) / total)


def summarize(data):
    """Return aggregate rows for a mapping of year to (schools, applicants)."""
    panel = set.intersection(*(
        {str(key) for key, school in data[year][0].items()
         if school["municipalities"] == ["Brno"]}
        for year in YEARS
    ))
    if len(panel) != 10 or "600013481" not in panel:
        raise ValueError(f"Expected ten common Brno schools including Jaroška, got {sorted(panel)}")

    ledger, flows, yearly = [], [], []
    for year in YEARS:
        schools, applicants = data[year]
        schools = {str(key): school for key, school in schools.items()}
        applicants = list(applicants)
        reference = sorted(s for score, _, _ in applicants if (s := _score(score)) is not None)
        if not reference:
            raise ValueError(f"No scored Brno reference applicants in {year}")
        counts = {band: {key: Counter() for key in panel} for band in BANDS}
        destinations = {band: Counter() for band in BANDS}

        for score, choices, assignment_slot in applicants:
            score = _score(score)
            if score is None:
                continue
            percentile = _midpoint(reference, score)
            admitted = [str(key) for key, _, placed, _ in choices if placed]
            if len(admitted) > 1:
                raise ValueError("Multiple admitted retained choices for one applicant")
            destination = admitted[0] if admitted else UNRESOLVED
            for key, slot, placed, reason in choices:
                key = str(key)
                if key not in panel:
                    continue
                for band in BANDS:
                    if percentile < band:
                        continue
                    row = counts[band][key]
                    row["listed"] += 1
                    row["first"] += slot == 1
                    if placed:
                        row["assigned"] += 1
                    elif assignment_slot is not None and slot is not None and assignment_slot < slot:
                        row["assigned_higher"] += 1
                        destinations[band][(key, destination)] += 1
                    else:
                        row[rejection(reason)] += 1

        for band in BANDS:
            first = Counter({key: counts[band][key]["first"] for key in panel})
            first_total = sum(first.values())
            hhi, top_three = concentration(first)
            yearly.append({
                "year": year, "band": f"P{band}", "reference_n": len(reference),
                "stable_panel_listed": sum(counts[band][key]["listed"] for key in panel),
                "first_choice_total": first_total, "first_choice_hhi": hhi,
                "first_choice_top3_share": top_three,
                "first_choice_fixed_top_group_share": (
                    sum(first[key] for key in TOP_GROUP) / first_total if first_total else ""
                ),
            })
            for key in sorted(panel):
                row = counts[band][key]
                reached = row["listed"] - row["assigned_higher"]
                if reached != (row["assigned"] + row["rejected_conditions"]
                               + row["rejected_capacity"] + row["rejected_other"]):
                    raise ValueError(f"Ledger does not reconcile: {year}, P{band}, {key}")
                if row["assigned_higher"] != sum(
                    count for (origin, _), count in destinations[band].items() if origin == key
                ):
                    raise ValueError(f"Flows do not reconcile: {year}, P{band}, {key}")
                ledger.append({
                    "year": year, "band": f"P{band}", "REDIZO": key,
                    "seats": schools[key]["capacity"], "listed": row["listed"],
                    "first": row["first"], "assigned": row["assigned"],
                    "assigned_higher": row["assigned_higher"], "reached": reached,
                    "rejected_conditions": row["rejected_conditions"],
                    "rejected_capacity": row["rejected_capacity"],
                    "rejected_other": row["rejected_other"],
                })
            for (origin, destination), count in sorted(destinations[band].items()):
                flows.append({"year": year, "band": f"P{band}", "origin_REDIZO": origin,
                              "destination_REDIZO": destination, "count": count})
    return ledger, flows, yearly


def write_csv(path, rows, columns):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    ledger, flows, yearly = summarize({year: load(year=year) for year in YEARS})
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / "top_tier_ledger.csv", ledger, (
        "year", "band", "REDIZO", "seats", "listed", "first", "assigned",
        "assigned_higher", "reached", "rejected_conditions", "rejected_capacity", "rejected_other",
    ))
    write_csv(OUTPUT / "top_tier_flows.csv", flows, (
        "year", "band", "origin_REDIZO", "destination_REDIZO", "count",
    ))
    write_csv(OUTPUT / "top_tier_concentration.csv", yearly, (
        "year", "band", "reference_n", "stable_panel_listed", "first_choice_total",
        "first_choice_hhi", "first_choice_top3_share", "first_choice_fixed_top_group_share",
    ))


if __name__ == "__main__":
    main()
