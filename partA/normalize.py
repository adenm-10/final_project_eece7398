"""Units and values (used by S7), S9 normalize, S10 merge + evidence."""
import csv
import os
import re

import yaml

from partA.read import REPO, UNKNOWN_GLYPH

VOCAB_CSV = os.path.join(REPO, "partA", "metric_vocabulary.csv")
METRICS_YAML = os.path.join(REPO, "partA", "metrics.yaml")

# SI prefixes and base units (same convention as the ground-truth converter)
PREFIX = {"T": 12, "G": 9, "M": 6, "k": 3, "": 0, "m": -3, "µ": -6, "μ": -6, "u": -6, "n": -9, "p": -12, "f": -15}
BASES = ["Hz", "Ω", "V", "A", "W", "F", "H", "s", "S"]
# units kept as printed (left: spellings seen in papers, right: canonical spelling)
KEEP = {"dB": "dB", "dBm": "dBm", "dBc": "dBc", "dBc/Hz": "dBc/Hz", "dBΩ": "dBΩ", "dBFS": "dBFS", "%": "%",
        "LSB": "LSB", "bit": "bit", "bits": "bit", "b": "bit", "ppm/°C": "ppm/°C", "ppm/K": "ppm/K",
        "ppm/V": "ppm/V", "%/V": "%/V", "%/A": "%/A", "°C": "°C", "°": "deg", "deg": "deg", "degrees": "deg"}
# other spellings: unit -> (canonical unit, power of ten)
ALIASES = {"MSPS": ("S/s", 6), "kSPS": ("S/s", 3), "GSPS": ("S/s", 9), "MS/s": ("S/s", 6), "GS/s": ("S/s", 9),
           "kS/s": ("S/s", 3), "Msample/s": ("S/s", 6), "mm2": ("m²", -6), "mm²": ("m²", -6),
           "µm2": ("m²", -12), "µm²": ("m²", -12), "μm2": ("m²", -12), "μm²": ("m²", -12), "√Hz": ("√Hz", 0)}
# device sizes: metres are read only here, not in the text scan (a bare "m" is too ambiguous)
SIZE_UNITS = {"µm": -6, "μm": -6, "um": -6, "nm": -9, "mm": -3}
SIGNS = {"−": "-", "‒": "-", "–": "-", "﹣": "-", "－": "-"}
TOLERANCE = 0.02          # S10: values within 2% are the same value
SOURCE_RANK = {"table": 0, "abstract": 1, "text": 2}   # S10: who wins a disagreement
# a process size in plain metres is a lost µ ("0.6-µm" read as "0.6-m" by OCR): unknown, never metres
BARE_METRE = re.compile(r"\d\s*-?\s*m\b")
# S10: a design label this close after a text value names its design ("−3 dBm (STD) and −10 dBm (TW)")
DESIGN_WINDOW = 30
# S9: "0.18-µm CMOS process" is a feature size and a process, as the ground truth lists them
FEATURE_SIZE = re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*-?\s*(?P<p>[nµμu])\s?m\b")       # "0.18-µm", "40nm"
PROCESS_WORD = re.compile(r"\b(?:CMOS|BiCMOS|SiGe|SOI|GaAs|InP|bipolar)\b", re.I)


def load_vocab():
    """{"synonyms": [(lowercase synonym, kind, id)], "metrics": {...}, "constraints": {...}, "checklists"
    (for missing information)}
    kind is "metric" (an id under metrics: in metrics.yaml) or "constraint" (an id under constraints:).
    Names come from the CSV. CSV ids in neither list are skipped: the pipeline doesn't extract them yet."""
    with open(METRICS_YAML, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    synonyms, context = [], {}
    with open(VOCAB_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            kind = "metric" if row["metric_id"] in cfg["metrics"] else (
                "constraint" if row["metric_id"] in cfg["constraints"] else None)
            if kind is None:
                continue
            for alias in row["aliases"].split(";"):
                synonyms.append((alias.strip().lower(), kind, row["metric_id"]))
            # context "gain@lna;gain@pa" on power_gain: in an LNA or PA, the id gain means power_gain
            for rule in filter(None, row["context"].split(";")):
                old_id, circuit_type = rule.strip().split("@")
                context[(old_id, circuit_type)] = row["metric_id"]
    synonyms.sort(key=lambda s: -len(s[0]))    # longer names first: "dc gain" before "gain"
    return {"synonyms": synonyms, "context": context, "metrics": cfg["metrics"], "constraints": cfg["constraints"],
            "checklists": cfg["checklists"]}


def apply_context(cand, circuit_type, vocab):
    """CSV context rules: the same name means a different metric in some circuit types
    (an LNA's gain is power_gain). Changes cand["metric"] in place and returns cand."""
    if cand["kind"] == "metric":
        cand["metric"] = vocab["context"].get((cand["metric"], circuit_type), cand["metric"])
    return cand


def unit_info(vocab, kind, mid):
    if kind == "test_condition":
        return {"unit": ["°C"]}
    return (vocab["metrics"] if kind == "metric" else vocab["constraints"]).get(mid, {})


def parse_unit(text):
    """'MHz' -> ('Hz', 6); 'V/µs' -> ('V/s', 6); 'dBm' -> ('dBm', 0); unreadable -> (None, 0)."""
    t = (text or "").strip().replace(" ", "")
    if not t:
        return None, 0
    if t in KEEP:
        return KEEP[t], 0
    if t in ALIASES:
        return ALIASES[t]
    if "/" in t:
        top, bottom = t.split("/", 1)
        a, b = parse_unit(top), parse_unit(bottom)
        if a[0] and b[0] and "/" not in a[0] + b[0]:
            return a[0] + "/" + b[0], a[1] - b[1]
        return None, 0
    for base in BASES:
        if t.endswith(base) and t[:-len(base)] in PREFIX:
            return base, PREFIX[t[:-len(base)]]
    return None, 0


def to_number(text):
    """'−97' -> -97.0; anything with a lost-glyph mark or other junk -> None."""
    t = "".join(SIGNS.get(c, c) for c in text).replace(" ", "")
    try:
        return float(t)
    except ValueError:
        return None


# ---------------------------------------------------------------- S9

def split_technology(cand):
    """S9: a technology candidate -> a feature size ("0.18-µm") and a process ("CMOS", or "digital CMOS"
    in "0.6-µm digital CMOS"), each with its own raw text. A list; other candidates come back alone."""
    if cand["kind"] != "technology":
        return [cand]
    raw, out = cand["raw"], []
    size = FEATURE_SIZE.search(raw)
    if size:
        out.append({**cand, "metric": "feature_size", "name": "feature size", "raw": size.group(0),
                    "numbers": [size["n"]], "unit_raw": size["p"] + "m"})
    words = list(PROCESS_WORD.finditer(raw))
    if words:
        start = size.end() if size and size.end() <= words[0].start() else words[0].start()
        out.append({**cand, "raw": raw[start:words[-1].end()].strip(" -")})
    return out or [cand]


def normalize(cand, vocab):
    """Adds value, unit, operator, approximate, tolerance, known. Never drops a candidate."""
    if cand["kind"] == "device":   # "Lg = 1.4 nH": SI value, no vocabulary check (any component name)
        size = SIZE_UNITS.get(cand["unit_raw"].strip())
        unit, power = ("m", size) if size is not None else parse_unit(cand["unit_raw"])
        numbers = [to_number(n) for n in cand["numbers"]]
        known = unit is not None and None not in numbers
        value = [float(f"{n * 10 ** power:.12g}") for n in numbers] if known else None   # 80 µm -> 8e-05, not 7.99..e-05
        if value and len(value) == 2:   # a size-table row: {W, L}
            value = {"W": value[0], "L": value[1]}
        cand.update(value=value[0] if isinstance(value, list) else value, unit=unit, operator="=",
                    approximate=False, tolerance=None, known=known)
        return cand
    if cand["metric"] == "feature_size":   # "0.18-µm" from split_technology: metres
        number = to_number(cand["numbers"][0])
        cand.update(value=number * 10 ** PREFIX[cand["unit_raw"][0]], unit="m", operator="=", approximate=False,
                    tolerance=None, known=UNKNOWN_GLYPH not in cand["raw"])
        return cand
    if cand["kind"] in ("technology", "corner"):   # text values, kept as printed; a text has no operator (GT: null)
        known = UNKNOWN_GLYPH not in cand["raw"] and not BARE_METRE.search(cand["raw"])
        cand.update(value=cand["raw"], unit=None, operator=None if cand["kind"] == "technology" else "=", approximate=False, tolerance=None, known=known)
        return cand
    if not cand["numbers"]:   # "room temperature": kept as printed text, never turned into a number
        cand.update(value=cand["raw"], unit=None, operator="=", approximate=False, tolerance=None,
                    known=cand["kind"] == "test_condition")
        return cand
    unit, power = parse_unit(cand["unit_raw"])
    numbers = [to_number(n) for n in cand["numbers"]]
    tol = to_number(cand["tolerance_raw"]) if cand.get("tolerance_raw") else None
    known = unit is not None and None not in numbers and cand["metric"] is not None
    if known:
        allowed = unit_info(vocab, cand["kind"], cand["metric"]).get("unit", [])
        known = unit in allowed or (unit is None and None in allowed)
    scale = 10 ** power
    if None in numbers:
        value = None
    elif len(numbers) == 2:
        value = {"min": numbers[0] * scale, "max": numbers[1] * scale}
    else:
        value = numbers[0] * scale
    cand.update(value=value, unit=unit, known=known, approximate=cand.get("approximate", False),
                tolerance=tol * scale if tol is not None else None,
                operator="range" if len(numbers) == 2 else cand.get("operator", "="))
    return cand


# ---------------------------------------------------------------- S10

def squash(text):
    return re.sub(r"\s+", "", text or "")


def find_pages(quote, doc):
    """1-based pages the quote is printed on: one page, or two when it runs over a page break.
    Searches the full page text and the body text (which skips captions inside a paragraph)."""
    q = squash(quote)
    for pages in (doc["pages"], doc["body_pages"]):
        flat = [squash(p) for p in pages]
        for i, page in enumerate(flat):
            if q in page:
                return [i + 1]
        for i in range(len(flat) - 1):
            if q in flat[i] + flat[i + 1]:
                return [i + 1, i + 2]
    return []


def same_value(a, b):
    if a["unit"] != b["unit"] or type(a["value"]) is not type(b["value"]):
        return False
    if isinstance(a["value"], str):
        return a["value"] == b["value"]
    if isinstance(a["value"], dict):   # {min, max} or {W, L}
        return a["value"].keys() == b["value"].keys() and all(
            same_value({"unit": 0, "value": a["value"][k]}, {"unit": 0, "value": b["value"][k]}) for k in a["value"])
    big = max(abs(a["value"]), abs(b["value"])) or 1
    return abs(a["value"] - b["value"]) <= TOLERANCE * big


def table_pages(label, doc):
    """[1-based page] of the table a table candidate comes from."""
    return [t["page"] + 1 for t in doc.get("tables", []) if t["label"] == label][:1]


def fold_into_tables(groups):
    """A value the text gives and a table also prints (same metric, same value) is one spec: the text
    candidates join the table's group as extra evidence instead of making a second spec."""
    tabled = [g for g in groups if any(c["source"] == "table" for c in g)]
    out = []
    for g in groups:
        home = None
        if not any(c["source"] == "table" for c in g):
            home = next((t for t in tabled if t[0]["kind"] == g[0]["kind"] and t[0]["metric"] == g[0]["metric"]
                         and any(same_value(a, b) for a in t if a["source"] == "table" for b in g)), None)
        if home is None:
            out.append(g)
        else:
            home += g
    return out


def named_design(cand, designs):
    """The first design label printed right after a text value (before the next number), or ""."""
    if len(designs) < 2 or cand["source"] != "text" or not cand.get("span"):
        return ""
    after = re.split(r"\d", cand["quote"][cand["span"][1]:cand["span"][1] + DESIGN_WINDOW])[0]
    first = None                     # (position, label) of the first label in that text
    for d in designs:
        m = re.search(r"\b" + re.escape(d) + r"\b", after)
        if m and (first is None or m.start() < first[0]):
            first = (m.start(), d)
    return first[1] if first else ""


def merge(cands, doc):
    """Group known candidates by (metric, design, conditions); returns (specs, evidence). A text value's design
    is the label printed right after it (named_design).
    Each spec is its best candidate plus "evidence_ids" and "status". In a group whose values disagree, a value
    that is another spec (another_spec) is kept as its own spec; any other disagreeing value is dropped, joins
    the best one's evidence and makes it "ambiguous"."""
    evidence, ids_by_quote = [], {}

    def evidence_id(c):
        key = (c["quote"], c["locator"])
        if key not in ids_by_quote:
            pages = table_pages(c["locator"], doc) if c["source"] == "table" else find_pages(c["quote"], doc)
            ids_by_quote[key] = f"e{len(evidence) + 1}"
            evidence.append({"id": ids_by_quote[key], "page": pages[0] if pages else None, "pages": pages,
                             "locator": c["locator"], "quote": c["quote"]})
        return ids_by_quote[key]

    groups = {}
    for c in cands:
        c["design"] = c["design"] or named_design(c, doc.get("designs", ["main"]))   # "5.3 dB (TW)"
        if c["known"]:
            key = (c["kind"], c["metric"], c["design"], c["conditions_raw"].lower().strip())
            groups.setdefault(key, []).append(c)
    specs = []
    for group in fold_into_tables(list(groups.values())):
        group.sort(key=lambda c: SOURCE_RANK[c["source"] if c["source"] == "table" else
                                             ("abstract" if c["zone"] == "abstract" else "text")])
        first, *others = value_clusters(group)
        own = [v for v in others if any(another_spec(first[0], c) for c in v)]      # a different test case: kept as its own spec
        dropped = [c for v in others if v not in own for c in v]                    # the best value wins
        for k, values in enumerate([first + dropped] + own):
            best = dict(values[0])
            best["status"] = "ambiguous" if k == 0 and dropped else "stated"
            best["evidence_ids"] = sorted({evidence_id(c) for c in values}, key=lambda e: int(e[1:]))
            specs.append(best)
    return specs, evidence


def table_row(c):
    """(table, "<pick> | <row label>") of a table candidate; None for text."""
    return (c["locator"], c["quote"].rsplit(" | ", 1)[0]) if c["source"] == "table" else None


def another_spec(best, c):
    """A value that disagrees with the best one is a spec of its own when it is printed in another table
    row ("+1% TS" / "-1% TS"). Any other disagreement is one spec printed two ways (val: keeping a range next
    to a single value, or a bound next to a value, added 5x more false positives than GT items)."""
    rows = table_row(best), table_row(c)
    return None not in rows and rows[0] != rows[1]


def value_clusters(group):
    """A group's candidates split by value, best-ranked value first (group is sorted by source)."""
    clusters = []
    for c in group:
        home = next((v for v in clusters if same_value(v[0], c)), None)
        if home is None:
            clusters.append([c])
        else:
            home.append(c)
    return clusters
