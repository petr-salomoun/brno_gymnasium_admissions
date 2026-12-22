"""Generate aggregate choice-planning tables using the PORG co-listing scenario."""

import csv
from collections import Counter

from brno_data import BASE, PORG_REDIZO, load
from choice_heatmap import write_heatmap
from choice_jaroska import write_jaroska_local
from choice_pairs import write_choice_pairs
from choice_porg import write_porg_local
from choice_portfolios import write_portfolios
from choice_profiles import TIERS, tier, write_profiles
from choice_reckovice import write_reckovice


def main():
    schools, applicants = load(porg_proxy=True)
    schools[PORG_REDIZO]["name"] = "PORG Brno (co-listing proxy)"
    output = BASE / "choice_guide_2026"
    output.mkdir(exist_ok=True)
    bands = Counter(tier(score) for score, _, _ in applicants)
    scored = sum(bands[label] for label in TIERS if label != "missing")
    with (output / "rank_bands.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("JPZ_band", "applicants", "scored_pool", "best_rank_in_band", "last_position_in_band"))
        above = 0
        for label in reversed(TIERS[:-1]):
            count = bands[label]
            writer.writerow((label, count, scored, above + 1 if count else "", above + count if count else ""))
            above += count
        writer.writerow(("missing", bands["missing"], scored, "", ""))
    write_profiles(schools, applicants, output)
    write_choice_pairs(schools, applicants, output)
    write_portfolios(schools, applicants, output)
    write_porg_local(output)
    write_jaroska_local(output)
    write_heatmap(output)
    write_reckovice(output)


if __name__ == "__main__":
    main()
