"""Run the Part A pipeline.

python -m partA.run --split val [--shallow]
python -m partA.run --paper 1408078
python -m partA.run --all
    --classifier rules      which classify() to use: rules (default), or haiku / sonnet / opus for the best LLM
                            setup of X5 (L1: the LLM labels the specs the rules found, with the whole paper as
                            context). LLM runs write to outputs/l1_<model>/ and reuse cached replies.
"""
import argparse
import csv
import json
import os
import sys
import traceback

from partA.build import assemble, load_schema, missing_information, validate
from partA.extract import scan_captions, scan_text
from partA.normalize import apply_context, load_vocab, merge, normalize, split_technology
from partA.read import DATA_DIR, REPO, load_papers, read_paper
from partA.tables import design_labels, device_candidates, read_cells, select_tables, table_candidates
from partA import rules

OUT_DIR = os.path.join(REPO, "outputs")
REPORT_COLUMNS = ["paper_id", "n_designs", "n_specs", "n_candidates", "n_unknown", "n_intro", "n_discarded",
                  "n_design_variables", "n_missing", "n_problems", "n_skipped_tables", "problems"]
# name -> classify(specs, doc); every entry has the same signature
CLASSIFIERS = {"rules": rules.classify}
LLM_CLASSIFIERS = ["haiku", "sonnet", "opus"]     # Qwen3-4B can't hold the whole paper (8k context), so no C4


def postprocess(doc, cands, vocab, classify=rules.classify, schema=None):
    """The fixed steps every approach's output goes through (shared post-processing):
    S9 normalize (technology -> feature size + process) -> S10 merge + evidence -> classify -> design variables
    -> S12 assemble + missing information -> S13 validate.
    cands: S7-format candidates (kind, metric, raw, numbers, unit_raw, quote, zone, locator, ...), from
    scan_text or from any other method. classify: any function with the classify(specs, doc) signature.
    Values whose raw text is not in their quote, or quotes not found on a page, come back in "problems"."""
    circuit_type = doc["meta"]["circuit_type"]
    cands = [normalize(s, vocab) for c in cands for s in split_technology(apply_context(c, circuit_type, vocab))]
    specs, evidence = merge(cands, doc)
    labels = classify(specs, doc)
    devices = [s for s in specs if s["kind"] == "device"]
    design_variables = rules.find_design_variables(doc, devices)
    captions = scan_captions(doc, vocab)
    task = assemble(doc, specs, evidence, labels, rules.pick_topology_figure(doc), design_variables, captions)
    task["missing_information"] += missing_information(task, doc, vocab)
    problems = validate(task, schema or load_schema(), doc)
    return {"cands": cands, "specs": specs, "evidence": evidence, "labels": labels, "devices": devices,
            "captions": captions, "task": task, "problems": problems}


def read_with_tables(row):
    """S1–S3 read_paper, then S8: doc["tables"] becomes the regions with their cells (OCR cache).
    Returns (doc, the S3 regions)."""
    doc = read_paper(row)
    regions = doc["tables"]
    doc["tables"] = read_cells(os.path.join(DATA_DIR, row["pdf_file"]), regions)
    return doc, regions


def pipeline(row, vocab, classifier="rules", schema=None):
    """The rules pipeline for one paper: S1–S3 read, S8 cells (OCR cache), S6 picks, S7 keyword scan plus
    the picked table cells and the device-size tables, then postprocess(). doc["tables"] becomes S8's output (regions + rows), doc["designs"]
    the design labels; the S3 regions are kept in "regions". Returns every intermediate result."""
    doc, regions = read_with_tables(row)
    picks, doc["skipped_tables"] = select_tables(doc)
    doc["designs"] = design_labels(picks)              # ["main"], or one label per this-work column/row
    cands = scan_text(doc, vocab) + table_candidates(doc["tables"], picks, vocab) + device_candidates(doc["tables"])
    r = postprocess(doc, cands, vocab, CLASSIFIERS[classifier], schema)
    return {"doc": doc, "regions": regions, "picks": picks, **r}


def llm_pipeline(row, vocab, rung, run=1):
    """The best X5 setup (L1, C4 context) for one paper. It calls the experiment code itself
    (experiments/llm_common.py holds the prompt), so the output is the X5 output of run `run`; cached replies
    are reused and a new reply is only asked for when the prompt changed."""
    sys.path.insert(0, os.path.join(REPO, "experiments"))
    from llm_common import label_request, label_task, paper_parts
    from partA import llm
    req = label_request("c4")(row, vocab)
    reply = llm.ask(rung, req["system"], req["user"], req["schema"], run=run,
                    log={"experiment": "run", "arm": f"l1_{rung}", "paper": row["paper_id"]})
    if not reply["ok"]:
        raise RuntimeError(f"no valid LLM reply: {reply['error']}")
    return {"doc": paper_parts(row, vocab)[0], **label_task(row, vocab, reply["reply"])}


def where(ids, task):
    """Evidence ids -> short citations: ["p. 3, Table I", "p. 5, Sec. III"]."""
    by_id = {e["id"]: e for e in task["evidence"]}
    cite = lambda e: ", ".join(x for x in (e["page"] and f"p. {e['page']}", e["locator"]) if x)
    return [cite(by_id[i]) for i in ids if i in by_id]


def tidy(value):
    """Numbers to 6 significant digits for printing (3.7999999999999995e-05 -> 3.8e-05)."""
    if isinstance(value, dict):
        return {k: tidy(v) for k, v in value.items()}
    if isinstance(value, float):
        return float(f"{value:.6g}")
    return value


def simple_view(task):
    """The task in the shape of the handout's op-amp example: same data, fewer keys, evidence as short
    citations. Values stay in SI units. With more than one design, items carry their variant."""
    several = len(task["designs"]) > 1
    def item(x, keys):
        out = {"variant": x["variant"]} if several else {}
        out.update({name: tidy(x[k]) for name, k in keys})
        out["evidence"] = where(x["evidence_ids"], task)
        return out
    topologies = [dict({"variant": d["variant"]} if several else {},
                       value=d["topology_ref"]["value"], figure=d["topology_ref"]["figure"],
                       evidence=where(d["topology_ref"]["evidence_ids"], task)) for d in task["designs"]]
    sim = task["simulation_conditions"]
    return {"source": {"paper": task["source"]["paper_id"], "title": task["source"]["title"]},
            "circuit_type": task["designs"][0]["circuit_type"] if task["designs"] else None,
            "topology_ref": topologies if several else (topologies[0] if topologies else None),
            "objectives": [item(o, [("metric", "metric_id"), ("operator", "operator"), ("value", "value"), ("unit", "unit")]) for o in task["objectives"]],
            "constraints": [item(c, [(k, k) for k in ("parameter", "value", "unit")]) for c in task["constraints"]],
            "design_variables": [item(d, [(k, k) for k in ("name", "kind", "value", "unit")]) for d in task["design_variables"]],
            "simulation_conditions": {"corner": sim["corner"], "temperature_C": sim["temperature_C"],
                                      "analysis": sim["analysis"]},
            "evidence": list(dict.fromkeys(where([e["id"] for e in task["evidence"]], task))),   # unique, in order
            "missing_information": [f"{m['field']}: {m['reason']}" for m in task["missing_information"]]}


def run_paper(row, schema, vocab, classifier="rules", out_dir=OUT_DIR):
    r = pipeline(row, vocab, classifier, schema) if classifier in CLASSIFIERS else llm_pipeline(row, vocab, classifier)
    doc, cands, specs, labels, task, problems = (r["doc"], r["cands"], r["specs"], r["labels"], r["task"],
                                                 r["problems"])
    with open(os.path.join(out_dir, row["paper_id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(task, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "simple", row["paper_id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(simple_view(task), f, indent=2, ensure_ascii=False)
    return {"paper_id": row["paper_id"], "n_designs": len(task["designs"]),
            "n_specs": len(task["objectives"]) + len(task["constraints"]),
            "n_candidates": len(cands), "n_intro": sum(s["zone"] == "intro" for s in specs),
            "n_discarded": sum(label["role"] == "discard" for label in labels),   # dropped: in the introduction, device names, or unknown kind
            "n_design_variables": len(task["design_variables"]),
            "n_unknown": sum(not c["known"] and c["metric"] is not None for c in cands),
            "n_missing": len(task["missing_information"]), "n_problems": len(problems),
            "n_skipped_tables": len(doc.get("skipped_tables", [])), "problems": "; ".join(problems)}


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--split", choices=["val", "eval"])
    group.add_argument("--paper")
    group.add_argument("--all", action="store_true")
    ap.add_argument("--shallow", action="store_true", help="only the 5-paper quick set")
    ap.add_argument("--classifier", choices=list(CLASSIFIERS) + LLM_CLASSIFIERS, default="rules")
    args = ap.parse_args()

    out_dir = OUT_DIR if args.classifier in CLASSIFIERS else os.path.join(OUT_DIR, "l1_" + args.classifier)
    os.makedirs(os.path.join(out_dir, "simple"), exist_ok=True)
    schema, vocab = load_schema(), load_vocab()
    report = []
    for row in load_papers(split=args.split, shallow=args.shallow, paper_id=args.paper):
        if row["pdf_status"] != "present":
            print(f"{row['paper_id']}: skipped, PDF {row['pdf_status']}")
            continue
        try:
            line = run_paper(row, schema, vocab, args.classifier, out_dir)
        except Exception:
            print(f"{row['paper_id']}: FAILED")
            traceback.print_exc()
            continue
        report.append(line)
        print(f"{line['paper_id']}: {line['n_specs']} specs, {line['n_missing']} missing, "
              f"{line['n_problems']} problems")

    with open(os.path.join(out_dir, "report.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        writer.writerows(report)


if __name__ == "__main__":
    main()
