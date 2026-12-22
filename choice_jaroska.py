"""Local admission outcome summaries for the 2026 Jaroška entrance exams."""

import csv
import re
import subprocess
from collections import Counter
from pathlib import Path

from choice_profiles import tier


_ROW = re.compile(r"\s*(nesplnil|nekonal|\d+\.)\s+(\d{6})\s+(.*)", re.IGNORECASE)
_EXPECTED = {
    2025: {
        "General": (467, 30, 105, 98, 234, 5),
        "Math": (247, 30, 40, 61, 116, 3),
    },
    2026: {
        "General": (460, 32, 108, 129, 191, 4),
        "Math": (233, 32, 60, 59, 82, 1),
    },
}
_COLUMNS = (
    "track", "tier", "applications", "assigned_here",
    "assigned_higher_elsewhere", "rejected_capacity", "rejected_conditions",
    "not_displaced", "conditional_share",
)


def _number(value):
    return None if value in ("-", "–") else float(value.replace(",", "."))


def _parse_pdf_records(path, *, subject_pairs=False):
    text = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        check=True, capture_output=True, text=True,
    ).stdout
    rows = []
    for line in text.splitlines():
        match = _ROW.match(line)
        if not match:
            continue
        printed_rank, _applicant_id, fields = match.groups()
        rank = int(printed_rank.rstrip(".")) if printed_rank.endswith(".") else None
        fields = fields.split()
        if len(fields) < 8:
            raise ValueError(f"Malformed applicant row: {line!r}")
        czech, math, published_sum = map(_number, fields[:3])
        if (czech is None) != (math is None) or (czech is None) != (published_sum is None):
            raise ValueError(f"Incomplete exam scores: {line!r}")
        score = None if czech is None else czech + math
        if score is not None and abs(score - published_sum) > 0.051:
            raise ValueError(f"Exam score sum mismatch: {line!r}")

        # The intervening columns are Czech and math tiebreakers, additional
        # points and the final total; parsing them also checks the fixed layout.
        tiebreakers_and_points = fields[3:7]
        if len(tiebreakers_and_points) != 4:
            raise ValueError(f"Malformed points columns: {line!r}")
        for value in tiebreakers_and_points:
            if value not in ("-", "–"):
                float(value.replace(",", "."))
        decision = fields[7]
        note = " ".join(fields[8:]).casefold()
        if decision not in ("ANO", "NE"):
            raise ValueError(f"Unknown admission decision: {line!r}")

        if decision == "ANO":
            outcome = "assigned_here"
        elif "jinou školu" in note:
            outcome = "assigned_higher_elsewhere"
        elif "kapacit" in note:
            outcome = "rejected_capacity"
        elif "zkoušku" in note or "podmín" in note:
            outcome = "rejected_conditions"
        else:
            raise ValueError(f"Unrecognized rejection note: {line!r}")
        rows.append(
            (czech, math, rank, outcome) if subject_pairs else (score, rank, outcome)
        )
    return rows


def _parse_pdf(path):
    return [(score, outcome) for score, _rank, outcome in _parse_pdf_records(path)]


def jaroska_records(year, track, *, subject_pairs=False):
    """Return published track records, optionally with separate subject scores."""
    if year not in (2025, 2026):
        raise ValueError(f"Unsupported Jaroška year: {year}")
    if track not in ("General", "Math"):
        raise ValueError(f"Unknown Jaroška track: {track}")
    suffix = "vseob" if track == "General" else "mat"
    path = Path(__file__).resolve().parent / f"jaroska_{suffix}_{year}.pdf"
    return _parse_pdf_records(path, subject_pairs=subject_pairs)


def write_jaroska_local(output: Path, *, year=2026):
    """Parse both published PDFs and write track/score-band outcome counts.

    ``not_displaced`` excludes applicants explicitly accepted at another
    school. ``conditional_share`` is the share assigned here among those not
    displaced (empty when that denominator is zero).
    """
    root = Path(__file__).resolve().parent
    tracks = {name: jaroska_records(year, name) for name in ("General", "Math")}
    all_rows = []
    grouped = {}
    outcomes = (
        "assigned_here", "assigned_higher_elsewhere",
        "rejected_capacity", "rejected_conditions",
    )
    for track_name, pdf in tracks.items():
        rows = [(score, outcome) for score, _rank, outcome in tracks[track_name]]
        counts = Counter(outcome for _score, outcome in rows)
        missing = sum(score is None for score, _outcome in rows)
        actual = (
            len(rows), counts["assigned_here"], counts["assigned_higher_elsewhere"],
            counts["rejected_capacity"], counts["rejected_conditions"], missing,
        )
        if actual != _EXPECTED[year][track_name]:
            raise ValueError(f"Unexpected {track_name} totals: {actual}")
        grouped[track_name] = rows
        all_rows.extend(rows)

    grouped["all"] = all_rows
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "jaroska_local.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=_COLUMNS)
        writer.writeheader()
        for track_name, rows in grouped.items():
            bands = {}
            for score, outcome in rows:
                band = tier(score)
                entry = bands.setdefault(band, Counter())
                entry["applications"] += 1
                entry[outcome] += 1
            for band in sorted(bands):
                counts = bands[band]
                not_displaced = counts["applications"] - counts["assigned_higher_elsewhere"]
                writer.writerow({
                    "track": track_name,
                    "tier": band,
                    "applications": counts["applications"],
                    **{outcome: counts[outcome] for outcome in outcomes},
                    "not_displaced": not_displaced,
                    "conditional_share": (
                        counts["assigned_here"] / not_displaced if not_displaced else ""
                    ),
                })
