"""Published Řečkovice results: fixed-boundary targets and sensitivity.

The 57.25 boundary is descriptive, not an admission rule or a prediction.
Local raw-point inverses are illustrative pre-equating values, not recovered
scores. All sensitivity scenarios retain the original fixed cohort.
"""

import csv
import re
import statistics
import subprocess
from collections import Counter
from fractions import Fraction
from pathlib import Path


CUTOFF = Fraction(229, 4)
ELIGIBILITY = Fraction(45)
STATUSES = ("assigned", "capacity", "higher", "conditions", "withdrawn")
CATEGORIES = ("above", "at", "below", "ineligible")
ROW = re.compile(r"^\s*(\d{6})\s+(.*)$")


def _read_results():
    pdf = Path(__file__).resolve().with_name("reckovice_2026.pdf")
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                          check=True, capture_output=True, text=True).stdout
    lines = text.splitlines()
    rows, seen = [], set()
    for i, line in enumerate(lines):
        match = ROW.match(line)
        if not match:
            continue
        identifier, rest = match.groups()
        if identifier in seen:
            raise ValueError("Duplicate registration number")
        seen.add(identifier)
        fields = rest.split()
        if len(fields) < 8:
            raise ValueError("Malformed result row")
        try:
            grades, bonus, math, czech, local, total = (
                Fraction(x.replace(",", ".")) for x in fields[:6]
            )
        except ValueError as exc:
            raise ValueError("Invalid score in result row") from exc
        if sum((grades, bonus, math, czech, local)) != total:
            raise ValueError("Published total does not equal components")
        rank, suffix = fields[6], " ".join(fields[7:])
        previous = lines[i - 1].strip() if i else ""
        if suffix == "ANO" and rank.isdigit():
            status = "assigned"
        elif suffix == "nedostačující kapacitu oboru" and rank.isdigit() and previous == "NE Nepřijat pro":
            status = "capacity"
        elif suffix == "školu" and rank.isdigit() and previous == "NE   Přijat na více prioritní":
            status = "higher"
        elif suffix == "podmínek přijímacího řízení" and rank == "nesplnil" and previous == "NE Nepřijat pro nesplnění":
            status = "conditions"
        elif suffix == "NE Zastaveno" and rank == "nesplnil":
            status = "withdrawn"
        else:
            raise ValueError("Unrecognized result status or rank")
        rows.append((grades, bonus, math + czech, local, total, status))
    counts = Counter(row[-1] for row in rows)
    if len(rows) != 535 or counts != dict(zip(STATUSES, (60, 51, 88, 335, 1))):
        raise ValueError(f"Unexpected row/status counts: {len(rows)}, {counts}")
    if min(r[4] for r in rows if r[-1] == "assigned") != CUTOFF or max(
        r[4] for r in rows if r[-1] == "capacity"
    ) != CUTOFF:
        raise ValueError("Unexpected assigned/capacity boundary")
    return rows


def _subject(raw):
    if raw <= 9:
        return Fraction(0)
    if raw <= 27:
        return Fraction(raw - 9, 2)
    if raw <= 47:
        return Fraction(raw - 18)
    return Fraction(30)


def _number(value):
    """Use exact fractions where the illustrative inverse is recurring."""
    denominator = value.denominator
    while denominator % 2 == 0:
        denominator //= 2
    while denominator % 5 == 0:
        denominator //= 5
    if denominator == 1:
        from decimal import Decimal
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return str(value)


def _raw_crossing(required, strict=False):
    # Adjusted local points are nonnegative and capped at 30; the raw scale
    # reaches 30 exactly at 27. Equality at a positive threshold is attainable.
    if required > 30 or (required == 30 and strict):
        return "impossible (30 adjusted maximum)"
    if required <= 0:
        return "> 7" if strict and required == 0 else ">= 0"
    return ("> " if strict else ">= ") + _number(7 + required * Fraction(2, 3))


def _targets():
    result = []
    for raw_total in (55, 60, 65, 70, 75, 80):
        half = raw_total // 2
        for offset in (0, 5, 10, 15):
            low, high = half - offset, raw_total - half + offset
            if low < 0 or high > 50:
                continue
            for math, czech in sorted({(low, high), (high, low)}):
                jpz = _subject(math) + _subject(czech)
                for other in (0, 1, 2, 4):
                    eligibility_need = ELIGIBILITY - jpz
                    boundary_need = CUTOFF - jpz - other
                    needed = max(Fraction(0), eligibility_need, boundary_need)
                    strict = boundary_need >= max(Fraction(0), eligibility_need)
                    if needed > 30:
                        label = "impossible: eligibility or cutoff exceeds local maximum"
                    elif jpz + other + needed == CUTOFF:
                        label = ("exact cutoff tie at local maximum; strict crossing impossible"
                                 if needed == 30 else
                                 "exact cutoff tie; admission unresolved")
                    else:
                        label = "above cutoff at eligibility crossing; no tie"
                    result.append({
                        "raw_total": raw_total, "raw_mat": math, "raw_cj": czech,
                        "adjusted_mat": _number(_subject(math)),
                        "adjusted_cj": _number(_subject(czech)),
                        "adjusted_jpz": _number(jpz), "grades_plus_bonus": other,
                        "needed_adjusted_local": _number(needed), "crossing_label": label,
                        "raw_local_at_or_above_cutoff": _raw_crossing(needed),
                        "raw_local_strictly_above_cutoff": _raw_crossing(needed, strict),
                        "interpretation": "Illustrative pre-equating raw scale; >=45 exam eligibility and observed 57.25 boundary; ties do not determine admission",
                    })
    return result


def _category(jpz, local, total):
    if jpz + local < ELIGIBILITY:
        return "ineligible"
    if total > CUTOFF:
        return "above"
    if total == CUTOFF:
        return "at"
    return "below"


def _sensitivity(rows):
    cohort = [r for r in rows if r[-1] in ("assigned", "capacity")
              and r[2] + r[3] >= ELIGIBILITY]
    if not cohort:
        raise ValueError("Empty sensitivity cohort")
    median = statistics.median(r[3] for r in cohort)
    result = []

    def add(kind, scenario, status="", before="", after="", count="", detail=""):
        result.append(dict(record_type=kind, scenario=scenario, published_status=status,
                           observed_category=before, scenario_category=after,
                           count=count, detail=detail))

    add("metadata", "cohort", count=len(cohort), detail=(
        "Published scored assigned/capacity rows with adjusted JPZ+local >=45; "
        f"median adjusted local={_number(median)}; fixed cutoff=57.25; no counterfactual assignment claims"))
    add("metadata", "jpz_only", detail=(
        "Not calculated: no defensible JPZ-only capacity cutoff is published; "
        "57.25 is a combined-score threshold"))
    for status in STATUSES:
        group = [r for r in rows if r[-1] == status]
        for eligible in (False, True):
            count = sum((r[2] + r[3] >= ELIGIBILITY) == eligible for r in group)
            if status == "withdrawn":
                label = "withdrawn; ordinary eligibility not a decision test"
            elif eligible == (status != "conditions"):
                label = "ordinary eligibility consistent with published status"
            else:
                label = "exception: ordinary eligibility differs from published status"
            add("eligibility_check", "published", status, after="eligible" if eligible else "ineligible",
                count=count, detail=label)

    for scenario in ("observed", "median_local", "zero_bonus"):
        transitions = Counter()
        changed = Counter()
        for grades, bonus, jpz, local, total, status in cohort:
            before = _category(jpz, local, total)
            new_local = median if scenario == "median_local" else local
            new_bonus = 0 if scenario == "zero_bonus" else bonus
            after = _category(jpz, new_local, grades + new_bonus + jpz + new_local)
            transitions[status, before, after] += 1
            if before != after:
                changed[status] += 1
        for status in ("assigned", "capacity"):
            add("category_changes", scenario, status, count=changed[status],
                detail="Count changing fixed-threshold category, not assignment")
            for before in CATEGORIES:
                for after in CATEGORIES:
                    add("transition", scenario, status, before, after,
                        transitions[status, before, after],
                        "Published status retained; ties unresolved; no reassignment inferred")
    return result


def _write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_reckovice(output: Path):
    """Write aggregate-only targets and sensitivity CSVs to an output directory."""
    rows = _read_results()
    targets, sensitivity = _targets(), _sensitivity(rows)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    _write(output / "reckovice_targets.csv", targets)
    _write(output / "reckovice_sensitivity.csv", sensitivity)
