# Technical guide: Brno eight-year gymnasium admissions

This guide describes the methods used for the 2022–2026 comparisons. This release includes analysis code and selected aggregate outputs, not every report or intermediate artifact. Available choice-analysis outputs are the [summary](comparison_2022_2026/primary_choices/fallback_thresholds/summary.csv) and [fallback thresholds](comparison_2022_2026/primary_choices/fallback_thresholds/thresholds.csv). These are descriptive analyses of first-round records, not admission forecasts.

## Reading the admission heatmaps

In both the 2026 guide and historical raw-score maps, a cell is **assigned at this school / applicants who reached it and were not assigned to a higher-listed choice**, at the stated score or score band. It is not assigned divided by all applicants or by everyone who listed the school. School-specific criteria failures remain in the denominator: they reached the school but were not assigned there. Check each cell's count; small denominators can make rates look decisive when they are not. Jaroška’s tracks are pooled where the Cermat workbook has no track identity; the 2024 workbook also pools them.

Score plots show raw combined Czech + maths JPZ for the identifiable Brno K/81 pool in 2024–2026. Subject plots use each applicant’s **better score in that subject** where both scores are available. Exceedance tables count scores **at or above** each whole-point threshold. Percentile maps instead place an applicant in the same-year Brno pool using tie midranks (share below plus half the share tied); thus a percentile is relative standing, not a JPZ score. School rows are sorted by the interpolated threshold where the cumulative assignment share first crosses 90%, including small nonempty cells.

These are not equated exams: a percentile helps compare relative position in each year's observed pool, but does not make different tests equivalent or control for cohort, preparation, applicants, capacity, preferences, or school criteria. Cermat applicant-level centralized assignments begin in 2024. Pre-2024 school offers are not comparable central placements, and the historical school workbooks lack applicant-level combined scores; no earlier admission rates or score distributions are substituted. The normalized local-standing view is a separate comparison of paired JPZ scores and published local ranks, not an assignment-rate view.

## Keep the fallback proxy separate

The fallback screen in the choice analysis is a **proxy**, not a reproduction of the admission heatmap. Its school/year estimate is the lowest whole-number raw JPZ score for which **more than 90%** of at least **10 scored applicants who reached the school at or above that score** were assigned there. It uses all who reached the school, not only the first-choice cohort; local criteria still matter. Unsupported school/year comparisons are omitted. Jaroška is pooled, and PORG’s shared campus key in 2026 cannot identify Brno applicants separately. Verified local PDFs can report school outcomes but do not repair that applicant-level identity gap.

Across 2024–2026, **1,243** applicants were unassigned and below both proxy thresholds in a failed adjacent uphill choice pair. Of those, **324** met a proxy threshold at one or more lower-threshold Brno schools not already listed; this is score-fit, not an offer estimate. A capacity-gap matching found **5** possible placements (3 in 2024, 2 in 2025, none in 2026), assuming apparent vacancies could be used and local conditions met. It does not model displacement at full schools, later rounds, or guarantee admission. In the Sankey SVGs, ribbons under **10% of their source box** are hidden for readability; analysis counts include those flows. The CSVs retain counts.

## Sources and reproduction

Official first-round applicant and programme-roster workbooks are published by [Cermat](https://data.cermat.gov.cz/data-a-analyticke-vystupy-jednotna-prijimaci-zkouska/datove-soubory.html). Obtain the applicant workbooks `PZ{year}_kolo1_uchazeci_prihlasky_vysledky.xlsx` and corresponding roster workbooks `PZ{year}_kolo1_skolobory_prihlasky.xlsx`, as well as the relevant school result PDFs, to reproduce the analyses. These inputs are not bundled with this release. Nor are individual applicant workbooks, local result PDFs, exact choice paths, or row-level scatter outputs. School PDFs provide published ranking/outcome detail where cited but do not replace applicant-level records; checks include the shared PORG identifier and conflicting-assignment validation. The 2019–2023 historical registration analysis uses separate school-level workbooks, not applicant scores.

From the project root, rebuild the principal analyses with:

```sh
python compare_brno.py
python brno_exceedance.py
python brno_primary.py
python brno_primary_variants.py
python brno_fallbacks.py
```

These commands are for a complete local source checkout with the required workbooks and, for local-PDF comparisons, school PDFs; they do not fetch inputs and cannot rebuild from this release alone. They may also create excluded artifacts, including individual applicant workbooks, exact choice paths, and row-level scatter outputs. `compare_brno.py` requires `openpyxl` and Poppler `pdftotext`.
