"""Rebuild annual JPZ and local-rank maps without replacing the choice guide."""

from brno_data import BASE, load
from choice_extra_ranks import extra_records
from choice_heatmap import write_heatmap
from choice_jaroska import jaroska_records, write_jaroska_local
from choice_normalized import write_normalized
from choice_percentile import write_percentile
from choice_porg import porg_records, write_porg_local
from choice_profiles import write_profiles


def build_year(year):
    output = BASE / "comparison_2022_2026" / str(year)
    schools, applicants = load(year=year)
    for key, school in schools.items():
        if school["municipalities"] != ["Brno"]:
            continue
        first = sum(choice[0] == key and choice[1] == 1
                    for _, choices, _ in applicants for choice in choices)
        if first != sum(t["first"] for t in school["tracks"]):
            raise ValueError(f"{year}: official first-choice mismatch for {school['name']}")
    programmes = {}
    write_profiles(schools, applicants, output)
    if year >= 2025:
        write_porg_local(output, year=year)
        write_jaroska_local(output, year=year)
        programmes["PORG Brno"] = porg_records(year)
        for track in ("General", "Math"):
            programmes[f"Jaroška — {track}"] = jaroska_records(year, track)
    write_percentile(output, year, schools, applicants, programmes)
    if year == 2026:
        programmes.update(extra_records())
    write_heatmap(output, year=year)
    write_normalized(output, year, [score for score, _, _ in applicants if score is not None], programmes)


if __name__ == "__main__":
    for intake in (2024, 2025, 2026):
        build_year(intake)
