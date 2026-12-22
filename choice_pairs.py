import csv
import itertools
from pathlib import Path


OUTCOMES = (
    "a_wins_assignment_b_counterfactual_unknown",
    "assigned_fallback_b_capacity",
    "assigned_fallback_b_conditions",
    "assigned_fallback_b_other",
    "assigned_other_above_a",
    "assigned_other_between_a_b",
    "assigned_other_below_b",
    "unassigned",
)


def _fallback_outcome(reason):
    text = str(reason or "").casefold()
    if any(word in text for word in ("kapacit", "capacity")):
        return "assigned_fallback_b_capacity"
    if any(word in text for word in ("podmín", "podmin", "nespl", "kritéri", "kriteri")):
        return "assigned_fallback_b_conditions"
    return "assigned_fallback_b_other"


def _outcome(a, b, assignment_slot):
    a_redizo, a_slot, a_admitted, a_reason = a
    b_redizo, b_slot, b_admitted, _b_reason = b

    # Published admission statuses are authoritative, including proxy-school cases.
    if a_admitted:
        return "a_wins_assignment_b_counterfactual_unknown"
    if b_admitted:
        return _fallback_outcome(a_reason)
    if assignment_slot is None:
        return "unassigned"
    if assignment_slot in (a_slot, b_slot):
        raise ValueError("An applicant not admitted to A or B cannot be assigned to either slot")
    if assignment_slot < a_slot:
        return "assigned_other_above_a"
    if assignment_slot < b_slot:
        return "assigned_other_between_a_b"
    return "assigned_other_below_b"


def write_choice_pairs(schools, applicants, output: Path):
    """Write observed pairwise outcomes, without imputing counterfactual admissions."""
    # Keep this import local so the module can be compiled before choice_profiles exists.
    from choice_profiles import tier

    counts = {}
    observed = {}

    for score, choices, assignment_slot in applicants:
        positions = {}
        for choice in choices:
            positions.setdefault(choice[0], choice)
        ordered = sorted(positions.values(), key=lambda choice: choice[1])
        score_tier = tier(score)
        for a, b in itertools.combinations(ordered, 2):
            key = (a[0], b[0])
            outcome = _outcome(a, b, assignment_slot)
            for cohort in ("all", score_tier):
                if cohort is None:
                    continue
                bucket = counts.setdefault((key, cohort), {name: 0 for name in OUTCOMES})
                bucket[outcome] += 1
                observed[(key, cohort)] = observed.get((key, cohort), 0) + 1

    fields = [
        "redizo_a", "name_a", "redizo_b", "name_b", "tier", "porg_proxy", "observed_count",
        *OUTCOMES,
    ]
    output.mkdir(parents=True, exist_ok=True)
    with (output / "preference_outcomes.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for (a, b), cohort in sorted(counts, key=lambda item: (item[0], item[1])):
            bucket = counts[((a, b), cohort)]
            total = sum(bucket.values())
            if total != observed[((a, b), cohort)]:
                raise ValueError(f"Outcome aggregation mismatch for {a} over {b} ({cohort})")
            writer.writerow({
                "redizo_a": a,
                "name_a": schools[a]["name"],
                "redizo_b": b,
                "name_b": schools[b]["name"],
                "tier": cohort,
                "porg_proxy": "600006018" in (a, b),
                "observed_count": total,
                **bucket,
            })
