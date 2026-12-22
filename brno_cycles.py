"""Build annual priority counts and lagged comparisons for the common panel.

Scored counts use the original absolute slot, with repeated institution
choices collapsed to the earliest slot by brno_data.load. Official counts
sum workbook programme rows instead: they include unscored applicants and
can count two Jaroška tracks for the same person. No identities are exported.
Crossings use the full strict Brno scored reference and pooled central records,
including reached conditions failures, not local programme substitutions.
"""

import csv
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

from brno_data import BASE, KKOV, load
from choice_percentile import PERCENTILES, _midpoint, _score


YEARS = (2024, 2025, 2026)
BANDS = (0, 75, 80, 85)
SLOTS = (1, 2, 3)
OUTPUT = Path(__file__).resolve().parent / "comparison_2022_2026"


def official_counts(year, panel):
    """Sum each original slot across Brno K/81 roster programme rows."""
    book = load_workbook(
        BASE / f"PZ{year}_kolo1_skolobory_prihlasky.xlsx",
        read_only=True, data_only=True,
    )
    try:
        sheet = book.active
        headers = next(sheet.iter_rows(values_only=True))
        col = {name: index for index, name in enumerate(headers)}
        priority_columns = {slot: col[f"PŘIHLÁŠKY - PRIORITA {slot}"] for slot in SLOTS}
        counts = Counter()
        found = set()
        for row in sheet.iter_rows(min_row=2, values_only=True):
            key = str(row[col["REDIZO"]])
            if key not in panel or row[col["KKOV"]] != KKOV or row[col["OBEC"]] != "Brno":
                continue
            found.add(key)
            for slot, index in priority_columns.items():
                counts[key, slot] += row[index] or 0
        if found != panel:
            raise ValueError(f"Missing roster schools in {year}: {sorted(panel - found)}")
        return counts
    finally:
        book.close()


def crossing(entries):
    """First cumulative share >90%, interpolated from the prior nonempty cell.

    A first nonempty cell above 90% is a left-censored upper bound, including
    a real zero when that cell is P0. None means no observed crossing.
    """
    previous = None
    for threshold in PERCENTILES:
        selected = [(pct, placed) for pct, placed in entries if pct >= threshold]
        if not selected:
            continue
        rate = sum(placed for _, placed in selected) / len(selected)
        if rate > .9:
            if previous is None:
                return float(threshold), True
            x, low = previous
            return x + (.9 - low) / (rate - low) * (threshold - x), False
        previous = threshold, rate
    return None, False


def make_rows(data):
    panel = set.intersection(*(
        {str(key) for key, school in data[year][0].items()
         if school["municipalities"] == ["Brno"]}
        for year in YEARS
    ))
    if len(panel) != 10 or "600013481" not in panel:
        raise ValueError(f"Expected ten common Brno institutions including Jaroška: {sorted(panel)}")

    annual = {}
    for year in YEARS:
        schools, applicants = data[year]
        schools = {str(key): school for key, school in schools.items()}
        reference = sorted(s for score, _, _ in applicants if (s := _score(score)) is not None)
        if not reference:
            raise ValueError(f"No scored reference applicants in {year}")
        counts = Counter()
        reached = defaultdict(list)
        for raw_score, choices, assignment_slot in applicants:
            score = _score(raw_score)
            if score is None:
                continue
            pct = _midpoint(reference, score)
            for key, slot, admitted, _reason in choices:
                key = str(key)
                if key not in panel:
                    continue
                if slot in SLOTS:
                    for band in BANDS:
                        if pct >= band:
                            counts[f"P{band}", key, slot] += 1
                if admitted or assignment_slot is None or assignment_slot >= slot:
                    reached[key].append((pct, bool(admitted)))

        official = official_counts(year, panel)
        for key in panel:
            for slot in SLOTS:
                counts["official_all", key, slot] = official[key, slot]
        crossings = {key: crossing(reached[key]) for key in panel}
        for band in (*[f"P{band}" for band in BANDS], "official_all"):
            for slot in SLOTS:
                total = sum(counts[band, key, slot] for key in panel)
                for key in sorted(panel):
                    count = counts[band, key, slot]
                    value, censored = crossings[key]
                    annual[year, band, slot, key] = {
                        "year": year, "REDIZO": key, "school": schools[key]["name"],
                        "band": band, "slot": slot, "count": count,
                        "panel_same_slot_total": total,
                        "panel_same_slot_share": count / total if total else None,
                        "seats": schools[key]["capacity"],
                        "crossing": value, "crossing_left_censored": censored if value is not None else None,
                    }

    lagged = []
    for past, next_year in zip(YEARS, YEARS[1:]):
        for band in (*[f"P{band}" for band in BANDS], "official_all"):
            for slot in SLOTS:
                for key in sorted(panel):
                    a = annual[past, band, slot, key]
                    b = annual[next_year, band, slot, key]
                    previous = annual.get((past - 1, band, slot, key))
                    old_crossing = previous["crossing"] if previous else None
                    change = (a["crossing"] - old_crossing
                              if a["crossing"] is not None and old_crossing is not None else None)
                    share_a, share_b = a["panel_same_slot_share"], b["panel_same_slot_share"]
                    lagged.append({
                        "past_year": past, "next_year": next_year, "REDIZO": key,
                        "school": a["school"], "band": band, "slot": slot,
                        "prior_crossing": a["crossing"],
                        "prior_crossing_left_censored": a["crossing_left_censored"],
                        "prior_year_crossing": old_crossing,
                        "prior_year_crossing_left_censored": previous["crossing_left_censored"] if previous else None,
                        "prior_crossing_change": change,
                        "baseline_count": a["count"], "next_count": b["count"],
                        "count_delta": b["count"] - a["count"],
                        "baseline_panel_same_slot_total": a["panel_same_slot_total"],
                        "next_panel_same_slot_total": b["panel_same_slot_total"],
                        "baseline_panel_same_slot_share": share_a,
                        "next_panel_same_slot_share": share_b,
                        "panel_same_slot_share_delta": share_b - share_a if share_a is not None and share_b is not None else None,
                        "prior_seats": a["seats"], "next_seats": b["seats"],
                        "next_crossing": b["crossing"],
                        "next_crossing_left_censored": b["crossing_left_censored"],
                    })
    return list(annual.values()), lagged


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    priorities, lagged = make_rows({year: load(year=year) for year in YEARS})
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / "cycle_priorities.csv", priorities)
    write_csv(OUTPUT / "cycle_lagged.csv", lagged)


if __name__ == "__main__":
    main()
