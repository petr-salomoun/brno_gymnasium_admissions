"""Extract Brno eight-year gymnasium applications, results, and assignments."""

from math import isclose, isfinite
from pathlib import Path

from openpyxl import load_workbook


BASE = Path(__file__).resolve().parent
KKOV = "79-41-K/81"
SPECIAL_NAME = "Gymnázium třída Kapitána Jaroše"
PORG_REDIZO = "600006018"


def load(
    *, year=2026, porg_proxy=False, national_stats=None, subject_scores=None,
    primary_choice_rows=None, first_listed_rows=None,
):
    """Return school aggregates and applicants' raw JPZ points, choices, and assignment slots.

        Percent scores are 0–100 per subject, each worth up to 50 points; their
        sum is therefore divided by two. ``_prijat`` code 1 means admitted and 2
        means not admitted. The assignment slot is the original 1–5 slot for
        any programme, or None if no slot has admission code 1. When present,
        the published total is checked against the two components (allowing
        minor floating-point rounding).
        If ``subject_scores`` is provided, it receives (Czech, math) scores in
        raw /50 points for scored applicants with choices, in the same order as
        nonmissing combined scores.
        If ``first_listed_rows`` is provided, it receives
        (score, raw_preferences, assignment_slot) for retained choices whose
        raw first preference is a Brno K/81 programme. ``raw_preferences`` is a
        three-item tuple of (REDIZO, KKOV) tuples, with missing values as None.
    """
    schools_file = BASE / f"PZ{year}_kolo1_skolobory_prihlasky.xlsx"
    applicants_file = BASE / f"PZ{year}_kolo1_uchazeci_prihlasky_vysledky.xlsx"
    schools_book = load_workbook(schools_file, read_only=True, data_only=True)
    applicants_book = load_workbook(applicants_file, read_only=True, data_only=True)
    try:
        sheet = schools_book.active
        headers = next(sheet.iter_rows(values_only=True))
        col = {header: index for index, header in enumerate(headers)}
        schools = {}
        municipalities_by_redizo = {}
        for row in sheet.iter_rows(min_row=2, values_only=True):
            if row[col["KKOV"]] != KKOV:
                continue
            redizo = str(row[col["REDIZO"]])
            municipalities_by_redizo.setdefault(redizo, set()).add(row[col["OBEC"]])
            if row[col["OBEC"]] != "Brno":
                continue
            name = SPECIAL_NAME if redizo == "600013481" else row[col["NÁZEV ŠKOLY"]]
            specialization = row[col["ZAMĚŘENÍ OBORU"]] or ""
            capacity = row[col["KAPACITA"]] or 0
            applications = row[col["PŘIHLÁŠKY CELKEM"]] or 0
            first = row[col["PŘIHLÁŠKY - PRIORITA 1"]] or 0
            school = schools.setdefault(
                redizo,
                {"name": name, "capacity": 0, "track_apps": 0, "tracks": []},
            )
            school["capacity"] += capacity
            school["track_apps"] += applications
            school["tracks"].append(
                {
                    "specialization": specialization,
                    "capacity": capacity,
                    "applications": applications,
                    "first": first,
                }
            )
        for redizo, school in schools.items():
            school["municipalities"] = sorted(municipalities_by_redizo[redizo])

        sheet = applicants_book.active
        headers = next(sheet.iter_rows(values_only=True))
        col = {header: index for index, header in enumerate(headers)}
        applicants = []
        brno_redizos = {
            redizo
            for redizo, school in schools.items()
            if school["municipalities"] == ["Brno"]
        }
        for row in sheet.iter_rows(min_row=2, values_only=True):
            c_score = row[col["c_procentni_skor"]]
            m_score = row[col["m_procentni_skor"]]
            if c_score is None or m_score is None:
                score = None
            else:
                c_score, m_score = float(c_score), float(m_score)
                if not (isfinite(c_score) and isfinite(m_score)) or not (
                    0 <= c_score <= 100 and 0 <= m_score <= 100
                ):
                    raise ValueError("JPZ subject percentage score outside 0–100")
                total = row[col["c_m_procentni_skor"]]
                if total is not None and not isclose(
                    float(total), c_score + m_score, abs_tol=0.01
                ):
                    raise ValueError("JPZ total percentage score does not match components")
                score = (c_score + m_score) / 2

            if national_stats is not None and any(
                row[col[f"ss{slot}_kkov"]] == KKOV for slot in range(1, 6)
            ):
                national_stats.setdefault("applicants", 0)
                national_stats["applicants"] += 1
                national_stats.setdefault("scores", [])
                if score is not None:
                    national_stats["scores"].append(score)

            choices = []
            choice_positions = {}
            assigned_slots = []
            for slot in range(1, 6):
                prefix = f"ss{slot}_"
                admission_code = row[col[prefix + "prijat"]]
                reason = row[col[prefix + "duvod_neprijeti"]]
                admitted = (type(admission_code) is int and admission_code == 1) or (
                    isinstance(admission_code, str) and admission_code == "1"
                )
                if year < 2026 and reason:
                    admitted = False
                if admitted:
                    assigned_slots.append(slot)
                redizo = row[col[prefix + "redizo"]]
                if redizo is None:
                    continue
                redizo = str(redizo)
                if redizo == PORG_REDIZO and not porg_proxy:
                    continue
                if (
                    redizo not in brno_redizos
                    and (not porg_proxy or redizo != PORG_REDIZO)
                ) or row[col[prefix + "kkov"]] != KKOV:
                    continue
                if redizo in choice_positions:
                    index = choice_positions[redizo]
                    prior = choices[index]
                    choices[index] = (redizo, prior[1], prior[2] or admitted, prior[3])
                else:
                    choice_positions[redizo] = len(choices)
                    choices.append((redizo, slot, admitted, reason))
            if porg_proxy and any(choice[0] == PORG_REDIZO for choice in choices):
                if not any(
                    choice[0] in brno_redizos and choice[0] != PORG_REDIZO
                    for choice in choices
                ):
                    choices = [choice for choice in choices if choice[0] != PORG_REDIZO]
            choices.sort(key=lambda choice: choice[1])
            if choices:
                if len(assigned_slots) > 1:
                    raise ValueError("applicant has multiple assigned slots")
                assignment_slot = assigned_slots[0] if assigned_slots else None
                if (
                    (
                        first_listed_rows is not None
                        or (primary_choice_rows is not None and assignment_slot == 1)
                    )
                    and row[col["ss1_kkov"]] == KKOV
                    and str(row[col["ss1_redizo"]]) in brno_redizos
                ):
                    raw_preferences = tuple(
                        (
                            str(row[col[f"ss{slot}_redizo"]])
                            if row[col[f"ss{slot}_redizo"]] is not None
                            else None,
                            str(row[col[f"ss{slot}_kkov"]])
                            if row[col[f"ss{slot}_kkov"]] is not None
                            else None,
                        )
                        for slot in range(1, 4)
                    )
                    if primary_choice_rows is not None and assignment_slot == 1:
                        primary_choice_rows.append(raw_preferences)
                    if first_listed_rows is not None:
                        first_listed_rows.append((score, raw_preferences, assignment_slot))
                applicants.append((score, choices, assignment_slot))
                if subject_scores is not None and score is not None:
                    subject_scores.append((c_score / 2, m_score / 2))
        return schools, applicants
    finally:
        schools_book.close()
        applicants_book.close()
