"""S4 caption scan, S5 zones (which part of the paper a sentence is in) and S7 sentence scan (number + unit +
metric name). The table steps S6 and S8 are in tables.py."""
import re

from partA.normalize import ALIASES, BASES, KEEP, PREFIX, parse_unit, unit_info
from partA.read import UNKNOWN_GLYPH

G = UNKNOWN_GLYPH
UNIT_TOKENS = sorted(set(KEEP) | set(ALIASES) | {p + b for p in PREFIX for b in BASES}, key=len, reverse=True)
UNIT = "(?:{0})(?:\\s?/\\s?(?:{0}))?".format("|".join(re.escape(u) for u in UNIT_TOKENS))
NUM = r"\d+(?:\.\d+)?"
VALUE_RE = re.compile(rf"""
    (?<![\w.:/])
    (?P<between>between\s+)?
    (?P<pre>(?:less\ than|lower\ than|more\ than|greater\ than|higher\ than|up\ to|below|above|over|under
            |about|approximately|nearly|around|~|≈|≃|<|>|≤|≥)\s*)?
    (?P<sign>[-−+±{G}])?\s?(?P<n1>{NUM})
    (?:\s*(?:–|—|-|to|(?(between)and|(?!)))\s*(?P<sign2>[-−+{G}])?(?P<n2>{NUM})(?!\s*[-–]?\s*\d))?
    (?:\s*(?:±|\+/-)\s*(?P<tol>{NUM}))?
    \s*-?\s*(?P<unit>{G}?{UNIT})(?![A-Za-z/µ])
""", re.X)
OPERATOR = {"less than": "<=", "lower than": "<=", "up to": "<=", "below": "<=", "under": "<=", "<": "<=", "≤": "<=",
            "more than": ">=", "greater than": ">=", "higher than": ">=", "above": ">=", "over": ">=",
            ">": ">=", "≥": ">="}
APPROX = {"about", "approximately", "nearly", "around", "~", "≈", "≃"}
COND_RE = re.compile(r"^\s*(?:at|@|with|for|under|from)\s+([^,;]{1,60}?)(?=[,;]|\.(?:\s|$)|\s+while\s|$)")
TECH_RE = re.compile(rf"(?<![\w.])(?P<raw>{NUM}\s*-?\s*[{G}µμu]?\s?m\b(?:\s+[\w-]+){{0,3}}?\s+"
                     r"(?:CMOS|BiCMOS|SiGe|SOI|GaAs|InP|bipolar)(?:\s+(?:process|technology))?)")
TEMP_RE = re.compile(rf"(?P<raw>room temperature|(?P<n1>[-−{G}]?{NUM})\s*°\s*C(?:\s*(?:to|–|-)\s*"
                     rf"(?P<n2>[-−{G}]?{NUM})\s*°\s*C)?)")
CORNER_RE = re.compile(r"\b(?P<raw>TT|SS|FF|SF|FS|process corners?|Monte Carlo)\b")
# a component given a value: "Lg = 1.4 nH", "Cc = 5.2 pF", "ID = 5 mA" (S7 device candidates)
DEVICE_RE = re.compile(rf"(?<![\w-])(?P<name>[MQ]\d+[a-z]?|[CRL][A-Za-z]{{0,2}}\d*|I[A-Za-z]{{0,2}}\d*)\s*=\s*"
                       rf"(?P<raw>(?P<n1>{NUM})\s*(?P<unit>{G}?{UNIT}))(?![A-Za-z/µ])")
# S4: what a figure caption says about where its results come from
CAPTION_SOURCE = {"measured": re.compile(r"\bmeasur", re.I), "simulated": re.compile(r"\bsimulat", re.I)}
DELTA_RE = re.compile(r"^\s*(difference|change|improvement|reduction|increase|decrease|higher|lower|better|worse"
                      r"|more|less|smaller|larger)\b")   # "90-MHz difference" is a comparison, not a spec
DELTA_BEFORE = re.compile(r"\b(?:reduced|improved|increased|decreased|lowered|raised|enhanced|extended)\s+by\s*$",
                          re.I)   # "the NF is reduced by 1.28 dB from 4.0 to 2.72 dB": a change, not a spec
# a sentence that opens with a test case: "Before calibration, the measured SFDR ... were 48 dB" (keeps the
# before / after values apart in S10 instead of merging them)
LEAD_CONDITION = re.compile(r"^\s*(?P<c>(?:before|after|without|with\s+no)\s+[^,.;\d]{3,40}?),", re.I)
# a word right before a metric name that says which value of it this is: "the minimum NF is 4.0 dB",
# "the average NF is 5.2 dB". It becomes a condition, so S10 keeps the two values apart (S8 does the same for
# table row labels such as "Minimum NF").
QUALIFIER_BEFORE = re.compile(r"\b(?P<q>minimum|average|mean|in-band)\s*$", re.I)
# phrases that contain a metric alias but mean something else; they block the alias inside them
NOT_NAMES = ["frequency offset", "output current", "unit current", "bias current", "load current", "tail current",
             "drain current", "reference current", "input current", "output power"]
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
ABBREVIATIONS = ["Fig.", "Figs.", "Eq.", "Ref.", "vs.", "etc.", "e.g.", "i.e.", "Sec.", "approx.", "No.", "et al."]
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def split_sentences(text):
    """Split on '. ' before a capital, without changing the text (quotes must match the PDF)."""
    guarded = text
    for abbr in ABBREVIATIONS:
        guarded = guarded.replace(abbr, abbr.replace(".", "\u2024"))
    return [p.replace("\u2024", ".").strip() for p in SENTENCE_END.split(guarded) if p.strip()]


def zone_of(kind):
    """S5: where a section's numbers come from. intro = probably prior work."""
    return {"results": "results", "conclusion": "results"}.get(kind, kind)


def locator_of(section):
    """How S7 names a section in a spec's locator: "Sec. III", or the title when it has no number."""
    return f"Sec. {section['number']}" if section["number"] else section["title"]


def text_units(doc):
    """(zone, locator, text, section kind) for the abstract and every section."""
    out = [("abstract", "Abstract", doc["abstract"], "abstract")]
    for s in doc["sections"]:
        out.append((zone_of(s["kind"]), locator_of(s), s["text"], s["kind"]))
    return out


def find_names(sentence, vocab):
    """[(start, end, kind, id, name)] for metric/constraint names in the sentence, longest first."""
    low, taken, names = sentence.lower(), [False] * len(sentence), []
    entries = sorted(vocab["synonyms"] + [(n, None, None) for n in NOT_NAMES], key=lambda e: -len(e[0]))
    for name, kind, mid in entries:
        pattern = r"[\s-]".join(re.escape(w) for w in re.split(r"[\s-]", name))   # "power-supply" = "power supply"
        for m in re.finditer(r"(?<![\w-])" + pattern + r"(?![\w-])", low):
            if not any(taken[m.start():m.end()]):
                if kind:
                    names.append((m.start(), m.end(), kind, mid, sentence[m.start():m.end()]))
                taken[m.start():m.end()] = [True] * (m.end() - m.start())
    return sorted(names)


# a value joined to the named value before it only by these words shares its name:
# "5.2 dB (STD) and 5.3 dB (TW)", "−8.2 dBm (STD) and −10.8 dBm (TW)", "22.1 GHz from 51.6 to 73.7 GHz"
PARALLEL_VERB = re.compile(r"^\s*(?:are|were)\s+(?:(?:reduced|increased|improved)\s+to\s+)?$", re.I)   # "DNL and INL are"
LIST_GAP = re.compile(r"^\s*(?:\([^()\d]{1,20}\)\s*)?(?:,\s*)?(?P<word>and|or|,|/|from)\s*$", re.I)


# a value with no metric name nearby still names its metric through these units ("consuming 9 mW")
UNIT_IMPLIES = {"W": "power", "m²": "area", "dBc/Hz": "phase_noise", "S/s": "sample_rate"}


def fits(vocab, kind, mid, unit_raw):
    unit = parse_unit(unit_raw)[0]
    return unit is None or unit in unit_info(vocab, kind, mid).get("unit", [])   # unreadable unit: let S9 flag it


def pick_name(names, start, end, prev_end, unit_raw, vocab):
    """Nearest fitting name between the previous value and this one, else one directly after it."""
    before = [n for n in names if prev_end <= n[0] and n[1] <= start and fits(vocab, n[2], n[3], unit_raw)]
    if before:
        return before[-1]
    after = [n for n in names if end <= n[0] <= end + 2 and fits(vocab, n[2], n[3], unit_raw)]   # "77-dB SFDR"
    return after[0] if after else None


def candidate(kind, metric, name, raw, quote, zone, locator, **extra):
    c = {"kind": kind, "metric": metric, "name": name, "raw": raw, "numbers": [], "unit_raw": "",
         "conditions_raw": "", "source": "text", "zone": zone, "design": "", "quote": quote, "locator": locator}
    c.update(extra)
    return c


def conditions_after(work, pos, vocab):
    """('at 1 MHz' / 'from a 2.8-V supply' right after position pos, end of that phrase), or ('', pos)."""
    cond = COND_RE.match(work[pos:])
    text = cond.group(1).strip() if cond and VALUE_RE.search(cond.group(1)) else ""   # needs a number with a unit
    if not text or any(n[2] == "metric" for n in find_names(text, vocab)) or re.search(r"\bof\s+\S*\d", text):
        return "", pos   # "with an input match of 10 dB" is another spec, not a condition
    return text, pos + cond.end()


def conditions_between(work, name_end, value_start):
    """'PSRR at 1 MHz is 30 dB': the condition sits between the name and the value."""
    m = re.search(r"\b(?:at|@|with|for|under)\s+(.+?)\s+(?:is|are|was|were|of|=)\s*$", work[name_end:value_start])
    return m.group(1).strip() if m and VALUE_RE.search(m.group(1)) else ""


def scan_sentence(sentence, zone, locator, section_kind, vocab):
    work = "".join(LIGATURES.get(ch, ch) for ch in sentence)
    work = re.sub(r"([a-z])- ([a-z])", r"\1\2", work)              # "band- width" (line-break hyphen)
    work = re.sub(rf"([µμ{G}°√])\s+(?=[A-Za-zΩ])", r"\1", work)   # "2 µ s", "38 ppm/° C" (glyph, then text)
    names = find_names(work, vocab)
    inside_name = lambda m: any(n[0] <= m.start() < n[1] for n in names)   # "3-dB bandwidth"
    values = [m for m in VALUE_RE.finditer(work) if not inside_name(m)]
    out, prev_end, cond_end = [], 0, 0
    last = None        # (name, end, operator word) of the previous value, if it had a metric name
    change_end = None  # end of the previous value if it was a change ("reduced by 1.28 dB")
    for m in values:
        name = pick_name(names, m.start(), m.end(), prev_end, m["unit"], vocab)
        pre = (m["pre"] or "").strip().lower()
        gap = LIST_GAP.match(work[last[1]:m.start()]) if last and not name else None
        if gap and fits(vocab, last[0][2], last[0][3], m["unit"]):
            name = last[0]                     # the second value of a list shares the first one's name
            if not pre and gap["word"].lower() != "from":
                pre = last[2]                  # "higher than −8.2 dBm (STD) and −10.8 dBm (TW)"
        kind, metric, label = (name[2], name[3], name[4]) if name else (None, None, None)
        if not name and parse_unit(m["unit"])[0] in UNIT_IMPLIES:
            kind, metric = "metric", UNIT_IMPLIES[parse_unit(m["unit"])[0]]
        dimension = re.search(r"[×x]\s*$", work[:m.start()])                          # "0.5 × 0.2 mm2"
        change = DELTA_BEFORE.search(work[:m.start()]) or (
            change_end is not None and re.fullmatch(r"\s*from\s*", work[change_end:m.start()]))   # "... from 4.0 to 2.72 dB"
        change_end = m.end() if change else None
        if DELTA_RE.match(work[m.end():]) or change or (m.start() < cond_end and not name) or dimension:
            # a comparison, part of a condition, or one side of a dimension
            kind = metric = label = None
        numbers = [(m["sign"] or "") + m["n1"]] + ([(m["sign2"] or "") + m["n2"]] if m["n2"] else [])
        numbers = [n.lstrip("+±") for n in numbers]
        after_name = name[1] if name and name[0] >= m.end() else m.end()   # "77-dB SFDR at 0.9 V"
        raw = work[min(m.start(g) for g in ("pre", "sign", "n1") if m[g] is not None):m.end()]   # without "between"
        conditions, end = conditions_after(work, after_name, vocab)
        if not conditions and name and name[1] <= m.start():
            conditions = conditions_between(work, name[1], m.start())
        qualifier = QUALIFIER_BEFORE.search(work[:name[0]]) if metric and name else None
        if qualifier:
            conditions = "; ".join(x for x in (qualifier["q"].lower(), conditions) if x)
        out.append(candidate(kind, metric, label, raw.strip(), sentence, zone, locator, numbers=numbers,
                             unit_raw=m["unit"], tolerance_raw=m["tol"], operator=OPERATOR.get(pre, "="),
                             approximate=pre in APPROX, conditions_raw=conditions, span=(m.start(), m.end())))
        if metric:   # values without a metric (conditions, comparisons) don't close the window for names
            prev_end, cond_end = max(m.end(), after_name), max(cond_end, end)
        last = (name, m.end(), pre) if metric and name else None
    pair_respectively(work, out, names, vocab)
    if "respectively" not in work.lower():
        pair_parallel(work, out, names, vocab)
    lead = LEAD_CONDITION.match(work)
    for c in out if lead else []:
        if c["metric"]:
            c["conditions_raw"] = "; ".join(x for x in (lead["c"], c["conditions_raw"]) if x)
    for m in TECH_RE.finditer(work):
        out.append(candidate("technology", "technology", "technology", m["raw"], sentence, zone, locator))
    for m in TEMP_RE.finditer(work):
        nums = [n for n in (m["n1"], m["n2"]) if n]
        out.append(candidate("test_condition", "temperature", "temperature", m["raw"], sentence, zone, locator,
                             numbers=nums, unit_raw="°C" if nums else ""))
    for m in CORNER_RE.finditer(work):
        out.append(candidate("corner", "corner", "corner", m["raw"], sentence, zone, locator))
    if section_kind in ("proposed", "design"):
        for m in DEVICE_RE.finditer(work):
            out.append(candidate("device", m["name"], m["name"], m["raw"], sentence, zone, locator,
                                 numbers=[m["n1"]], unit_raw=m["unit"]))
    return out


def pair_respectively(work, cands, names, vocab):
    """'SNR, SNDR, and INL ... are 50 dB, 50 dB, and 1.4 LSB, respectively': pair names and values in order.
    'phase noise of -97 and -117 dBc/Hz at 100 kHz and 1 MHz offset, respectively': pair the conditions."""
    if "respectively" not in work.lower() or len(cands) < 2:
        return
    for k in range(len(cands), 1, -1):    # the last k values, paired with the last k names before them
        values = cands[-k:]
        listed = [n for n in names if n[1] <= values[0]["span"][0]][-k:]
        if len(listed) == k and all(fits(vocab, n[2], n[3], c["unit_raw"]) for n, c in zip(listed, values)):
            between = [c["raw"] for c in cands[:-k] if c["span"][0] > listed[-1][1]]   # "at 80 kHz input"
            for n, c in zip(listed, values):
                c["kind"], c["metric"], c["name"] = n[2], n[3], n[4]
                c["conditions_raw"] = " ".join(between) or c["conditions_raw"]
            for c in cands[:-k]:
                if c["raw"] in between:
                    c["kind"] = c["metric"] = None   # it is a condition, not a spec
            break
    last = cands[-1]["conditions_raw"]
    parts = [p.group(0) for p in VALUE_RE.finditer(last)]
    if len(parts) == len(cands):
        tail = last[last.rfind(parts[-1]) + len(parts[-1]):].strip()
        for p, c in zip(parts, cands):
            c["conditions_raw"] = f"{p} {tail}".strip()


def pair_parallel(work, cands, names, vocab):
    """'the DNL and INL are 1.1 LSB and 19 LSB' (no "respectively"): a list of k names, "are", then a list of
    k values right after it. Pair them in order."""
    for i in range(len(cands)):
        for k in range(len(cands) - i, 1, -1):
            values = cands[i:i + k]
            listed = [n for n in names if n[1] <= values[0]["span"][0]][-k:]
            if len(listed) == k and PARALLEL_VERB.match(work[listed[-1][1]:values[0]["span"][0]]) \
                    and all(LIST_GAP.match(work[a[1]:b[0]]) for a, b in zip(listed, listed[1:])) \
                    and all(LIST_GAP.match(work[a["span"][1]:b["span"][0]]) for a, b in zip(values, values[1:])) \
                    and all(fits(vocab, n[2], n[3], c["unit_raw"]) for n, c in zip(listed, values)):
                for n, c in zip(listed, values):
                    c["kind"], c["metric"], c["name"] = n[2], n[3], n[4]
                return


def scan_text(doc, vocab):
    """S7: every number+unit (and technology, temperature, corner, device name) in the abstract and sections."""
    cands = []
    for zone, locator, text, kind in text_units(doc):
        for sentence in split_sentences(text):
            cands += scan_sentence(sentence, zone, locator, kind, vocab)
    return cands


# ---------------------------------------------------------------- S4

def caption_source_type(figures):
    """measured / simulated / both / None, from what the result captions call their data."""
    said = {kind for f in figures for kind, regex in CAPTION_SOURCE.items() if regex.search(f["caption"])}
    return "both" if len(said) == 2 else (said.pop() if said else None)


def scan_captions(doc, vocab):
    """S4: source_type from the captions, and the metric ids named in result-plot captions
    (used later to give missing information the reason only_in_plot)."""
    plot_metrics = sorted({n[3] for f in doc["figures"] if f["role"] == "result_plot"
                           for n in find_names(f["caption"], vocab) if n[2] == "metric"})
    return {"source_type": caption_source_type(doc["figures"]), "plot_metrics": plot_metrics}


# ---------------------------------------------------------------- context for the classifier (X3)
