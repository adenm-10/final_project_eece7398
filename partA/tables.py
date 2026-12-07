"""S6 + S8: the values printed in a paper's tables.

The tables are pictures, so they are read by OCR (PaddleOCR, chosen over Tesseract by X2 in experiments/structure.py).
OCR runs once per table, in its own venv, and is cached; the pipeline only reads the cache:

  .venv_ocr/bin/python -m partA.tables ocr --split val      # or --paper <id>, --all; --redo to overwrite
      -> datasets/part_a/table_ocr/<paper_id>__<label>.json

venv (from final_project_eece7398/):
  python -m venv --system-site-packages .venv_ocr
  .venv_ocr/bin/pip install paddlepaddle==3.4.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
  .venv_ocr/bin/pip install paddleocr==3.8.0
"""
import argparse
import json
import os
import re

import pymupdf

from partA.extract import OPERATOR, APPROX, VALUE_RE, candidate, find_names, fits
from partA.normalize import SIZE_UNITS, parse_unit
from partA.read import DATA_DIR, REPO, find_table_regions, load_papers

OCR_DIR = os.path.join(REPO, "datasets", "part_a", "table_ocr")
DPI = 300                                   # same as the OCR study
DET_MODEL = "PP-OCRv6_medium_det"           # paddleocr 3.8's defaults, pinned so an update can't change them
REC_MODEL = "PP-OCRv6_medium_rec"

# S8: boxes -> rows of cells
LINE_TOLERANCE = 0.5     # boxes whose vertical centres differ by less than this x box height share a line
NOTE_WIDTH = 0.5         # a lone box wider than this share of the table, below the last value, is a footnote
NUMBER_START = re.compile(r"^\s*[<>≤≥~≈±+\-−–]*\s*\d")       # a cell that starts with a value: "< −9.9", "~2.0 µs"
JOIN_AFTER = re.compile(r"(@|\bat|\bto|[-–/(])\s*$")           # "-121 @" + "600 kHz" is one wrapped cell
FOOTNOTE_START = re.compile(r"^\s*[*†‡§¶]")
TRAILING_VALUE = re.compile(r"^(?P<label>.*\S)\s+(?P<value>[<>≤≥~≈±+\-−–]?\d[\d.,]*\s?\S*)$")   # "... (OIP3) 14dBm"
THIS_WORK_START = re.compile(r"^\(?\s*(this|proposed|our)\b", re.I)   # "(this" / "work)" starts a new row

# S6: which table, which column or row is the paper's own design
THIS_WORK = re.compile(r"\b(?:this|our)\s+(?:work|design|paper|chip)\b|\bproposed\b", re.I)
CITATION = re.compile(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]")      # "[11]", "[4,10]": a prior work
PERFORMANCE_CAPTION = re.compile(r"perform|summary", re.I)            # a table of the design's own results
DEVICE_CAPTION = re.compile(r"transistor|device|component|sizes|dimension", re.I)   # design variables, later
MIN_VALUE_SHARE = 0.5    # a picked column/row needs this share of value cells (not formulas)
CIRCUIT_WORD = re.compile(r"\s+(?:LNA|OTA|op-?amp|amplifier|ADC|DAC|LDO|PLL|VCO|mixer)s?$", re.I)  # "STD LNA" -> "STD"
VALUE_CELL = re.compile(r"^[\s<>≤≥~≈±+\-−–]*\d[\d.,]*(?:[-–~/]\S*)?\s*[A-Za-zµμΩ°%²]{0,8}(?:\s|$|[@*†‡])")   # "860MHz", "0.6-m", not "2πRfC"

# cells -> S7-format candidates
BRACKET = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]")             # "DC gain(dB)", "S11 [dB]", "(VIN = 1.5 V)"
MARKERS = "*†‡§¶"                                                # footnote marks: "-6.7*"
NOTE_PART = re.compile(rf"([{MARKERS}])\s*([^{MARKERS}]+)")       # "* at 6 GHz † in the 1–4 GHz range"
CELL_CONDITION = re.compile(r"\s*\(([^()]*)\)\s*$")               # "0.6LSB/1.4LSB (after cal.)"
MIN_MAX = re.compile(r"^(?P<a>.+?)\s*min\.?\s*/\s*(?P<b>.+?)\s*max\.?$", re.I)   # "0.36μA min./0.50μA max."
TILDE_RANGE = re.compile(r"^(?P<a>.*\d)\s*~\s*(?P<b>[-−+]?\d.*)$")                # "-14.2~-10"
SIGN_AFTER_NAME = re.compile(r"(?<=\w)[+\-−](?=\s|$)")          # "SR-(V/μS)": the falling slew rate
TECH_LABEL = re.compile(r"^\s*(?:tech\.?|technolog(?:y|ies)|process)\s*$", re.I)

# device-size tables -> design-variable candidates
DEVICE_LABEL = re.compile(r"^\s*(?:M|Q|MN|MP|MD|Mb|Mf)\d+[a-z]?(?:\s*[,–-]\s*\d+)?\s*$")   # "M1", "M3a", "Mb1", "M1,2"
W_HEADER = re.compile(r"^\s*W\b")                          # "W (µm)"
L_HEADER = re.compile(r"^\s*L\b")                          # "L (µm)"
WL_CELL = re.compile(r"^\s*(?:(?P<n>\d+)\s*[*×x]\s*)?\(?\s*(?P<w>\d+(?:\.\d+)?)\s*/\s*(?P<l>\d+(?:\.\d+)?)\s*\)?\s*$")   # "8*(6.15/0.6)"
NUMBER_CELL = re.compile(r"^\s*\d+(?:\.\d+)?\s*$")
DEFAULT_SIZE_UNIT = "µm"           # a size table that prints no unit (1408078 TABLE I) is in µm
CELL_DEVICE = re.compile(r"^\s*(?P<name>[CRL][A-Za-z]{0,2}\d*)\s*=\s*(?P<n>\d+(?:\.\d+)?)\s*(?:\([^()]*\))?\s*$")   # "Cm=7 (one)"
UNIT_FIXES = [(re.compile(r"sqrt\s*Hz"), "√Hz"), (re.compile(r"(?<=/)([µμu])S\b"), r"\1s")]   # "V/μS" is V/µs


def cache_path(paper_id, label):
    return os.path.join(OCR_DIR, f"{paper_id}__{label.replace(' ', '_')}.json")


def load_boxes(paper_id, label):
    """The cached OCR boxes of one table, [[x0, y0, x1, y1, text, score]] in crop pixels; None if not run."""
    path = cache_path(paper_id, label)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)["boxes"]


# ---------------------------------------------------------------- S8: boxes -> header, rows, notes

def group_lines(boxes):
    """Boxes -> lines, top to bottom, each a list of boxes left to right."""
    lines = []
    for b in sorted(boxes, key=lambda b: (b[1] + b[3]) / 2):
        centre, height = (b[1] + b[3]) / 2, b[3] - b[1]
        if lines and abs(centre - lines[-1]["centre"]) < LINE_TOLERANCE * max(height, lines[-1]["height"]):
            lines[-1]["boxes"].append(b)
        else:
            lines.append({"centre": centre, "height": height, "boxes": [b]})
    return [sorted(line["boxes"]) for line in lines]


def column_bands(lines):
    """Columns as (x0, x1), from the full rows: the lines with the most boxes, where that count occurs on at
    least two lines (one label OCR split in two, "Max. S12 @1" | "15GHz ~ 35GHz", must not add a column)."""
    counts = [len(line) for line in lines]
    repeated = [n for n in counts if counts.count(n) >= 2]
    most = max(repeated or counts)
    full = [line for line in lines if len(line) == most]
    return [(min(line[k][0] for line in full), max(line[k][2] for line in full)) for k in range(most)]


def columns_of(box, bands):
    """The column holding the box's centre. A box centred in the gap between two value columns is a merged
    cell ("38 µA" under both "Capacitor Free" and "With Capacitor"): both columns. In the gap after the
    label column: the nearer side."""
    centre = (box[0] + box[2]) / 2
    inside = [k for k, (x0, x1) in enumerate(bands) if x0 <= centre <= x1]
    if inside:
        return inside
    left = [k for k, (x0, x1) in enumerate(bands) if x1 < centre]
    if not left:
        return [0]
    k = left[-1]
    if k + 1 == len(bands):
        return [k]
    if k == 0:
        return [0] if centre - bands[0][1] < bands[1][0] - centre else [1]
    return [k, k + 1]


def line_cells(line, bands):
    """(text per column, value columns filled by one box spanning several: a merged cell, 0-based)."""
    cells, merged = [""] * len(bands), set()
    for box in line:
        columns = columns_of(box, bands)
        reach = [k for k, (x0, x1) in enumerate(bands) if k > 0 and (x0 + x1) / 2 < box[2]]   # past its middle
        tail = TRAILING_VALUE.match(box[4])
        if columns == [0] and reach and tail:     # OCR read label and value as one box: split them
            cells[0] = f"{cells[0]} {tail['label']}".strip()
            cells[reach[-1]] = f"{cells[reach[-1]]} {tail['value']}".strip()
            continue
        for k in columns:
            cells[k] = f"{cells[k]} {box[4]}".strip()
        merged |= {k - 1 for k in columns if k > 0} if len(columns) > 1 else set()
    return cells, merged


def is_value_line(cells):
    return any(NUMBER_START.match(c) for c in cells[1:])


def is_header_line(cells):
    """For lines above the first value line: no row label ("" | "Capacitor Free" | "With Capacitor"), or
    names over several columns ("VCO | Tech. | Frequency | ..."). A lone "Input Voltage Range | VEE < VIN < VCC"
    is a row."""
    return not cells[0] or sum(1 for c in cells[1:] if c) >= 2


def is_note(line, cells, width):
    text = " ".join(b[4] for b in line)
    return bool(FOOTNOTE_START.match(text)) or (len(line) == 1 and line[0][2] - line[0][0] > NOTE_WIDTH * width)


def continues(label, group):
    """A line belongs to the row above when it has no label, or its label goes on from the one above:
    "(VIN = 1.5 V, IOUT = 100 mA)" under "PSRR", "work)" under "(this"."""
    if THIS_WORK_START.match(label):
        return False
    return not label or label.startswith("(") or group["label"].count("(") > group["label"].count(")")


def add_line(group, values, merged):
    """A wrapped cell ("-110 @ 1" / "MHz", "0.36µA min./0.50µA" / "max.") joins the cell above; a new value
    under a value ("-60 dB@10 Hz" / "-60 dB@1 kHz") starts a sub-row with the same label."""
    above = group["rows"][-1]
    if any(v and NUMBER_START.match(v) and NUMBER_START.match(a) and not JOIN_AFTER.search(a)
           for v, a in zip(values, above)):
        group["rows"].append(values)
        group["merged"].append(merged)
    else:
        group["rows"][-1] = [f"{a} {v}".strip() for a, v in zip(above, values)]
        group["merged"][-1] |= merged


def read_table(boxes):
    """OCR boxes of one table -> {"header": [text per column], "rows": [{"label", "cells", "merged"}], "notes": [text]}.
    Column 0 holds the row labels; "cells" are the other columns, "" where the row has nothing; "merged" lists
    the cells (indexes into "cells") printed once across several columns ("38 µA" under both test cases)."""
    lines = group_lines(boxes)
    if not lines:
        return {"header": [], "rows": [], "notes": []}
    bands = column_bands(lines)
    width = max(b[2] for b in boxes)
    cells, merged = zip(*[line_cells(line, bands) for line in lines])
    values = [i for i, c in enumerate(cells) if is_value_line(c)]
    first, last = (values[0], values[-1]) if values else (len(lines), -1)
    n_header = 0
    while n_header < first and is_header_line(cells[n_header]):
        n_header += 1
    header = [" ".join(c[k] for c in cells[:n_header] if c[k]) for k in range(len(bands))]
    groups, notes = [], []
    for i in range(n_header, len(lines)):
        if i > last and is_note(lines[i], cells[i], width):
            notes.append(" ".join(b[4] for b in lines[i]))
        elif groups and continues(cells[i][0], groups[-1]):
            if cells[i][0]:
                groups[-1]["label"] = f"{groups[-1]['label']} {cells[i][0]}"
            add_line(groups[-1], cells[i][1:], merged[i])
        else:
            groups.append({"label": cells[i][0], "rows": [cells[i][1:]], "merged": [set(merged[i])]})
    rows = [{"label": g["label"], "cells": r, "merged": sorted(m)} for g in groups for r, m in zip(g["rows"], g["merged"])]
    return {"header": header, "rows": rows, "notes": notes}


def read_cells(pdf_path, tables):
    """S8: each S3 table with its rows of cells, from the OCR cache.
    Tables that were never OCR'd get "rows": None (listed as skipped later)."""
    paper_id = os.path.basename(pdf_path)[:-4]
    out = []
    for t in tables:
        boxes = load_boxes(paper_id, t["label"])
        cells = read_table(boxes) if boxes is not None else {"header": [], "rows": None, "notes": []}
        out.append({**t, **cells})
    return out


# ---------------------------------------------------------------- S6: pick this work's columns / rows

def without_marker(text):
    """ "THIS WORK SMC" -> "SMC", "(this work)" -> "", "STD LNA" -> "STD" (what is left names the design)."""
    return CIRCUIT_WORD.sub("", " ".join(THIS_WORK.sub(" ", text).replace("(", " ").replace(")", " ").split()))


def design_labels(picks):
    """The paper's design labels, one per named pick ("SMC", "SMFFC"); ["main"] when fewer than two."""
    names = list(dict.fromkeys(p["design"] for p in picks if p["design"]))
    return names if len(names) > 1 else ["main"]


def pick_columns(t, values):
    """Columns whose header says "this work"; else, when some headers cite a prior work ("[2]"), the
    named columns that don't."""
    header = t["header"][1:]
    marked = [k for k, h in enumerate(header) if THIS_WORK.search(h)]
    if not marked and any(CITATION.search(h) for h in header):
        marked = [k for k, h in enumerate(header) if h and not CITATION.search(h) and k in values]
    return [{"axis": "column", "index": k, "design": without_marker(header[k])} for k in marked]


def pick_rows(t):
    """Rows whose label says "this work"; else, when some row labels cite a prior work ("[11]"), the
    labelled rows that don't ("STD LNA", "TW LNA")."""
    labels = list(dict.fromkeys(r["label"] for r in t["rows"]))
    marked = [label for label in labels if THIS_WORK.search(label)]
    if not marked and sum(bool(CITATION.fullmatch(label.strip())) for label in labels) >= 2:
        marked = [label for label in labels if label and not CITATION.search(label)]
    return [{"axis": "row", "label": label, "design": without_marker(label)} for label in marked]


def picked_cells(t, pick):
    """The non-empty cells of one pick, top to bottom (with each cell's row)."""
    if pick["axis"] == "column":
        return [(r, r["cells"][pick["index"]]) for r in t["rows"] if r["cells"][pick["index"]]]
    return [(r, c) for r in t["rows"] if r["label"] == pick["label"] for c in r["cells"] if c]


def value_share(t, picks):
    cells = [c for p in picks for _, c in picked_cells(t, p)]
    return sum(bool(VALUE_CELL.match(c)) for c in cells) / max(len(cells), 1)


def select_tables(doc):
    """S6: which cells of doc["tables"] (with S8's rows) hold this paper's values.
    Returns (picks, skipped): picks = [{"table", "axis": "column" | "row", "index" (column) or "label" (row),
    "design" (what the marker leaves, "" = the main design), "condition" (a column header that is a test
    case, e.g. "With Capacitor")}]; skipped = [{"table", "reason"}]."""
    picks, skipped = [], []
    for t in doc["tables"]:
        if not t.get("rows"):
            skipped.append({"table": t["label"], "reason": "not read" if t.get("rows") is None else "empty"})
            continue
        values = {k for r in t["rows"] for k, c in enumerate(r["cells"]) if c}
        found = pick_columns(t, values) or pick_rows(t)
        if not found and DEVICE_CAPTION.search(t["caption"]):
            skipped.append({"table": t["label"], "reason": "device sizes (design variables, later)"})
            continue
        if not found and PERFORMANCE_CAPTION.search(t["caption"]):
            # a summary of this design only: every value column; a column header is a test case
            found = [{"axis": "column", "index": k, "design": "", "condition": t["header"][k + 1]}
                     for k in sorted(values)]
        if not found:
            skipped.append({"table": t["label"], "reason": "no this-work column or row, not a summary"})
        elif value_share(t, found) < MIN_VALUE_SHARE:
            skipped.append({"table": t["label"], "reason": "picked cells are not values (formulas, text)"})
            continue
        picks += [{"table": t["label"], "condition": "", **f} for f in found]
    return picks, skipped


# ---------------------------------------------------------------- cells -> S7-format candidates

def fix_units(text):
    for regex, new in UNIT_FIXES:
        text = regex.sub(new, text)
    return text


def split_label(label, vocab):
    """ "Phase Noise @ 100 kHz (dBc/Hz) at 5.6 GHz" -> ("Phase Noise", "dBc/Hz", ["100 kHz at 5.6 GHz"]).
    A bracket is the unit if it reads as one ("mW@Vdd": unit mW, condition Vdd), part of the name if it
    holds a metric name ("(OIP3)"), else a condition ("(VIN = 1.5 V)", "(trimmed)")."""
    unit, conditions, names = "", [], []
    for m in BRACKET.finditer(label):
        inside = fix_units((m.group(1) or m.group(2) or "").strip())
        head, _, after = inside.partition("@")
        if parse_unit(head)[0]:
            unit = head.strip()
            conditions += [after.strip()] if after.strip() else []
        elif [(n[0], n[1]) for n in find_names(inside, vocab)] == [(0, len(inside))]:   # "(OIP3)", not "(RL=...)"
            names.append(inside)
        elif inside:
            conditions.append(inside)
    name, _, after = BRACKET.sub(" ", label).partition("@")
    conditions += [" ".join(after.split())] if after.strip() else []
    name = " ".join(name.split())
    if names and not find_names(name, vocab):    # "Output 3rd-Order Intercept Point (OIP3)": the name is OIP3
        name = names[0]
    return name, unit, conditions


def parse_value(text, unit):
    """One printed value -> {numbers, unit_raw, operator, approximate, tolerance_raw}, or None when the
    text is not one value ("568 µm × 541 µm", "Cm=7", "120/25"). A unitless number takes the label's unit."""
    text = fix_units(text.strip())
    m = VALUE_RE.fullmatch(text) or (unit and VALUE_RE.fullmatch(f"{text} {unit}"))
    if not m:
        return None
    pre = (m["pre"] or "").strip().lower()
    numbers = [(m["sign"] or "") + m["n1"]] + ([(m["sign2"] or "") + m["n2"]] if m["n2"] else [])
    return {"numbers": [n.lstrip("+±") for n in numbers], "unit_raw": m["unit"], "operator": OPERATOR.get(pre, "="),
            "approximate": pre in APPROX, "tolerance_raw": m["tol"]}


def parse_cell(text, unit):
    """A cell -> (value dict or None, conditions): "-117@ 1 MHz", "1.1LSB (before cal.)", "-6.7*" (marker kept
    for the notes), "0.36μA min./0.50μA max." and "-14.2~-10" (ranges)."""
    conditions, marks = [], ""
    while text and text[-1] in MARKERS:
        marks, text = text[-1] + marks, text[:-1]
    m = CELL_CONDITION.search(text)
    if m and not parse_unit(m.group(1))[0]:
        conditions.append(m.group(1).strip())
        text = text[:m.start()]
    text, _, after = text.partition("@")
    conditions += [after.strip()] if after.strip() else []
    pair = MIN_MAX.match(text.strip()) or TILDE_RANGE.match(text.strip())
    if pair:
        a, b = parse_value(pair["a"], unit), parse_value(pair["b"], unit)
        value = {**b, "numbers": a["numbers"] + b["numbers"]} if a and b and len(a["numbers"] + b["numbers"]) == 2 else None
    else:
        value = parse_value(text, unit)
    return value, conditions, marks


def pick_metric(name, unit_raw, vocab):
    """(kind, id, name as printed, the rest of the label) for the first vocabulary name in the label that
    fits the unit. The rest ("Minimum" NF, "In-band" NF, SR"-") becomes a condition, so two rows of one
    metric stay two specs. No name: Nones and ""."""
    plain = SIGN_AFTER_NAME.sub(" ", name)      # "SR-" -> "SR " (same length, so positions still fit)
    for n in find_names(plain, vocab):
        if fits(vocab, n[2], n[3], unit_raw):
            rest = " ".join((name[:n[0]] + " " + name[n[1]:]).split())
            return n[2], n[3], n[4], rest
    return None, None, None, ""


def cell_candidates(t, pick, label, cell, other, notes, vocab):
    """The candidates of one picked cell. label: the cell's row label (column pick) or column header (row pick);
    other: the pick's own name (column header or row label), kept in the quote."""
    quote = " | ".join(p for p in (other, label, cell) if p)
    base = {"source": "table", "zone": "results", "design": pick["design"], "quote": quote, "locator": t["label"]}
    if TECH_LABEL.match(label):
        return [candidate("technology", "technology", "technology", cell, **base)]
    name, unit, label_conditions = split_label(label, vocab)
    device = CELL_DEVICE.match(cell)
    if device and unit:   # "Capacitor Value (pF)" | "Cm=7 (one)": a component value, a design variable
        return [candidate("device", device["name"], device["name"], cell, **{**base, "zone": "design"},
                          numbers=[device["n"]], unit_raw=fix_units(unit))]
    # "DNL/INL" | "1.1LSB/19LSB (before cal.)": one value per name, each with the shared "(before cal.)"
    body = cell.rstrip(MARKERS)
    m = CELL_CONDITION.search(body)
    tail = m.group(0) if m and not parse_unit(m.group(1))[0] else ""
    names, values = name.split("/"), body[:len(body) - len(tail)].split("/")
    if len(names) >= 2 and len(names) == len(values):
        values = [v + tail for v in values]
    else:
        names, values = [name], [cell]
    out = []
    for n, v in zip(names, values):
        value, conditions, marks = parse_cell(v, unit)
        if value is None:
            continue
        kind, mid, printed, rest = pick_metric(n.strip(), value["unit_raw"], vocab)
        conditions = [pick["condition"], rest] + label_conditions + conditions + [notes.get(k, "") for k in marks]
        out.append(candidate(kind, mid, printed, cell, **base, **value,
                             conditions_raw="; ".join(c for c in conditions if c)))
    return out


def table_candidates(tables, picks, vocab):
    """S8 output -> S7-format candidates (extract.candidate) for every picked cell, source "table".
    raw is the whole cell as OCR read it; quote is "<column or row> | <label> | <cell>". Cells that are not
    one value (formulas, dimensions, "a/b" pairs) give no candidate. A merged cell (one box across several
    picked columns) gives one candidate, without the column's design or condition."""
    cands = []
    for pick in picks:
        t = next(t for t in tables if t["label"] == pick["table"])
        notes = {m[1]: m[2].strip() for n in t["notes"] for m in NOTE_PART.finditer(n)}
        if pick["axis"] == "row":
            for r in t["rows"]:
                if r["label"] == pick["label"]:
                    cands += [c for k, cell in enumerate(r["cells"]) if cell
                              for c in cell_candidates(t, pick, t["header"][k + 1], cell, pick["label"], notes, vocab)]
            continue
        k, other = pick["index"], t["header"][pick["index"] + 1]
        before = [p["index"] for p in picks if p["table"] == pick["table"] and p["axis"] == "column" and p["index"] < k]
        for r in t["rows"]:
            if not r["cells"][k]:
                continue
            if k in r.get("merged", []):    # printed once across columns: one value for the whole design
                if any(j in r["merged"] for j in before):
                    continue                # an earlier picked column already gave it
                cands += cell_candidates(t, {**pick, "design": "", "condition": ""}, r["label"], r["cells"][k],
                                         "", notes, vocab)
            else:
                cands += cell_candidates(t, pick, r["label"], r["cells"][k], other, notes, vocab)
    return cands


def is_device_table(t):
    """A device-size table: its caption says so and most row labels are device names ("M1", "Mb2")."""
    labels = [r["label"] for r in t.get("rows") or []]
    return bool(labels) and bool(DEVICE_CAPTION.search(t["caption"])) and \
        sum(bool(DEVICE_LABEL.match(x)) for x in labels) >= MIN_VALUE_SHARE * len(labels)


def size_unit(t, header):
    """The unit of a size table: a "(µm)" in the header or caption, else DEFAULT_SIZE_UNIT."""
    for text in header + [t["caption"]]:
        for m in BRACKET.finditer(text):
            inside = fix_units((m.group(1) or m.group(2) or "").strip())
            if inside in SIZE_UNITS:
                return inside
    return DEFAULT_SIZE_UNIT


def device_candidates(tables):
    """Device-size tables -> "device" candidates with numbers [W, L] (S9 makes them {W, L} in m).
    Two layouts: W and L columns ("M1 | 80 | 15"), or one column per design with "N*(W/L)" cells
    ("M1,2 | 8*(6.15/0.6) | 8*(6.15/0.6)": N parallel devices, so W is N x 6.15). Other cells are skipped."""
    cands = []
    for t in tables:
        if not is_device_table(t):
            continue
        header = t["header"][1:]
        unit = size_unit(t, header)
        w = next((k for k, h in enumerate(header) if W_HEADER.match(h)), None)
        l = next((k for k, h in enumerate(header) if L_HEADER.match(h)), None)
        for r in t["rows"]:
            if not DEVICE_LABEL.match(r["label"]):
                continue
            base = {"source": "table", "zone": "design", "locator": t["label"], "unit_raw": unit}
            if w is not None and l is not None:
                cells = [r["cells"][w], r["cells"][l]]
                if all(NUMBER_CELL.match(c) for c in cells):
                    quote = " | ".join([header[w], header[l], r["label"]] + cells)   # every part is a printed cell
                    cands.append(candidate("device", r["label"], r["label"], " | ".join(cells), quote, **base,
                                           numbers=cells))
                continue
            for k, cell in enumerate(r["cells"]):
                m = WL_CELL.match(cell)
                if not m:
                    continue
                width = float(m["w"]) * int(m["n"] or 1)
                cands.append(candidate("device", r["label"], r["label"], cell, f"{header[k]} | {r['label']} | {cell}",
                                       **base, design=without_marker(header[k]), numbers=[f"{width:g}", m["l"]]))
    return cands


# ---------------------------------------------------------------- OCR (only in .venv_ocr)

def ocr_tables(rows, redo=False):
    """Render every table region at DPI and cache PaddleOCR's boxes. Skips tables already cached."""
    from paddleocr import PaddleOCR
    ocr = PaddleOCR(text_detection_model_name=DET_MODEL, text_recognition_model_name=REC_MODEL,
                    use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
                    device="cpu", enable_mkldnn=False)    # mkldnn crashes with paddlepaddle 3.4 on this CPU
    os.makedirs(OCR_DIR, exist_ok=True)
    for row in rows:
        with pymupdf.open(os.path.join(DATA_DIR, row["pdf_file"])) as pdf:
            for t in find_table_regions(pdf):
                path = cache_path(row["paper_id"], t["label"])
                if t["kind"] == "empty" or (os.path.exists(path) and not redo):
                    continue
                png = path[:-5] + ".png"     # PaddleOCR reads the same PNG the study read
                pdf[t["page"]].get_pixmap(clip=pymupdf.Rect(t["bbox"]), dpi=DPI).save(png)
                result = ocr.predict(png)[0]
                os.remove(png)
                boxes = [[int(b[0]), int(b[1]), int(b[2]), int(b[3]), text, round(float(score), 3)]
                         for b, text, score in zip(result["rec_boxes"], result["rec_texts"], result["rec_scores"])]
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"paper_id": row["paper_id"], "label": t["label"], "page": t["page"],
                               "kind": t["kind"], "bbox": t["bbox"], "dpi": DPI, "models": [DET_MODEL, REC_MODEL],
                               "boxes": boxes}, f, ensure_ascii=False, indent=1)
                print(f"{row['paper_id']} {t['label']}: {len(boxes)} boxes", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["ocr"])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--split", choices=["val", "eval"])
    group.add_argument("--paper")
    group.add_argument("--all", action="store_true")
    ap.add_argument("--redo", action="store_true", help="overwrite cached tables")
    args = ap.parse_args()
    rows = [r for r in load_papers(split=args.split, paper_id=args.paper) if r["pdf_status"] == "present"]
    ocr_tables(rows, args.redo)


if __name__ == "__main__":
    main()
