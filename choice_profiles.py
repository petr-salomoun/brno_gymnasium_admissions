"""School and score-tier summaries for applicant choice data."""

import csv
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median


TIERS = tuple(f"{start}-{start + 4}" for start in range(0, 95, 5)) + ("95-100", "missing")
SLOTS = (1, 2, 3)


def tier(score):
    """Return the JPZ score band, or ``missing`` for an unavailable score."""
    if score is None:
        return "missing"
    try:
        value = float(score)
    except (TypeError, ValueError):
        return "missing"
    if not math.isfinite(value):
        return "missing"
    if value < 0:
        value = 0
    if value >= 95:
        return "95-100"
    start = int(value // 5) * 5
    return f"{start}-{start + 4}"


def _rank(value):
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _denial_type(reason):
    text = str(reason or "").casefold()
    if "capacity" in text or "kapacit" in text:
        return "capacity"
    if "condition" in text or "podm" in text:
        return "conditions"
    return "other"


def _wilson(k, n):
    if not n:
        return "", ""
    z = 1.959963984540054
    p = k / n
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / scale
    return center - margin, center + margin


def write_profiles(schools, applicants, output):
    """Write choice-level score bands and first-choice school profiles.

    ``output`` is a directory. Rates are counts per 100 applicants/seats;
    placement shares and Wilson bounds are fractions in [0, 1].
    """
    applicants = list(applicants)
    schools = dict(schools)
    tier_sizes = Counter(tier(score) for score, _choices, _assigned in applicants)
    listings = defaultdict(list)
    first_choices = defaultdict(list)

    for score, choices, assigned_slot in applicants:
        score_tier = tier(score)
        assigned = _rank(assigned_slot)
        for redizo, slot, admitted, reason in choices:
            slot = _rank(slot)
            entry = (score, score_tier, slot, bool(admitted), str(reason or ""), assigned)
            listings[redizo].append(entry)
            if slot == 1:
                first_choices[redizo].append(score)

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)

    tier_columns = [
        "REDIZO", "school", "campus_proxy", "tier", "slot", "cohort_size", "listings",
        "listings_per_100_tier_applicants", "capacity",
        "listings_per_100_advertised_seats", "assigned_here", "assigned_higher",
        "reached", "denied_capacity", "denied_conditions", "other_reached_denial",
        "placed_share_of_reached", "placed_share_95_wilson_lower",
        "placed_share_95_wilson_upper",
    ]
    with (output / "score_tiers.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=tier_columns)
        writer.writeheader()
        for redizo, school in sorted(schools.items(), key=lambda item: str(item[0])):
            name, capacity = school["name"], school["capacity"]
            for score_tier in TIERS:
                for slot_label in (*SLOTS, "any"):
                    selected = [
                        row for row in listings.get(redizo, ())
                        if row[1] == score_tier and (slot_label == "any" or row[2] == slot_label)
                    ]
                    placed = sum(admitted for _score, _tier, _slot, admitted, _reason, _assigned in selected)
                    higher = sum(
                        not admitted and assigned is not None and slot is not None and assigned < slot
                        for _score, _tier, slot, admitted, _reason, assigned in selected
                    )
                    reached = len(selected) - higher
                    denied_capacity = denied_conditions = other_denial = 0
                    for _score, _tier, slot, admitted, reason, assigned in selected:
                        if admitted or (assigned is not None and slot is not None and assigned < slot):
                            continue
                        kind = _denial_type(reason)
                        if kind == "capacity":
                            denied_capacity += 1
                        elif kind == "conditions":
                            denied_conditions += 1
                        else:
                            other_denial += 1
                    assert placed + denied_capacity + denied_conditions + other_denial == reached
                    lower, upper = _wilson(placed, reached)
                    cohort = tier_sizes[score_tier]
                    writer.writerow({
                        "REDIZO": redizo, "school": name,
                        "campus_proxy": int(str(redizo) == "600006018"), "tier": score_tier,
                        "slot": slot_label, "cohort_size": cohort, "listings": len(selected),
                        "listings_per_100_tier_applicants": 100 * len(selected) / cohort if cohort else "",
                        "capacity": capacity,
                        "listings_per_100_advertised_seats": 100 * len(selected) / capacity if capacity else "",
                        "assigned_here": placed, "assigned_higher": higher, "reached": reached,
                        "denied_capacity": denied_capacity, "denied_conditions": denied_conditions,
                        "other_reached_denial": other_denial,
                        "placed_share_of_reached": placed / reached if reached else "",
                        "placed_share_95_wilson_lower": lower,
                        "placed_share_95_wilson_upper": upper,
                    })

    profile_columns = [
        "REDIZO", "school", "first_choice_total", "first_choice_scored",
        "mean_jpz_first", "median_jpz_first", "pct_jpz_first_ge_70",
        "pct_jpz_first_ge_80", "campus_proxy",
    ]
    with (output / "school_profiles.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=profile_columns)
        writer.writeheader()
        for redizo, school in sorted(schools.items(), key=lambda item: str(item[0])):
            scores = [float(score) for score in first_choices.get(redizo, ()) if tier(score) != "missing"]
            n = len(scores)
            writer.writerow({
                "REDIZO": redizo, "school": school["name"],
                "first_choice_total": len(first_choices.get(redizo, ())),
                "first_choice_scored": n,
                "mean_jpz_first": mean(scores) if n else "",
                "median_jpz_first": median(scores) if n else "",
                "pct_jpz_first_ge_70": 100 * sum(score >= 70 for score in scores) / n if n else "",
                "pct_jpz_first_ge_80": 100 * sum(score >= 80 for score in scores) / n if n else "",
                "campus_proxy": int(str(redizo) == "600006018"),
            })
