"""Summaries of applicants listing the same three-school portfolio."""

import csv
import math
from collections import Counter, defaultdict
from pathlib import Path


def _wilson(successes, total):
    if not total:
        return "", ""
    z = 1.959963984540054
    proportion = successes / total
    scale = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / scale
    margin = z * math.sqrt(
        proportion * (1 - proportion) / total + z * z / (4 * total * total)
    ) / scale
    return center - margin, center + margin


def write_portfolios(schools, applicants, output):
    """Write cohort outcomes for applicants listing the same three schools."""
    from choice_profiles import tier

    counts = defaultdict(Counter)
    for score, choices, assigned_slot in applicants:
        selected = []
        for choice in choices:
            school_id, slot, admitted, _reason = choice
            try:
                slot = int(slot)
            except (TypeError, ValueError):
                continue
            if slot in (1, 2, 3):
                selected.append((school_id, slot, bool(admitted)))

        if (len(selected) != 3 or {slot for _school_id, slot, _admitted in selected} != {1, 2, 3}
                or len({school_id for school_id, _slot, _admitted in selected}) != 3):
            continue

        portfolio = tuple(sorted((school_id for school_id, _slot, _admitted in selected), key=str))
        try:
            assignment = int(assigned_slot) if assigned_slot is not None else None
        except (TypeError, ValueError):
            assignment = None
        # A slot is counted as assigned only when its choice confirms admission.
        assigned_here = assignment in (1, 2, 3) and any(
            slot == assignment and admitted for _school_id, slot, admitted in selected
        )
        slot_counts = [int(assigned_here and assignment == slot) for slot in (1, 2, 3)]
        row = counts[(portfolio, "all")]
        row.update({"listed": 1, "assigned": int(assigned_here), "slot_1": slot_counts[0],
                    "slot_2": slot_counts[1], "slot_3": slot_counts[2]})
        row = counts[(portfolio, tier(score))]
        row.update({"listed": 1, "assigned": int(assigned_here), "slot_1": slot_counts[0],
                    "slot_2": slot_counts[1], "slot_3": slot_counts[2]})

    fields = [
        "school_ids", "school_names", "tier", "listed_n", "assigned_n",
        "assigned_slot_1_n", "assigned_slot_2_n", "assigned_slot_3_n",
        "no_assignment_n", "assigned_fraction", "assigned_fraction_95_wilson_lower",
        "assigned_fraction_95_wilson_upper", "descriptive_n_ge_15", "porg_proxy",
    ]
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "portfolios.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for portfolio, cohort in sorted(counts, key=lambda item: (tuple(map(str, item[0])), item[1])):
            bucket = counts[(portfolio, cohort)]
            listed, assigned = bucket["listed"], bucket["assigned"]
            lower, upper = _wilson(assigned, listed)
            writer.writerow({
                "school_ids": "|".join(map(str, portfolio)),
                "school_names": "|".join(str(schools[school_id]["name"]) for school_id in portfolio),
                "tier": cohort,
                "listed_n": listed,
                "assigned_n": assigned,
                "assigned_slot_1_n": bucket["slot_1"],
                "assigned_slot_2_n": bucket["slot_2"],
                "assigned_slot_3_n": bucket["slot_3"],
                "no_assignment_n": listed - assigned,
                "assigned_fraction": assigned / listed if listed else "",
                "assigned_fraction_95_wilson_lower": lower,
                "assigned_fraction_95_wilson_upper": upper,
                "descriptive_n_ge_15": listed >= 15,
                "porg_proxy": "600006018" in portfolio,
            })
