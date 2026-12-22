"""Build a matched Brno K/81 historical-demand comparison CSV."""

import csv
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "comparison_2022_2026" / "historical_demand.csv"
HISTORICAL_YEARS = range(2019, 2024)
ROSTER_YEARS = (2024, 2025, 2026)
KKOV = "79-41-K/81"


def workbook_rows(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        return list(sheet.iter_rows(values_only=True))
    finally:
        workbook.close()


def roster_data(year):
    path = BASE / f"PZ{year}_kolo1_skolobory_prihlasky.xlsx"
    rows = workbook_rows(path)
    headers = rows[0]
    col = {name: index for index, name in enumerate(headers)}
    data = {}
    for row in rows[1:]:
        if row[col["KKOV"]] != KKOV or row[col["OBEC"]] != "Brno":
            continue
        key = str(row[col["REDIZO"]])
        school = data.setdefault(key, {"name": row[col["NÁZEV ŠKOLY"]], "tracks": []})
        school["tracks"].append(row)
    return data, col


def historical_data(year, matched_keys):
    path = BASE / f"JPZ{year}_skoly-skolobory_vysledky.xlsx"
    rows = workbook_rows(path)
    top, headers = rows[0], rows[1]
    subject_starts = {}
    for index, label in enumerate(top):
        if isinstance(label, str):
            subject = label.strip().upper().rstrip("*")
            if subject in ("ČESKÝ JAZYK", "MATEMATIKA"):
                subject_starts[subject] = index
    starts = sorted(subject_starts.items(), key=lambda item: item[1])
    columns = {}
    for position, (subject, start) in enumerate(starts):
        end = starts[position + 1][1] if position + 1 < len(starts) else len(headers)
        for field in ("PŘIHLÁŠENI", "KONALI"):
            columns[subject, field] = next(
                (index for index in range(start, end) if headers[index] == field), None
            )

    matching = []
    for row in rows[2:]:
        key = str(row[0]) if row[0] is not None else ""
        if key not in matched_keys or row[1] != "GY8":
            continue
        values = {}
        for subject, short in (("ČESKÝ JAZYK", "cz"), ("MATEMATIKA", "math")):
            for field, suffix in (("PŘIHLÁŠENI", "applicants"), ("KONALI", "sat")):
                index = columns.get((subject, field))
                values[f"{short}_{suffix}"] = row[index] if index is not None else None
        matching.append({"key": key, "name": row[3], **values})
    duplicates = Counter(item["key"] for item in matching)
    for item in matching:
        item["duplicate_rows"] = duplicates[item["key"]]
    return matching


def summed(tracks, col, field):
    values = [track[col[field]] for track in tracks if track[col[field]] is not None]
    return sum(values) if values else None


def main():
    rosters = {year: roster_data(year) for year in ROSTER_YEARS}
    matched_keys = set.intersection(*(set(data) for data, _ in rosters.values()))
    names = {
        key: rosters[2026][0][key]["name"]
        for key in matched_keys
    }
    output_rows = []

    for year in HISTORICAL_YEARS:
        matches = historical_data(year, matched_keys)
        for item in matches:
            output_rows.append({
                "year": year,
                "REDIZO": item["key"],
                "school": item["name"] or names[item["key"]],
                "historical_gy8_rows": item["duplicate_rows"],
                "combined_tracks": item["duplicate_rows"] > 1,
                "cz_applicants": item["cz_applicants"],
                "cz_sat": item["cz_sat"],
                "math_applicants": item["math_applicants"],
                "math_sat": item["math_sat"],
                "historical_source": f"JPZ{year}_skoly-skolobory_vysledky.xlsx",
                "historical_schema": "GY8 rows; exact subject PŘIHLÁŠENI / KONALI columns",
                "roster_capacity": None,
                "roster_applications": None,
                "roster_first": None,
                "roster_second": None,
                "roster_third": None,
                "roster_track_rows": None,
                "roster_source": None,
                "roster_schema": None,
            })

    for year, (schools, col) in rosters.items():
        for key in sorted(matched_keys):
            school = schools[key]
            tracks = school["tracks"]
            output_rows.append({
                "year": year,
                "REDIZO": key,
                "school": school["name"],
                "historical_gy8_rows": None,
                "combined_tracks": len(tracks) > 1,
                "cz_applicants": None,
                "cz_sat": None,
                "math_applicants": None,
                "math_sat": None,
                "historical_source": None,
                "historical_schema": None,
                "roster_capacity": summed(tracks, col, "KAPACITA"),
                "roster_applications": summed(tracks, col, "PŘIHLÁŠKY CELKEM"),
                "roster_first": summed(tracks, col, "PŘIHLÁŠKY - PRIORITA 1"),
                "roster_second": summed(tracks, col, "PŘIHLÁŠKY - PRIORITA 2"),
                "roster_third": summed(tracks, col, "PŘIHLÁŠKY - PRIORITA 3"),
                "roster_track_rows": len(tracks),
                "roster_source": f"PZ{year}_kolo1_skolobory_prihlasky.xlsx",
                "roster_schema": "Brno 79-41-K/81 track rows; official capacity and priority counts",
            })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output_rows[0]))
        writer.writeheader()
        writer.writerows(output_rows)


if __name__ == "__main__":
    main()
