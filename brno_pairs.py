import csv
import itertools
import math
from pathlib import Path


def write_pairs(schools, cohorts, output: Path) -> list[tuple]:
    """Write exploratory pairwise comparisons with unadjusted Wilson intervals."""
    cohort_names = ("top25", "top10", "top33", "all")
    redizos = sorted(schools)
    counts = {
        cohort: {pair: [0, 0] for pair in itertools.combinations(redizos, 2)}
        for cohort in cohort_names
    }

    for cohort in cohort_names:
        for _score, choices, _assignment_slot in cohorts[cohort]:
            positions = {}
            for position, (redizo, _slot, _admitted, _reason) in enumerate(choices):
                positions.setdefault(redizo, position)
            for pair in counts[cohort]:
                a, b = pair
                if a in positions and b in positions:
                    counts[cohort][pair][0 if positions[a] < positions[b] else 1] += 1

    def wilson_interval(successes, total):
        if total == 0:
            return "", ""
        z = 1.959963984540054
        share = successes / total
        denominator = 1 + z * z / total
        center = (share + z * z / (2 * total)) / denominator
        margin = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / denominator
        return center - margin, center + margin

    fields = ["redizo_a", "name_a", "redizo_b", "name_b"]
    for cohort in cohort_names:
        fields.extend((f"{cohort}_a_before_b", f"{cohort}_b_before_a"))
    fields.extend(("top25_share", "top25_wilson_95_low", "top25_wilson_95_high", "robust_direction"))

    robust_pairs = []
    output.mkdir(parents=True, exist_ok=True)
    with (output / "pairwise.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for pair in counts["top25"]:
            a, b = pair
            top_a, top_b = counts["top25"][pair]
            total = top_a + top_b
            share = top_a / total if total else ""
            low, high = wilson_interval(top_a, total)
            direction = ""
            if total >= 15 and (high < 0.5 or low > 0.5):
                winner_index = 0 if top_a > top_b else 1
                stable = True
                for cohort in ("top10", "top33"):
                    before_a, before_b = counts[cohort][pair]
                    if before_a + before_b >= 10 and (before_b > before_a if winner_index == 0 else before_a > before_b):
                        stable = False
                        break
                if stable:
                    direction = "A-before-B" if winner_index == 0 else "B-before-A"
                    robust_pairs.append(pair if winner_index == 0 else (b, a))

            row = {
                "redizo_a": a,
                "name_a": schools[a]["name"],
                "redizo_b": b,
                "name_b": schools[b]["name"],
                "top25_share": share,
                "top25_wilson_95_low": low,
                "top25_wilson_95_high": high,
                "robust_direction": direction,
            }
            for cohort in cohort_names:
                row[f"{cohort}_a_before_b"], row[f"{cohort}_b_before_a"] = counts[cohort][pair]
            writer.writerow(row)

    return robust_pairs
