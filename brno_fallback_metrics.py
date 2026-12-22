"""Pure calculations for the Brno fallback analysis."""

from collections import Counter


def annual_thresholds(schools, applicants):
    """Return the first qualifying score threshold and its observed tail counts."""
    tails = {school: [] for school in schools}
    for score, choices, assignment_slot in applicants:
        if score is None:
            continue
        for school, slot, admitted, _reason in choices:
            if school in tails and (admitted or assignment_slot is None or assignment_slot >= slot):
                tails[school].append((score, bool(admitted)))

    result = {}
    for school, observations in tails.items():
        result[school] = (None, 0, 0)
        for threshold in range(101):
            tail = [admitted for score, admitted in observations if score >= threshold]
            denominator = len(tail)
            admits = sum(tail)
            if denominator >= 10 and 10 * admits > 9 * denominator:
                result[school] = (threshold, denominator, admits)
                break
    return result


def analyze(records, applicants, thresholds):
    """Count adjacent preference outcomes and score-fitting alternatives."""
    records = list(records)
    retained = [
        applicant for applicant in applicants
        if applicant[1] and min(choice[1] for choice in applicant[1]) == 1
    ]
    assert len(records) == len(retained)

    counts = Counter()
    options = []
    for (score, preferences, assignment_slot), (other_score, choices, other_slot) in zip(records, retained):
        first_school = next(choice[0] for choice in choices if choice[1] == 1)
        assert score == other_score and assignment_slot == other_slot
        assert preferences[0][0] == first_school
        counts["applicants"] += 1
        if assignment_slot is None:
            counts["unassigned"] += 1

        exposed = failed = below = False
        qualifying_destinations = []
        for index in (1, 2):
            source, source_track = preferences[index - 1]
            destination, destination_track = preferences[index]
            source_threshold = thresholds.get(source)
            destination_threshold = thresholds.get(destination)
            if (source_track != "79-41-K/81" or destination_track != "79-41-K/81"
                    or source_threshold is None or destination_threshold is None):
                continue
            slot = index + 1
            counts[f"comparable_{slot}"] += 1
            if destination_threshold <= source_threshold:
                continue
            counts[f"uphill_{slot}"] += 1
            exposed = True
            if assignment_slot is None or assignment_slot >= slot:
                counts[f"reached_{slot}"] += 1
            if assignment_slot == slot:
                counts[f"assigned_uphill_{slot}"] += 1
            if assignment_slot is None or assignment_slot > slot:
                counts[f"failed_{slot}"] += 1
                failed = True
                if score is not None and score < source_threshold:
                    counts[f"below_both_{slot}"] += 1
                    below = True
                    qualifying_destinations.append(destination_threshold)

        if exposed:
            counts["exposed_any"] += 1
        if failed:
            counts["failed_any"] += 1
        if below:
            counts["below_both_any"] += 1
        if assignment_slot is None and exposed:
            counts["uphill_unassigned"] += 1
        if assignment_slot is None and below:
            counts["below_both_unassigned"] += 1
            listed = {choice[0] for choice in choices}
            alternatives = tuple(sorted(
                school for school, threshold in thresholds.items()
                if threshold is not None and threshold <= score
                and any(threshold < destination for destination in qualifying_destinations)
                and school not in listed
            ))
            if alternatives:
                options.append(alternatives)
                counts["alternative_score_fit"] += 1
    return counts, options
