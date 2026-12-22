"""Anonymized, explicitly ranked records from the 2026 school results."""

import re
import subprocess
from pathlib import Path


_EXPECTED = {
    "bigy_2026.pdf": (364, 60, 16),
    "bystrc_2026.pdf": (30, 30, 336),
}
_RANKED_ROW = re.compile(r"\s*(\d+)\s+(\d{6})\s+(.*)")
_UNRANKED_ROW = re.compile(r"\s+(\d{6})\s+(.*)")


def _extract(pdf):
    path = Path(__file__).with_name(pdf)
    return subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        check=True, capture_output=True, text=True,
    ).stdout


def _numeric(text):
    value = float(text.replace(",", "."))
    return int(value) if value.is_integer() else value


def _bigy(line, match):
    fields = match.group(3).split()
    if len(fields) < 8:
        raise ValueError("Malformed Biskupské gymnázium row")
    score = _numeric(fields[0]) + _numeric(fields[1])
    decision_at = next((i for i, field in enumerate(fields) if field in ("ANO", "NE")), None)
    if decision_at is None:
        raise ValueError("Missing Biskupské gymnázium admission decision")
    decision = fields[decision_at]
    label = " ".join(fields[decision_at + 1:])
    return score, ("assigned_here" if decision == "ANO" else label or "other")


def _bystrc(line, match):
    fields = match.group(3).split()
    # ČJL + MA is printed as a decimal-comma value after the total score.
    if len(fields) < 14:
        raise ValueError("Malformed Brno-Bystrc row")
    czech, math = _numeric(fields[2]), _numeric(fields[3])
    shown_sum = _numeric(fields[5])
    score = czech + math
    if abs(score - shown_sum) > 0.051:
        raise ValueError("Č+M sum mismatch in Brno-Bystrc row")
    # The first decision is criteria met; the second is admission.
    decision_at = next(
        (i for i in range(len(fields) - 1) if fields[i] in ("ANO", "NE")
         and fields[i + 1] in ("ANO", "NE")),
        None,
    )
    if decision_at is None:
        raise ValueError("Missing Brno-Bystrc admission decision")
    decision = fields[decision_at + 1]
    label = " ".join(fields[decision_at + 2:])
    return score, ("assigned_here" if decision == "ANO" else label or "other")


def _records(pdf, parser):
    ranked_expected, assigned_expected, unranked_expected = _EXPECTED[pdf]
    records = []
    assigned = 0
    unranked = 0
    for line in _extract(pdf).splitlines():
        match = _RANKED_ROW.match(line)
        if match:
            rank = int(match.group(1))
            score, outcome = parser(line, match)
            records.append((score, rank, outcome))
            assigned += outcome == "assigned_here"
        else:
            unranked_match = _UNRANKED_ROW.match(line)
            if unranked_match and re.search(r"\b(?:ANO|NE)\b", unranked_match.group(2)):
                unranked += 1
    actual = (len(records), assigned, unranked)
    expected = (ranked_expected, assigned_expected, unranked_expected)
    if actual != expected:
        raise ValueError(f"Unexpected {pdf} counts: got {actual}, expected {expected}")
    return records


def extra_records():
    """Return (raw Č+M score, printed numeric rank, outcome), without IDs.

    Unranked applicants are deliberately omitted because these tables do not
    print a numeric rank for them.
    """
    return {
        "Biskupské gymnázium": _records("bigy_2026.pdf", _bigy),
        "Brno-Bystrc": _records("bystrc_2026.pdf", _bystrc),
    }
