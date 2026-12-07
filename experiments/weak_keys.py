"""X7 · Can a plain LLM call fill the keys the confident score leaves out?

python experiments/weak_keys.py                                  (from final_project_eece7398/)
python experiments/weak_keys.py --rungs opus --papers 974548 --runs 1 --experiment x7_check   (cost check)

The model reads our text and tables (the C4 context) and returns 9 fields, each a value and a word-for-word quote
or "not stated". Outputs, in experiments/out/x7_weak_keys/:
  replies.csv   every field of every run
  summary.md    per model and field: how often filled, grounded, stable over runs, and against the answer key
The values are checked automatically only (grounded in the text, compared with the answer key); no person
checked them.
"""
import argparse
import csv
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict

import pymupdf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT_ROOT, val_rows  # noqa: E402
from llm_common import RUNS, TASK_TEXT, VOCAB, paper_parts, paper_text, send_all  # noqa: E402
from partA.normalize import TOLERANCE, parse_unit  # noqa: E402
from partA.read import DATA_DIR  # noqa: E402
from partA.score import constraint_id, load_aliases  # noqa: E402


def squash(text):
    """Lower case, no spaces or line-break hyphens, unicode forms folded: for a lenient quote check."""
    text = unicodedata.normalize("NFKC", text or "").replace("-\n", "")
    return re.sub(r"\s+", "", text).lower()


def pdf_text(row):
    with pymupdf.open(os.path.join(DATA_DIR, row["pdf_file"])) as pdf:
        return squash("".join(page.get_text() for page in pdf))

EXPERIMENT = "x7_weak_keys"
RUNGS = ["haiku", "opus"]
NUMERIC = {"supply": "vdd", "load_capacitance": "load_capacitance", "load_resistance": "load_resistance",
           "source_impedance": "source_impedance", "temperature": "temperature"}   # field -> answer-key id
TEXT = ["corner", "analysis", "function", "topology"]
FIELDS = list(NUMERIC) + TEXT
FREE_TEXT = {"function", "topology"}      # different wording every run: not counted as stable or unstable
ANALYSIS_IDS = ["dc", "ac", "tran", "noise", "pss", "sp"]
NUMBER = re.compile(r"\d+(?:\.\d+)?")
NOT_STATED = re.compile(r"^\s*(not stated|n/?a|none)?\s*:?\s*$", re.I)

SYSTEM = TASK_TEXT + """
From the paper text in the user message, report these facts about the circuit this paper proposes (not prior work,
not a sub-block). Use only what the paper states; never infer or compute a value.
- supply: the supply voltage(s) the proposed circuit runs from (VDD, VCC, dual supplies).
- load_capacitance, load_resistance: the load the circuit drives in its reported results.
- source_impedance: the source or port impedance it is driven from or matched to.
- temperature: the temperature(s) at which the results were measured or simulated.
- corner: the process corner(s) named for the results ("TT", "SS and FF").
- analysis: the kinds of analysis or measurement behind the results, as ids from: dc, ac, tran, noise, pss
  (periodic steady state), sp (S-parameters).
- function: what the proposed circuit is for, in one short phrase.
- topology: the circuit's structure (stages, architecture), in one short phrase.
For each field:
- stated: false when the paper does not state it; then give "" and [] for the rest.
- value_as_printed: the value exactly as printed ("1.8 V", "±1 V", "25 °C", "0 to 70 °C"); for analysis the ids,
  comma-separated; for corner, function and topology a short phrase, copied from the paper where possible.
- numbers: the number(s) in the value as printed, without a sign symbol such as ±; two for a range; [] for text.
- unit: the unit as printed ("V", "pF", "kΩ", "°C"); "" for text.
- quote: the sentence that states it, copied character for character from the paper text; for a table,
  "<column header> | <row label> | <cell>" copied from that table. A printed value must appear in the quote."""

FIELD_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["stated", "value_as_printed", "numbers", "unit", "quote"],
                "properties": {"stated": {"type": "boolean"}, "value_as_printed": {"type": "string"},
                               "numbers": {"type": "array", "items": {"type": "number"}},
                               "unit": {"type": "string"}, "quote": {"type": "string"}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": FIELDS,
          "properties": {f: FIELD_SCHEMA for f in FIELDS}}
REPLY_COLUMNS = ["paper", "rung", "run", "field", "stated", "value_as_printed", "numbers", "unit", "quote",
                 "value_key", "grounded", "answer_key", "vs_key"]


def request(row, vocab):
    doc = paper_parts(row, vocab)[0]
    return {"system": SYSTEM, "user": f'Paper: "{doc["meta"]["title"]}"\n\nPaper text:\n{paper_text(doc)}',
            "schema": SCHEMA}


# ---------------------------------------------------------------- checks on one field

def si_numbers(numbers, unit):
    """Magnitudes in SI units ('pF' -> e-12); temperatures stay in °C."""
    _, power = parse_unit(unit.replace("°C", "").replace("℃", ""))
    return sorted(abs(n) * 10 ** power for n in numbers)


def value_key(field, item):
    """A comparable form of a value, so the same value from two runs counts as one."""
    if field in NUMERIC:
        return " ".join(f"{n:.3g}" for n in si_numbers(item["numbers"], item["unit"]))
    if field == "analysis":
        return ",".join(sorted({i for i in ANALYSIS_IDS if re.search(rf"\b{i}\b", item["value_as_printed"].lower())}))
    return squash(item["value_as_printed"])


def grounded(item, text):
    """The quote is in our text (case and spaces ignored), or a table quote's every part is; else every number of
    the value is somewhere in the text. False means invented."""
    q = squash(item["quote"])
    if q and (q in text or ("|" in q and all(p in text for p in q.split("|") if p))):
        return True
    numbers = NUMBER.findall(item["value_as_printed"])
    return bool(numbers) and all(n in text for n in numbers)


def answer_key(gt, aliases):
    """{field: (values, text)} from one answer-key file, for the fields it has."""
    out = defaultdict(lambda: ([], ""))
    for c in gt["constraints"]:
        cid = constraint_id(c.get("parameter"), aliases)
        field = next((f for f, i in NUMERIC.items() if i == cid), None)
        v = c.get("value")
        if field and v is not None:
            values = [abs(v)] if isinstance(v, (int, float)) else [abs(x) for x in v.values()]
            out[field] = (sorted(out[field][0] + values), "")
    sc = gt.get("simulation_conditions") or {}
    t = sc.get("temperature_C")
    if t is not None:
        out["temperature"] = ([t] if isinstance(t, (int, float)) else sorted(t.values()), "")
    if sc.get("corner") and not NOT_STATED.match(sc["corner"]):
        out["corner"] = ([], sc["corner"])
    if sc.get("analysis"):
        out["analysis"] = ([], ",".join(sorted(sc["analysis"])))
    d = gt["designs"][0] if gt["designs"] else {}
    if d.get("function"):
        out["function"] = ([], d["function"])
    if (d.get("topology_ref") or {}).get("value"):
        out["topology"] = ([], d["topology_ref"]["value"])
    return out


def close(a, b):
    return abs(a - b) <= TOLERANCE * (max(abs(a), abs(b)) or 1)


def versus_key(field, item, key):
    """match / partial / differs / missed against the answer key; 'no key' when it has none; '' for free text."""
    values, text = key.get(field, ([], ""))
    if field in FREE_TEXT:
        return ""
    if not values and not text:
        return "no key" if item["stated"] else ""
    if not item["stated"]:
        return "missed"
    if field in NUMERIC:
        got = si_numbers(item["numbers"], item["unit"])
        hits_key = sum(any(close(v, g) for g in got) for v in values)
        hits_got = sum(any(close(v, g) for v in values) for g in got)
        if hits_key == len(values) and hits_got == len(got):
            return "match"
        return "partial" if hits_key else "differs"
    mine, theirs = set(value_key(field, item).split(",")), set(text.lower().split(","))
    if field == "corner":
        mine, theirs = {value_key(field, item)}, {squash(text)}
    return "match" if mine == theirs else "partial" if mine & theirs else "differs"


# ---------------------------------------------------------------- running

def collect(rows, rungs, runs, experiment):
    """Send every (model, paper, run) and check each field. Returns the replies.csv rows."""
    aliases, out = load_aliases(), []
    for rung in rungs:
        calls = send_all(experiment, rung, rung, request, rows, runs)
        for row in rows:
            pid = row["paper_id"]
            with open(os.path.join(DATA_DIR, "ground_truth", pid + ".json"), encoding="utf-8") as f:
                key = answer_key(json.load(f), aliases)
            text = pdf_text(row) + squash(paper_text(paper_parts(row, VOCAB)[0]))
            for k in range(1, runs + 1):
                r = calls[(pid, k)]
                if not r["ok"]:
                    print(f"  {rung} {pid} run {k}: no reply, counted as not stated")
                for field in FIELDS:
                    item = (r["reply"] or {}).get(field) or {"stated": False, "value_as_printed": "", "numbers": [],
                                                             "unit": "", "quote": ""}
                    item["stated"] = item["stated"] and not NOT_STATED.match(item["value_as_printed"])
                    values, ktext = key.get(field, ([], ""))
                    out.append({"paper": pid, "rung": rung, "run": k, "field": field, "stated": item["stated"],
                                "value_as_printed": item["value_as_printed"], "numbers": item["numbers"],
                                "unit": item["unit"], "quote": item["quote"],
                                "value_key": value_key(field, item) if item["stated"] else "",
                                "grounded": grounded(item, text) if item["stated"] else "",
                                "answer_key": ktext or " ".join(f"{v:.3g}" for v in values),
                                "vs_key": versus_key(field, item, key)})
    return out


def summary(replies, rungs, runs, n_papers):
    md = [f"X7 on val ({n_papers} papers, {runs} runs). filled = papers x runs with a value; grounded = of those, "
          "the quote or value is in our text (the rest are invented); stable = papers where all runs agree "
          "(free-text fields excluded); against the answer key, counted over papers x runs.", "",
          "| Field | model | filled | grounded | stable | match | partial | differs | missed | no key |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for field in FIELDS:
        for rung in rungs:
            rs = [r for r in replies if r["field"] == field and r["rung"] == rung]
            filled = [r for r in rs if r["stated"]]
            by_paper = defaultdict(set)
            for r in rs:
                by_paper[r["paper"]].add(r["value_key"])
            stable = "" if field in FREE_TEXT else f"{sum(len(v) == 1 for v in by_paper.values())}/{len(by_paper)}"
            count = lambda s: sum(r["vs_key"] == s for r in rs)
            md.append(f"| {field} | {rung} | {len(filled)}/{len(rs)} | {sum(r['grounded'] is True for r in filled)}"
                      f"/{len(filled)} | {stable} | " + " | ".join(str(count(s)) for s in
                      ("match", "partial", "differs", "missed", "no key")) + " |")
    return "\n".join(md)


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rungs", default=",".join(RUNGS))
    ap.add_argument("--papers", help="comma-separated paper ids (default: all val)")
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--experiment", default=EXPERIMENT)
    args = ap.parse_args()
    folder = os.path.join(OUT_ROOT, args.experiment)
    rows = [r for r in val_rows() if not args.papers or r["paper_id"] in args.papers.split(",")]
    rungs = args.rungs.split(",")
    replies = collect(rows, rungs, args.runs, args.experiment)
    os.makedirs(folder, exist_ok=True)
    write_csv(os.path.join(folder, "replies.csv"), REPLY_COLUMNS, replies)
    text = summary(replies, rungs, args.runs, len(rows))
    with open(os.path.join(folder, "summary.md"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print("\n" + text)


if __name__ == "__main__":
    main()
