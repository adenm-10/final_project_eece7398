"""Sort every answer-key fact by what happened to it, for the failures_* figures (figures.py).

python outputs/figures/failures.py [--split eval|val] [--rules <arm dir>]

For each answer-key fact the rules arm did not get right, it finds where the paper prints the value (the
answer key's evidence locators) and what the pipeline did with that spot (the S6 table picks and skips).
Writes outputs/figures/data/facts_<split>.csv: one row per answer-key fact, with the rules label
(correct, missed, wrong_value, ...) and, for a miss, its failure mode (MODES below).
"""
import argparse
import collections
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(HERE, "data")
GT_DIR = os.path.join(REPO, "datasets", "part_a", "ground_truth")
RULES_DIRS = {"eval": "experiments/out/x6_final_eval/rules", "val": "experiments/out/x5_models/rules"}
GT_LABELS = ("correct", "missed", "wrong_value", "wrong_unit", "role_differs")   # labels that have an answer-key fact
ROLE_KEYS = {"objective": "objectives", "constraint": "constraints", "design_variable": "design_variables"}

# failure modes, in the order the figures show them
MODES = {
    "device_table": "Device-size table in an unfamiliar format",
    "cell": "Table read, cell not turned into a value",
    "sentence": "Value written in a sentence",
    "figure": "Value printed inside a figure",
    "this_work": "Table skipped: no \"this work\" column",
    "other": "Other (empty OCR, formula cells, no locator)",
}
SKIP_MODES = {"device sizes": "device_table", "no this-work": "this_work"}


def table_label(locator):
    m = re.search(r"TABLE\s+([IVXL\d]+)", locator or "", re.I)
    return "TABLE " + m.group(1).upper() if m else None


def locators(paper_id, row):
    """The answer key's evidence locators for the fact in this errors.csv row."""
    gt = json.load(open(os.path.join(GT_DIR, paper_id + ".json"), encoding="utf-8"))
    evidence = {e["id"]: e["locator"] for e in gt["evidence"]}
    facts = [f for f in gt[ROLE_KEYS[row["gt_role"]]] if str(f.get("raw")) == row["gt_raw"]]
    return [evidence[i] for f in facts[:1] for i in f.get("evidence_ids", []) if i in evidence]


def mode_of(locs, skipped, picked):
    tables = {t for t in map(table_label, locs) if t}
    if tables:
        if tables & picked:
            return "cell"
        for t in tables:
            for reason, mode in SKIP_MODES.items():
                if reason in skipped.get(t, ""):
                    return mode
        return "other"
    if not locs:
        return "other"
    return "figure" if all(re.search(r"fig", l, re.I) for l in locs) else "sentence"


def table_decisions(split):
    """paper -> (skipped {table: reason}, picked {table}) from the rules pipeline's S6."""
    sys.path.insert(0, REPO)
    from partA.run import load_papers, load_vocab, pipeline
    vocab, out = load_vocab(), {}
    for row in load_papers(split=split):
        if row["pdf_status"] == "present":
            r = pipeline(row, vocab)
            out[row["paper_id"]] = ({s["table"]: s["reason"] for s in r["doc"]["skipped_tables"]},
                                    {p["table"] for p in r["picks"]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["eval", "val"], default="eval")
    ap.add_argument("--rules", help="rules arm folder (default: the X6 one for the split)")
    args = ap.parse_args()
    errors = os.path.join(REPO, args.rules or RULES_DIRS[args.split], "errors.csv")
    decisions = table_decisions(args.split)
    rows = []
    for e in csv.DictReader(open(errors, encoding="utf-8")):
        if e["label"] not in GT_LABELS:
            continue
        mode = ""
        if e["label"] == "missed":
            skipped, picked = decisions[e["paper"]]
            mode = mode_of(locators(e["paper"], e), skipped, picked)
        rows.append({"paper": e["paper"], "gt_role": e["gt_role"], "gt_variant": e["gt_variant"],
                     "gt_id": e["gt_id"], "gt_raw": e["gt_raw"], "gt_value": e["gt_value"],
                     "rules_label": e["label"], "mode": mode})
    path = os.path.join(DATA, f"facts_{args.split}.csv")
    os.makedirs(DATA, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    counts = collections.Counter(r["mode"] or r["rules_label"] for r in rows)
    print(path, dict(counts))


if __name__ == "__main__":
    main()
