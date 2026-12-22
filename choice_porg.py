"""Local-choice benchmark from the published PORG Brno 2026 results."""

import csv
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from choice_profiles import TIERS, tier


def porg_records(year=2026, *, subject_pairs=False):
    """Return score/rank/outcome records, or subject scores with rank/outcome."""
    if year not in (2025, 2026):
        raise ValueError(f"Unsupported PORG results year: {year}")
    pdf = Path(__file__).with_name(f"PORG_{year}.pdf")
    try:
        text = subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Could not extract {pdf}; install pdftotext and verify the PDF.") from exc

    lines = text.splitlines()
    if year == 2025:
        records = []
        for line in lines:
            match = re.match(r"\s*\d+\s+(\d+|nesplnil)\s+(ANO|NE)\b(.*)$", line)
            if not match:
                continue
            rank_text, decision, remainder = match.groups()
            rank = int(rank_text) if rank_text.isdigit() else None
            fields = remainder.split()
            if len(fields) < 5:
                raise ValueError(f"Could not parse scores in PORG results: {line.strip()}")
            reason = " ".join(fields[:-5]).casefold()
            cj_text, math_text = fields[-5:-3]
            cj = int(cj_text) if cj_text.isdigit() else None
            math = int(math_text) if math_text.isdigit() else None
            score = cj + math if cj is not None and math is not None else None
            if decision == "ANO":
                status = "assigned_here"
            elif "priorit" in reason:
                status = "assigned_higher"
            elif "kapacit" in reason:
                status = "rejected_capacity"
            elif "podm" in reason:
                status = "rejected_conditions"
            else:
                raise ValueError(f"Unrecognized rejection reason in PORG results: {line.strip()}")
            records.append((cj, math, rank, status) if subject_pairs else (score, rank, status))

        assigned = sum(record[-1] == "assigned_here" for record in records)
        if len(records) != 75 or assigned != 26:
            raise ValueError(
                f"Expected 75 PORG applicants and 26 locally assigned, parsed "
                f"{len(records)} applicants and {assigned} assigned; verify the PDF/layout parser."
            )
        return records

    headers = [line for line in lines if "Registrační číslo" in line]
    if not headers:
        raise ValueError(f"Could not find the results table header in {pdf}.")

    def score_offsets(header):
        cj_start = header.find("Čj")
        math_start = header.find("M", cj_start + 2)
        osp_start = header.find("OSP", math_start + 1)
        if min(cj_start, math_start, osp_start) < 0:
            raise ValueError(f"Could not identify Čj and M score columns in {pdf}.")
        return cj_start, math_start, osp_start

    score_columns = score_offsets(headers[0])
    if not score_columns:
        raise ValueError(f"Could not identify Čj and M score columns in {pdf}.")

    records = []
    for line in lines:
        if "Registrační číslo" in line:
            score_columns = score_offsets(line)
            continue
        match = re.match(r"\s*\d+\s+(\d+|nesplnil)\s+(ANO|NE)\b(.*)$", line)
        if not match:
            continue
        rank_text, decision, remainder = match.groups()
        rank = int(rank_text) if rank_text.isdigit() else None
        cj_start, math_start, osp_start = score_columns
        reason = remainder[: max(0, cj_start - match.start(3))].casefold()

        # Header offsets are absolute line positions; tables keep those score columns aligned.
        cj_text = line[cj_start:math_start].strip()
        math_text = line[math_start:osp_start].strip()
        cj = int(cj_text) if cj_text.isdigit() else None
        math = int(math_text) if math_text.isdigit() else None
        score = cj + math if cj is not None and math is not None else None
        higher = decision == "NE" and ("priorit" in reason or "priorit" in remainder.casefold())
        if decision == "ANO":
            status = "assigned_here"
        elif higher:
            status = "assigned_higher"
        elif "kapacit" in reason:
            status = "rejected_capacity"
        elif "podm" in reason:
            status = "rejected_conditions"
        else:
            raise ValueError(f"Unrecognized rejection reason in PORG results: {line.strip()}")
        records.append((cj, math, rank, status) if subject_pairs else (score, rank, status))

    assigned = sum(record[-1] == "assigned_here" for record in records)
    if len(records) != 109 or assigned != 26:
        raise ValueError(
            f"Expected 109 PORG applicants and 26 locally assigned, parsed "
            f"{len(records)} applicants and {assigned} assigned; verify the PDF/layout parser."
        )
    return records


def write_porg_local(output: Path, *, year=2026):
    """Write anonymized score-tier totals for the year's PORG ranking."""
    records = porg_records(year)
    applicants = [(tier(score), outcome, rank) for score, rank, outcome in records]
    local_ranks = [rank for _score_tier, status, rank in applicants if status == "assigned_here" and rank is not None]
    if not local_ranks:
        raise ValueError("Could not derive the last assigned local rank from PORG results.")
    last_assigned_rank = max(local_ranks)

    groups = defaultdict(list)
    for score_tier, status, rank in applicants:
        groups[score_tier].append((status, rank))
        groups["all"].append((status, rank))

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    columns = (
        "tier", "total_applicants", "assigned_here", "assigned_higher",
        "rejected_capacity", "rejected_conditions", "not_displaced",
        "higher_assigned_rank_better_than_32",
    )
    with (output / "porg_local.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for score_tier in (*TIERS, "all"):
            rows = groups[score_tier]
            counts = {name: sum(status == name for status, _rank in rows) for name in (
                "assigned_here", "assigned_higher", "rejected_capacity", "rejected_conditions"
            )}
            writer.writerow({
                "tier": score_tier,
                "total_applicants": len(rows),
                **counts,
                "not_displaced": len(rows) - counts["assigned_higher"],
                "higher_assigned_rank_better_than_32": sum(
                    status == "assigned_higher" and rank is not None and rank < last_assigned_rank
                    for status, rank in rows
                ),
            })
