"""X3-X6 and X9 · How much of the job should the LLM do? (the LLM ladder). Prompts are in llm_common.py.

python experiments/llm_ladder.py x3          labelling context: C2 (spec + its sentence) vs C4 (+ whole paper)
python experiments/llm_ladder.py x4          widen the LLM's role one level at a time (Sonnet)
python experiments/llm_ladder.py x5          the best level (L1) with Haiku, Sonnet and Opus
python experiments/llm_ladder.py x6          the best setups, once, on the 19 test papers
python experiments/llm_ladder.py x9          L4 on the 19 test papers (added after X6; prompt unchanged)
python experiments/llm_ladder.py traceable   exploratory: L4 scored with its untraceable values removed
python experiments/llm_ladder.py x4 --show l4    print the first paper's prompt for a level, send nothing

Levels (each output goes through the same postprocess(), so every level gets the same grounding check):
  L0  rules pipeline (baseline)
  L1  the LLM labels the specs the rules found: role, origin, variant (context C2 or C4)
  L2  the LLM labels the found specs and adds the ones the rules missed, each with a verbatim quote
  L4  the LLM reads the PDF itself (Claude Code's Read tool) and lists every spec and design variable with a
      quote; none of our extraction is used, only the shared normalize, merge, design-variable rule and checks
LLM arms run 3 times. Every reply is cached (partA/llm.py), so a rerun sends nothing.
Results: experiments/out/<experiment>/summary.md (mean and range over runs).
"""
import argparse
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MEASURES_NOTE, OUT_ROOT, val_rows  # noqa: E402
from llm_common import (RUNS, VOCAB, add_request, add_task, label_request, label_task, paper_parts,  # noqa: E402
                        pdf_request, pdf_task, rules_arm, run_llm_arm, summarise)
from partA import score  # noqa: E402
from partA.build import load_schema, validate  # noqa: E402
from partA.read import load_papers  # noqa: E402

# C4 was chosen from an early one-paper X3 check; the full X3 run does not favour it over C2 (docs/RESULTS.md, 5)
L1_CONTEXT = "c4"
BEST_LEVEL = "l1"           # the X4 winner
BEST_RUNG = "opus"          # the best model at L1 (X5: F1 0.707; F1 = harmonic mean of precision and recall)
CHEAP_RUNG = "haiku"        # the cheapest good model there (X5: F1 0.701 at about 1/35 of Opus's list cost)
X3_ARMS = {"c2_qwen": ("qwen", "c2"), "c2_haiku": ("haiku", "c2"), "c2_sonnet": ("sonnet", "c2"),
           "c4_haiku": ("haiku", "c4"), "c4_sonnet": ("sonnet", "c4")}


def levels(l1_context=L1_CONTEXT):
    """level -> (request builder, reply -> task)."""
    return {"l1": (label_request(l1_context), label_task), "l2": (add_request, add_task),
            "l4": (pdf_request, pdf_task)}


def run_levels(experiment, rung, names, rows, include_rules=True):
    arms = {"l0_rules": rules_arm(experiment, rows)} if include_rules else {}
    for name in names:
        build, to_task = levels()[name]
        arm = f"{name}_{rung}"
        out = run_llm_arm(experiment, arm, rung, build, to_task, rows, RUNS)
        arms[arm] = {"results": out["runs"], "calls": out["calls"], "rung": rung, "unfound": out["unfound"],
                     "absent": out["absent"], "unlabelled": out["unlabelled"]}
    return arms


def test_rows():
    """The test papers with a PDF (lmwc.2010.2056675 has none and is left out of every arm)."""
    return [r for r in load_papers(split="eval") if r["pdf_status"] == "present"]


def x3():
    rows = val_rows()
    arms = {"rules": rules_arm("x3_classify", rows)}
    for name, (rung, context) in X3_ARMS.items():
        out = run_llm_arm("x3_classify", name, rung, label_request(context), label_task, rows, RUNS)
        arms[name] = {"results": out["runs"], "calls": out["calls"], "rung": rung, "unfound": out["unfound"],
                      "absent": out["absent"]}
    summarise("x3_classify", arms, "rules", len(rows))


def x4():
    rows = val_rows()
    summarise("x4_integration", run_levels("x4_integration", "sonnet", ["l1", "l2", "l4"], rows), "l0_rules",
              len(rows))


def x5():
    rows = val_rows()
    arms = {"l0_rules": rules_arm("x5_models", rows)}
    for rung in ["haiku", "sonnet", "opus"]:
        arms.update(run_levels("x5_models", rung, [BEST_LEVEL], rows, include_rules=False))
    summarise("x5_models", arms, "l0_rules", len(rows))


def x6():
    rows = test_rows()
    arms = {"l0_rules": rules_arm("x6_final_eval", rows)}
    for rung in [BEST_RUNG, CHEAP_RUNG]:
        arms.update(run_levels("x6_final_eval", rung, [BEST_LEVEL], rows, include_rules=False))
    summarise("x6_final_eval", arms, "l0_rules", len(rows))


def x9():
    rows = test_rows()
    arms = {"l0_rules": rules_arm("x9_l4_eval", rows)}
    arms.update(run_levels("x9_l4_eval", "sonnet", ["l4"], rows, include_rules=False))
    summarise("x9_l4_eval", arms, "l0_rules", len(rows))


# ---------------------------------------------------------------- exploratory: L4 with the evidence rule enforced

def traceable_only(task, problems):
    """The task without the facts the evidence check (S13) flags."""
    bad = score.invented_keys(task, problems)
    out = copy.deepcopy(task)
    for key in score.ROLES:
        out[key] = [item for i, item in enumerate(task.get(key, [])) if (key, i) not in bad]
    if ("simulation_conditions", 0) in bad:
        out["simulation_conditions"]["temperature_C"] = None
    return out


def traceable():
    """Re-scores the saved L4 outputs of X4 and X9 (run those first), as reported and with every value that fails
    the evidence check removed. Sends nothing."""
    schema, aliases = load_schema(), score.load_aliases()
    def scored(runs):
        lines, _ = score.score_tasks(runs, VOCAB, aliases, "full")
        get = {m: v for g, m, n, d, v in lines if g == "ALL"}
        return [get[m] for m in ("f1", "precision", "recall", "facts_out", "invented")]
    md = [MEASURES_NOTE, "", "Exploratory. L4 (Sonnet reads the PDF) scored as reported, and with every value that fails the evidence "
          "check removed. Mean over runs.", "",
          "| Papers | as reported: F1 / P / R | values out | fail the check | traceable only: F1 / P / R |",
          "|---|---|---|---|---|"]
    for label, experiment, rows in [("tuning papers (X4)", "x4_integration", val_rows()),
                                    ("test papers (X9)", "x9_l4_eval", test_rows())]:
        reported, kept = [], []
        for run in range(1, RUNS + 1):
            full, clean = [], []
            for row in rows:
                path = os.path.join(OUT_ROOT, experiment, f"l4_sonnet_r{run}", row["paper_id"] + ".json")
                task = score.load_json(path) if os.path.exists(path) else None
                problems = validate(task, schema, paper_parts(row, VOCAB)[0]) if task else []
                full.append((row, task, problems))
                clean.append((row, traceable_only(task, problems) if task else None, []))
            reported.append(scored(full))
            kept.append(scored(clean))
        mean = [sum(col) / len(col) for col in zip(*reported)]
        mean_kept = [sum(col) / len(col) for col in zip(*kept)]
        md.append(f"| {label} | {mean[0]:.3f} / {mean[1]:.3f} / {mean[2]:.3f} | {mean[3]:.0f} | {mean[4]:.0f} | "
                  f"{mean_kept[0]:.3f} / {mean_kept[1]:.3f} / {mean_kept[2]:.3f} |")
    folder = os.path.join(OUT_ROOT, "l4_traceable")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))


EXPERIMENTS = {"x3": x3, "x4": x4, "x5": x5, "x6": x6, "x9": x9, "traceable": traceable}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment", choices=list(EXPERIMENTS))
    ap.add_argument("--show", choices=["c2", "c4", "l2", "l4"], help="print the first paper's prompt and stop")
    args = ap.parse_args()
    if args.show:
        build = label_request(args.show) if args.show in ("c2", "c4") else levels()[args.show][0]
        rows = test_rows() if args.experiment in ("x6", "x9") else val_rows()
        req = build(rows[0], VOCAB)
        print(req["system"], "\n\n---- user ----\n", req["user"], "\n\n---- schema ----\n", json.dumps(req["schema"]))
        print(f"\ntools: {req.get('tools', '')!r}")
    else:
        EXPERIMENTS[args.experiment]()
