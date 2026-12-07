"""Which rules matter? Turn off one rule group at a time, rerun the rules pipeline, and score it.

python experiments/rule_ablation.py        (tuning and test papers, about 30 minutes, no LLM)

Post-hoc analysis, added after the test run: nothing here is tuned, it only measures how much F1 (the harmonic
mean of precision and recall) each group of hand-written rules carries. Each group is switched off by replacing
one function or constant for the duration of its run (patched()). Results: experiments/out/rule_ablation/summary.md and summary.csv.
"""
import contextlib
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MEASURES_NOTE, OUT_ROOT  # noqa: E402
from partA import extract, read, run, tables  # noqa: E402
from partA.build import load_schema  # noqa: E402
from partA.normalize import load_vocab  # noqa: E402
from partA.score import load_aliases, score_tasks  # noqa: E402

NEVER = re.compile(r"(?!x)x")        # a regex that matches nothing
ORIGINAL = {"scan_text": run.scan_text, "classify": run.CLASSIFIERS["rules"]}


def no_intro_filter(specs, doc):
    """classify() without "values in the introduction are prior work"."""
    return ORIGINAL["classify"]([{**s, "zone": "body" if s["zone"] == "intro" else s["zone"]} for s in specs], doc)


# group name -> (what the rules do, [(module, attribute, replacement)])
GROUPS = {
    "glyph_map": ("symbols drawn as images (µ, Ω, ≤) mapped back to characters", [(read, "GLYPHS", {})]),
    "header_footer": ("running headers and footers dropped from the text",
                      [(read, "HEADER_BAND", 0.0), (read, "FOOTER_BAND", 1.01)]),
    "references_cut": ("text after REFERENCES / ACKNOWLEDGMENT dropped", [(read, "END_RE", NEVER)]),
    "text_scan": ("number + unit + metric name found in sentences", [(run, "scan_text", lambda doc, vocab: [])]),
    "list_pairing": ('"A, B and C are x, y and z (respectively)" paired in order',
                     [(extract, "pair_respectively", lambda *a: None), (extract, "pair_parallel", lambda *a: None)]),
    "intro_filter": ("values in the introduction treated as prior work", [(run.CLASSIFIERS, "rules", no_intro_filter)]),
    "circuit_context": ('names read by circuit type (an LNA\'s "gain" is power gain)',
                        [(run, "apply_context", lambda cand, circuit_type, vocab: cand)]),
    "perf_tables": ("values read from performance tables", [(run, "table_candidates", lambda *a: [])]),
    "this_work_column": ('"this work" / not-cited column or row picked in comparison tables',
                         [(tables, "pick_columns", lambda t, values: []), (tables, "pick_rows", lambda t: [])]),
    "device_tables": ("transistor sizes read from device tables", [(run, "device_candidates", lambda tables_: [])]),
    "device_sentences": ('component values in sentences ("Lg = 1.4 nH", "W/L = 8/0.5")',
                         [(run, "scan_text", lambda doc, vocab: [c for c in ORIGINAL["scan_text"](doc, vocab)
                                                                 if c["kind"] != "device"])]),
    "unit_fixes": ('table unit spellings repaired ("V/μS" is V/µs, "sqrt Hz" is √Hz)', [(tables, "UNIT_FIXES", [])]),
}
MEASURES = ["f1", "precision", "recall", "recall:objective", "recall:constraint", "recall:design_variable"]


@contextlib.contextmanager
def patched(changes):
    """Set each (module or dict, name) to its replacement, and put the originals back afterwards."""
    get = lambda obj, name: obj[name] if isinstance(obj, dict) else getattr(obj, name)
    put = lambda obj, name, value: obj.__setitem__(name, value) if isinstance(obj, dict) else setattr(obj, name, value)
    saved = [(obj, name, get(obj, name)) for obj, name, _ in changes]
    for obj, name, value in changes:
        put(obj, name, value)
    try:
        yield
    finally:
        for obj, name, value in saved:
            put(obj, name, value)


def score_split(split, schema, vocab, aliases):
    """{measure: value} for the rules pipeline on one split, as it is patched right now."""
    runs = []
    for row in read.load_papers(split=split):
        if row["pdf_status"] == "present":
            r = run.pipeline(row, vocab, schema=schema)
            runs.append((row, r["task"], r["problems"]))
    lines, _ = score_tasks(runs, vocab, aliases, "full")
    return {m: value for g, m, num, den, value in lines if g == "ALL" and m in MEASURES}


def main():
    schema, vocab, aliases = load_schema(), load_vocab(), load_aliases()
    results = {}
    for name, (what, changes) in [("all rules", ("the full rules pipeline", []))] + list(GROUPS.items()):
        with patched(changes):
            results[name] = {split: score_split(split, schema, vocab, aliases) for split in ("val", "eval")}
        print(f"{name:18s} F1 tuning {results[name]['val']['f1']:.3f}  test {results[name]['eval']['f1']:.3f}")

    base = results["all rules"]
    order = sorted(GROUPS, key=lambda n: results[n]["val"]["f1"] - base["val"]["f1"])   # biggest loss first
    md = [MEASURES_NOTE, "", "F1 change when one rule group is switched off (full score). Negative = the rules help.", "",
          "| Rule group | What it does | ΔF1 tuning | ΔF1 test | Δrecall objectives (tuning / test) | "
          "Δrecall design variables (tuning / test) |", "|---|---|---|---|---|---|",
          f"| all rules | the full rules pipeline | F1 {base['val']['f1']:.3f} | F1 {base['eval']['f1']:.3f} | | |"]
    delta = lambda n, s, m: (results[n][s][m] or 0) - (base[s][m] or 0)
    for n in order:
        md.append(f"| {n} | {GROUPS[n][0]} | {delta(n, 'val', 'f1'):+.3f} | {delta(n, 'eval', 'f1'):+.3f} | "
                  f"{delta(n, 'val', 'recall:objective'):+.3f} / {delta(n, 'eval', 'recall:objective'):+.3f} | "
                  f"{delta(n, 'val', 'recall:design_variable'):+.3f} / {delta(n, 'eval', 'recall:design_variable'):+.3f} |")
    folder = os.path.join(OUT_ROOT, "rule_ablation")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    with open(os.path.join(folder, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["group", "split"] + MEASURES)
        for n, by_split in results.items():
            for split, values in by_split.items():
                writer.writerow([n, split] + [values.get(m) for m in MEASURES])
    print("\n" + "\n".join(md))


if __name__ == "__main__":
    main()
