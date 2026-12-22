"""Write a standalone, pairwise Sankey diagram of assigned and listed schools."""

from collections import defaultdict
from html import escape
from pathlib import Path
import textwrap


_COLORS = (
    "#3976b9", "#cb6342", "#32866d", "#9163a9", "#b48628",
    "#4e8d9f", "#bd6480", "#71873e", "#796fbd", "#bd7840",
    "#398b88", "#a96365",
)
_MISSING = {"", "missing", "(missing)", "[missing]", "none", "null",
            "no choice", "unidentified", "neuvedeno", "neuvedená",
            "neuvedena", "nezadáno", "nezadano"}


def _xml(value):
    # XML 1.0 does not permit control characters, even as character references.
    text = str(value)
    text = "".join(c if c in "\t\n\r" or 0x20 <= ord(c) <= 0xD7FF
                   or 0xE000 <= ord(c) <= 0xFFFD
                   or 0x10000 <= ord(c) <= 0x10FFFF else "\ufffd" for c in text)
    return escape(text, quote=True)


def _label(value):
    return "Missing" if value is None or not str(value).strip() else str(value)


def _missing(label):
    return label.strip().casefold() in _MISSING


def write_sankey(path, year, paths, *, first_label="1st assigned", cohort_label=None,
                 thresholds=None):
    """Write an SVG showing aggregated counts for each adjacent school pair."""
    totals = [defaultdict(int) for _ in range(3)]
    pairs = [defaultdict(int) for _ in range(2)]
    for key, count in paths.items():
        if not isinstance(key, tuple) or len(key) != 3:
            raise ValueError("each path must be a tuple of three labels")
        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise ValueError("path counts must be positive integers")
        labels = tuple(_label(label) for label in key)
        for column, label in enumerate(labels):
            totals[column][label] += count
        for column in range(2):
            pairs[column][labels[column], labels[column + 1]] += count

    order = [sorted(column, key=lambda s: (_missing(s), s.casefold(), s))
             for column in totals]
    visible = [{label for label, count in column.items() if count >= 3}
               for column in totals]
    ranks = [{label: i for i, label in enumerate(column)} for column in order]
    total = sum(totals[0].values())
    scale = 850 / total if total else 1
    node_width, gap, top, padding = 280, 320, 170 if thresholds is not None else 145, 22
    xs = [40 + i * (node_width + gap) for i in range(3)]
    positions = [{}, {}, {}]
    wrapped = {}
    bottoms = []
    for column in range(3):
        y = top
        for label in order[column]:
            if label not in visible[column]:
                continue
            lines = textwrap.wrap(label, width=15, break_long_words=True,
                                  break_on_hyphens=False) or ["Missing"]
            wrapped[column, label] = lines
            height = max(len(lines) * 21 + 40, totals[column][label] * scale + 16)
            positions[column][label] = (y, height)
            y += height + padding
        bottoms.append(y - padding if visible[column] else top)
    height = max(300, max(bottoms) + 60)
    width = xs[-1] + node_width + 40

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height:.1f}" viewBox="0 0 {width} {height:.1f}" role="img" aria-labelledby="title desc">',
        f'<title id="title">School choices, {_xml(year)}</title>',
        '<desc id="desc">Nodes with counts below 3 applicants and ribbons below 10% of their source box count are hidden; node totals may exceed visible ribbons. Ribbons aggregate counts for adjacent school pairs in each transition. The two transitions are regrouped independently, so ribbon positions do not trace individual paths across the middle school. Exact three-school paths remain in the CSV.</desc>' if thresholds is None else
        '<desc id="desc">Nodes with counts below 3 applicants and ribbons below 10% of their source box count are hidden; node totals may exceed visible ribbons. Ribbons aggregate counts for adjacent school pairs in each transition. The two transitions are regrouped independently, so ribbon positions do not trace individual paths across the middle school. Exact three-school paths remain in the CSV. Gray ribbons indicate a higher observed admission-proxy threshold at the next choice when both thresholds are known; this color does not imply a safer choice.</desc>',
        '<rect width="100%" height="100%" fill="#fff"/>',
        f'<text x="40" y="34" font-family="sans-serif" font-size="24" font-weight="bold" fill="#172536">School choices — {_xml(year)}</text>',
        '<text x="40" y="61" font-family="sans-serif" font-size="14" fill="#37495a">Nodes below 3 applicants and ribbons below 10% of source box are hidden; node totals may exceed visible ribbons. Adjacent-pair transitions are regrouped independently.</text>',
    ]
    if cohort_label is not None:
        svg.append(f'<text x="40" y="86" font-family="sans-serif" font-size="14" fill="#37495a">{_xml(cohort_label)} (n={total:,})</text>')
    if thresholds is not None:
        svg.append('<text x="40" y="111" font-family="sans-serif" font-size="14" fill="#37495a">Gray: higher observed threshold at next choice. Color does not imply a safer choice.</text>')
    for x, heading in zip(xs, (first_label, "2nd listed", "3rd listed")):
        svg.append(f'<text x="{x}" y="{140 if thresholds is not None else 115}" font-family="sans-serif" font-size="20" font-weight="bold" fill="#172536">{_xml(heading)}</text>')

    for column in range(2):
        pair_order = sorted((pair for pair, count in pairs[column].items()
                             if count * 10 >= totals[column][pair[0]]
                             and pair[0] in visible[column]
                             and pair[1] in visible[column + 1]), key=lambda pair: tuple(
            ranks[column + i][label] for i, label in enumerate(pair)))
        outgoing = {}
        incoming = {}
        for label in order[column]:
            if label not in visible[column]:
                continue
            y, h = positions[column][label]
            outgoing[label] = y + (h - totals[column][label] * scale) / 2
        for label in order[column + 1]:
            if label not in visible[column + 1]:
                continue
            y, h = positions[column + 1][label]
            incoming[label] = y + (h - totals[column + 1][label] * scale) / 2
        starts, ends = {}, {}
        for pair in pair_order:
            a, b = pair
            starts[pair] = outgoing[a]
            outgoing[a] += pairs[column][pair] * scale
            ends[pair] = incoming[b]
            incoming[b] += pairs[column][pair] * scale
        x1, x2 = xs[column] + node_width, xs[column + 1]
        mid = (x1 + x2) / 2
        for pair in pair_order:
            a, b = pair
            count = pairs[column][pair]
            y1, y2, thick = starts[pair], ends[pair], count * scale
            source_threshold = thresholds.get(a) if thresholds is not None else None
            destination_threshold = thresholds.get(b) if thresholds is not None else None
            gray = (source_threshold is not None and destination_threshold is not None
                    and destination_threshold > source_threshold)
            color = ("#777777" if gray else
                     "#d28b24" if _missing(a) else _COLORS[ranks[column][a] % len(_COLORS)])
            d = (f'M {x1} {y1:.3f} C {mid} {y1:.3f} {mid} {y2:.3f} {x2} {y2:.3f} '
                 f'L {x2} {y2 + thick:.3f} C {mid} {y2 + thick:.3f} {mid} {y1 + thick:.3f} {x1} {y1 + thick:.3f} Z')
            level = " → ".join(_xml(heading) for heading in
                                (first_label, "2nd listed", "3rd listed")[column:column + 2])
            labels = " → ".join(_xml(label) for label in pair)
            cutoff = (f"; observed thresholds: {_xml(source_threshold)} → {_xml(destination_threshold)}"
                      if thresholds is not None and source_threshold is not None
                      and destination_threshold is not None else "")
            svg.append(f'<path d="{d}" fill="{color}" fill-opacity="0.62"><title>{level}: {labels}: {count:,} applicants{cutoff}</title></path>')

    for column in range(3):
        for label in order[column]:
            if label not in visible[column]:
                continue
            x = xs[column]
            y, h = positions[column][label]
            missing = _missing(label)
            color = "#bc7616" if missing else _COLORS[ranks[column][label] % len(_COLORS)]
            background = "#fff1d2" if missing else "#f6f9fc"
            svg.append(f'<g><title>{_xml(label)}: {totals[column][label]:,} applicants</title>')
            svg.append(f'<rect x="{x}" y="{y:.3f}" width="{node_width}" height="{h:.3f}" rx="4" fill="{background}" stroke="{color}" stroke-width="2"/>')
            svg.append(f'<rect x="{x}" y="{y:.3f}" width="7" height="{h:.3f}" fill="{color}"/>')
            for i, line in enumerate(wrapped[column, label]):
                svg.append(f'<text x="{x + 17}" y="{y + 23 + i * 21:.3f}" font-family="sans-serif" font-size="16" fill="#172536">{_xml(line)}</text>')
            svg.append(f'<text x="{x + 17}" y="{y + 23 + len(wrapped[column, label]) * 21:.3f}" font-family="sans-serif" font-size="15" font-weight="bold" fill="#34495e">{totals[column][label]:,} applicants</text></g>')
    if not total:
        svg.append('<text x="40" y="175" font-family="sans-serif" font-size="17" fill="#37495a">No paths to display.</text>')
    svg.append('</svg>')
    Path(path).write_text('\n'.join(svg) + '\n', encoding="utf-8")
