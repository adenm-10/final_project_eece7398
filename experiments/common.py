"""Shared by the experiment scripts: run one arm on val, score it with
partA/score.py (rules: docs/SCORING.md), and compare arms paper by paper.

An arm is a function make(row, vocab) -> (task, problems): the task it builds for one paper and the
build.validate messages for it (postprocess() returns both, so every arm gets the same S9/S10/S13).
Outputs go to experiments/out/<experiment>/<arm>/: <paper>.json, score.csv, errors.csv, and the confident
procedure's score_confident.csv, errors_confident.csv (measures named f1_confident etc. in the results).
"""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from partA.normalize import load_vocab  # noqa: E402
from partA.read import REPO, load_papers  # noqa: E402
from partA.score import PROCEDURES, load_aliases, score_tasks, write_results  # noqa: E402

OUT_ROOT = os.path.join(REPO, "experiments", "out")
SPLIT = "val"                     # experiments never run on eval (only X6, once)
COMPARED = ["precision", "recall", "f1", "invented", "precision_confident", "recall_confident", "f1_confident"]
# First paragraph of every summary.md and compare.md, so each result file can be read on its own.
MEASURES_NOTE = ("How to read this file. A fact is one value from the paper with its unit and what it measures. "
                 "precision = share of the output facts that match the answer key; recall = share of the "
                 "answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). "
                 "invented = output values whose quote is not on the cited page or does not contain the number "
                 "(must be 0). *_confident = the same without supply, load, source impedance and temperature "
                 "(docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over "
                 "runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the "
                 "baseline's.")


def val_rows():
    return [r for r in load_papers(split=SPLIT) if r["pdf_status"] == "present"]


def run_arm(experiment, arm, make, rows=None):
    """Run make() on every val paper, save the tasks, score them. Returns {(group, measure): value}."""
    folder = os.path.join(OUT_ROOT, experiment, arm)
    os.makedirs(folder, exist_ok=True)
    vocab, runs = load_vocab(), []
    for row in rows or val_rows():
        task, problems = make(row, vocab)
        with open(os.path.join(folder, row["paper_id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(task, f, indent=2, ensure_ascii=False)
        runs.append((row, task, problems))
    print(f"\n== {experiment} / {arm}")
    results, aliases = {}, load_aliases()
    for procedure, suffix in PROCEDURES.items():     # both scoring procedures (docs/SCORING.md)
        lines, errs = score_tasks(runs, vocab, aliases, procedure)
        write_results(folder, lines, errs, suffix)
        results.update({(g, m + suffix): (num, den, value) for g, m, num, den, value in lines})
        if procedure == "full":
            errors = errs
    return results, errors


def compare(experiment, results, baseline, extra_measures=()):
    """Markdown tables: ALL per arm, then per-paper F1 with a win/loss count against the baseline arm.
    results: {arm: run_arm()[0]}. Also writes experiments/out/<experiment>/compare.md and .csv."""
    arms = list(results)
    measures = COMPARED + list(extra_measures)
    cell = lambda r, g, m: "" if (g, m) not in r else (
        f"{r[(g, m)][0]}/{r[(g, m)][1]} = {r[(g, m)][2]}" if r[(g, m)][1] not in (None, "") else str(r[(g, m)][2]))
    md = [MEASURES_NOTE, "", "| Measure (val, ALL) | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    md += [f"| {m} | " + " | ".join(cell(results[a], "ALL", m) for a in arms) + " |" for m in measures]
    papers = sorted({g for r in results.values() for g, _ in r if g != "ALL"})
    md += ["", "| Paper (F1) | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    for p in papers:
        md.append(f"| {p} | " + " | ".join(str(results[a][(p, 'f1')][2]) for a in arms) + " |")
    md += ["", f"| Against {baseline} | wins | losses | ties |", "|---|---|---|---|"]
    for a in arms:
        if a == baseline:
            continue
        diff = [results[a][(p, "f1")][2] - results[baseline][(p, "f1")][2] for p in papers]
        md.append(f"| {a} | {sum(d > 1e-9 for d in diff)} | {sum(d < -1e-9 for d in diff)} | "
                  f"{sum(abs(d) <= 1e-9 for d in diff)} |")
    text = "\n".join(md)
    folder = os.path.join(OUT_ROOT, experiment)
    with open(os.path.join(folder, "compare.md"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    with open(os.path.join(folder, "compare.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["arm", "group", "measure", "num", "den", "value"])
        for a in arms:
            for (g, m), (num, den, value) in results[a].items():
                writer.writerow([a, g, m, num, den, value])
    print("\n" + text)
    return text
