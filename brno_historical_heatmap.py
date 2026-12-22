"""Render historical Brno GY8 maths registrations as a standalone SVG."""

import csv
import html
from pathlib import Path


BASE = Path(__file__).resolve().parent
DATA = BASE / "comparison_2022_2026" / "historical_demand.csv"
OUTPUT = DATA.parent / "historical_demand_heatmap.svg"
YEARS = range(2019, 2024)
JAROSKA_REDIZO = "600013481"
PALETTE = ((255, 246, 204), (49, 91, 135))


def color(value, maximum):
    fraction = value / maximum if maximum else 0
    rgb = tuple(round(start + fraction * (end - start)) for start, end in zip(*PALETTE))
    return "#" + "".join(f"{channel:02x}" for channel in rgb)


def text_color(fill):
    red, green, blue = (int(fill[index:index + 2], 16) for index in (1, 3, 5))
    luminance = (0.299 * red + 0.587 * green + 0.114 * blue)
    return "#142638" if luminance > 145 else "#ffffff"


def main():
    with DATA.open(encoding="utf-8-sig", newline="") as handle:
        records = list(csv.DictReader(handle))

    # Prefer the latest Brno roster label; use historical names only as fallback.
    latest_names = {}
    historical_names = {}
    values = {}
    for row in records:
        redizo = row["REDIZO"]
        year = int(row["year"])
        if year >= 2024 and row["school"]:
            if redizo not in latest_names or year > latest_names[redizo][0]:
                latest_names[redizo] = (year, row["school"])
        elif year in YEARS:
            historical_names.setdefault(redizo, row["school"])
            raw = row["math_applicants"].strip()
            if raw:
                values[redizo, year] = int(float(raw))

    redizos = sorted(set(latest_names) | set(historical_names), key=lambda key: int(key))
    schools = []
    for redizo in redizos:
        name = latest_names.get(redizo, (0, historical_names.get(redizo, redizo)))[1]
        if redizo == JAROSKA_REDIZO:
            name = "Gymnázium třída Kapitána Jaroše (Jaroška)"
        schools.append((redizo, name))

    counts = [count for count in values.values()]
    maximum = max(counts, default=1)
    label_width, cell_width = 440, 145
    left, top, row_height = 44, 178, 48
    width = left + label_width + len(YEARS) * cell_width + 44
    height = top + len(schools) * row_height + 150
    grid_x = left + label_width
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
        '<title id="title">Brno school-level GY8 maths registrations, 2019–2023</title>',
        '<desc id="description">Heatmap of exact historical registered mathematics counts for each school REDIZO. Hatched cells are unavailable.</desc>',
        '<defs><pattern id="missing" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#f1f3f5"/><line x1="0" y1="0" x2="0" y2="8" stroke="#c5cbd1" stroke-width="2"/></pattern>',
        f'<linearGradient id="scale" x1="0" x2="1"><stop offset="0" stop-color="{color(0, maximum)}"/><stop offset="1" stop-color="{color(maximum, maximum)}"/></linearGradient></defs>',
        '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#172b3a}.title{font-size:27px;font-weight:700}.subtitle{font-size:15px}.label{font-size:15px}.year{font-size:16px;font-weight:700}.count{font-size:16px;font-weight:700}.small{font-size:13px;fill:#435463}</style>',
        f'<text class="title" x="{left}" y="42">Brno school-level GY8 maths registrations</text>',
        f'<text class="subtitle" x="{left}" y="70">2019–2023 · registered for mathematics (math_applicants); not unique city applicants, scores or admissions</text>',
        f'<text class="small" x="{left}" y="99">Each row is a school identified by REDIZO; counts use one shared colour scale.</text>',
    ]

    for column, year in enumerate(YEARS):
        x = grid_x + column * cell_width + cell_width / 2
        svg.append(f'<text class="year" x="{x}" y="153" text-anchor="middle">{year}</text>')

    for row_index, (redizo, school) in enumerate(schools):
        y = top + row_index * row_height
        safe_name = html.escape(school)
        svg.append(f'<text class="label" x="{left}" y="{y + 22}">{safe_name}</text>')
        svg.append(f'<text class="small" x="{left}" y="{y + 39}">REDIZO {html.escape(redizo)}</text>')
        for column, year in enumerate(YEARS):
            x = grid_x + column * cell_width
            count = values.get((redizo, year))
            if count is None:
                svg.append(f'<rect x="{x + 2}" y="{y}" width="{cell_width - 4}" height="{row_height - 3}" rx="3" fill="url(#missing)" stroke="#d5dbe0"/>')
                svg.append(f'<title>{safe_name}, {year}: unavailable</title>')
            else:
                fill = color(count, maximum)
                svg.append(f'<rect x="{x + 2}" y="{y}" width="{cell_width - 4}" height="{row_height - 3}" rx="3" fill="{fill}" stroke="#ffffff"/>')
                svg.append(f'<text class="count" x="{x + cell_width / 2}" y="{y + 25}" text-anchor="middle" fill="{text_color(fill)}">{count}</text>')

    legend_y = top + len(schools) * row_height + 28
    legend_x = grid_x
    svg.extend([
        f'<text class="small" x="{legend_x}" y="{legend_y}">Shared scale: registrations</text>',
        f'<rect x="{legend_x + 205}" y="{legend_y - 15}" width="300" height="16" rx="3" fill="url(#scale)" stroke="#aab4bd"/>',
        f'<text class="small" x="{legend_x + 205}" y="{legend_y + 20}">0</text>',
        f'<text class="small" x="{legend_x + 505}" y="{legend_y + 20}" text-anchor="end">{maximum}</text>',
        f'<rect x="{legend_x + 545}" y="{legend_y - 15}" width="30" height="16" fill="url(#missing)" stroke="#c5cbd1"/>',
        f'<text class="small" x="{legend_x + 583}" y="{legend_y - 2}">blank / hatched = unavailable (not zero)</text>',
        f'<text class="small" x="{left}" y="{height - 28}">Source: {html.escape(DATA.relative_to(BASE).as_posix())} · historical math_applicants for GY8 rows</text>',
        '</svg>',
    ])
    OUTPUT.write_text("\n".join(svg) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
