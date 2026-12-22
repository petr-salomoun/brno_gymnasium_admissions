import csv
from pathlib import Path
from statistics import median


def write_summary(schools, cohorts, applicants, output: Path, robust_edges):
    """Write school competition metrics and assignment-slot cross-tabs as CSV."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)

    def choices_for(applicant):
        return applicant[1]

    def first_choice(choice):
        return choice[1] == 1

    top25 = cohorts["top25"]
    first_counts = {school: 0 for school in schools}
    listed_counts = {school: 0 for school in schools}
    top10_counts = {school: 0 for school in schools}
    top33_counts = {school: 0 for school in schools}
    for cohort, counts in ((top25, first_counts), (cohorts["top10"], top10_counts),
                          (cohorts["top33"], top33_counts)):
        for applicant in cohort:
            for choice in choices_for(applicant):
                school = choice[0]
                if school in schools:
                    if cohort is top25:
                        listed_counts[school] += 1
                    if first_choice(choice):
                        counts[school] += 1

    wins = {school: 0 for school in schools}
    losses = {school: 0 for school in schools}
    for winner, loser in robust_edges:
        if winner in wins:
            wins[winner] += 1
        if loser in losses:
            losses[loser] += 1

    assigned_scores = {school: [] for school in schools}
    assigned_counts = {school: 0 for school in schools}
    for score, choices, _slot in applicants:
        for school, _priority, admitted, _reason in choices:
            if school in schools and admitted:
                assigned_counts[school] += 1
                if score is not None:
                    assigned_scores[school].append(score)

    rows = []
    ordered = sorted(schools, key=lambda school: (-first_counts[school], school))
    previous_count = None
    current_rank = 0
    for position, school in enumerate(ordered, start=1):
        count = first_counts[school]
        if count != previous_count:
            current_rank = position
            previous_count = count
        info = schools[school]
        tracks = info.get("tracks", [])
        track_applications = info.get("track_apps", 0) or 0
        track_first = sum(track.get("first", 0) or 0 for track in tracks)
        capacity = info.get("capacity", 0) or 0
        scores = assigned_scores[school]
        rows.append({
            "rank": current_rank,
            "redizo": school,
            "school": info.get("name", ""),
            "capacity": capacity,
            "top25_first_choices": first_counts[school],
            "top25_listed": listed_counts[school],
            "top25_first_share": (first_counts[school] / listed_counts[school]
                                  if listed_counts[school] else ""),
            "top10_first_choices": top10_counts[school],
            "top33_first_choices": top33_counts[school],
            "track_applications": track_applications,
            "track_first_choices": track_first,
            "first_choices_per_seat": (sum(first_choice(choice)
                                             for applicant in applicants
                                             for choice in choices_for(applicant)
                                             if choice[0] == school) / capacity
                                       if capacity else ""),
            "assigned_applicants": assigned_counts[school],
            "assigned_scoring_count": len(scores),
            "assigned_score_min": min(scores) if scores else "",
            "assigned_score_median": median(scores) if scores else "",
            "robust_wins": wins[school],
            "robust_losses": losses[school],
        })

    school_fields = [
        "rank", "redizo", "school", "capacity", "top25_first_choices",
        "top25_listed", "top25_first_share", "top10_first_choices",
        "top33_first_choices", "track_applications", "track_first_choices",
        "first_choices_per_seat", "assigned_applicants", "assigned_scoring_count",
        "assigned_score_min", "assigned_score_median", "robust_wins", "robust_losses",
    ]
    with (output / "schools.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=school_fields)
        writer.writeheader()
        writer.writerows(rows)

    placement_fields = ["cohort", "cohort_count", "slot_1", "slot_2", "slot_3",
                        "slot_4", "slot_5", "unassigned_any_programme"]
    placement_rows = []
    for name, cohort in (("all", applicants), ("top25", top25)):
        counts = {slot: 0 for slot in range(1, 6)}
        unassigned = 0
        for _score, _choices, slot in cohort:
            if slot in counts:
                counts[slot] += 1
            else:
                unassigned += 1
        placement_rows.append({
            "cohort": name,
            "cohort_count": len(cohort),
            **{f"slot_{slot}": counts[slot] for slot in counts},
            "unassigned_any_programme": unassigned,
        })
    with (output / "placement.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=placement_fields)
        writer.writeheader()
        writer.writerows(placement_rows)
