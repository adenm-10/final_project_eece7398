"""S12 assemble the design-task JSON, S13 validate it."""
import json
import os
import re

import jsonschema

from partA.extract import scan_captions
from partA.read import REPO

SCHEMA_PATH = os.path.join(REPO, "partA", "part_a.schema.json")

# checklist entries (metrics.yaml) that a constraint parameter with another name also fills
CHECK_PARAMETERS = {"process": {"technology", "feature_size"}}


OBJECTIVE_KEYS = ["variant", "metric", "metric_id", "operator", "value", "approximate", "tolerance", "unit",
                  "raw", "conditions", "origin", "status", "evidence_ids"]
CONSTRAINT_KEYS = ["variant", "parameter", "operator", "value", "approximate", "tolerance", "unit", "raw",
                   "status", "evidence_ids"]


# words dropped when comparing text values ("0.18-µm CMOS process" is "0.18 μm CMOS")
TEXT_FILLER = re.compile(r"\b(?:process|technology)\b|[^0-9a-z]", re.I)


def load_schema():
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def squash(text):
    """Drop all whitespace so line breaks don't break quote matching."""
    return re.sub(r"\s+", "", text or "")


def caption_line(doc, label, page):
    """The caption's first line exactly as printed on the page, e.g. 'Fig. 6. Proposed SMC amplifier.'"""
    number = label.split()[-1]
    m = re.search(r"^\s*(Fig\.\s*" + number + r"\b.*)$", doc["pages"][page], re.M)
    return m.group(1).strip() if m else None


def value_key(value):
    """What two values must share to be the same value: text without filler words, µ = μ; numbers rounded."""
    if isinstance(value, str):
        return TEXT_FILLER.sub("", value.lower().replace("µ", "u").replace("μ", "u"))
    if isinstance(value, dict):
        return tuple(sorted((k, value_key(v)) for k, v in value.items()))
    return round(value, 12) if isinstance(value, float) else value


def fold_shared(items, name="parameter"):
    """Items with the same name (constraints: parameter; design variables: component_ref), value and unit
    become one item (technology printed in the abstract and in each design's table column; a transistor size
    printed in each design's column). Printed for several designs, it is shared: variant "all"."""
    groups = {}
    for c in items:
        groups.setdefault((c[name], value_key(c["value"]), c["unit"]), []).append(c)
    out = []
    for group in groups.values():
        variants = {c["variant"] for c in group}
        ids = sorted({i for c in group for i in c["evidence_ids"]}, key=lambda e: int(e[1:]))
        out.append({**group[0], "variant": variants.pop() if len(variants) == 1 else "all", "evidence_ids": ids})
    return out


def spec_item(spec, label):
    """Schema fields shared by objectives and constraints."""
    return {"variant": label["variant"], "operator": spec["operator"], "value": spec["value"],
            "approximate": spec["approximate"], "tolerance": spec["tolerance"], "unit": spec["unit"],
            "raw": spec["raw"], "status": spec["status"], "evidence_ids": spec["evidence_ids"]}


def assemble(doc, specs=(), evidence=(), labels=(), figure=None, design_variables=(), captions=None):
    """S12: metadata, topology figure, and the merged specs, filed by their labels.
    labels: one {"role", "origin", "variant"} per spec, from a classify() (rules.py or llm.py).
    figure: topology figure label, from a pick_topology_figure().
    design_variables: items from a find_design_variables(). captions: scan_captions() result (S4)."""
    meta = doc["meta"]
    kept = [(s, label) for s, label in zip(specs, labels) if label["role"] != "discard"]
    objectives = [{**spec_item(s, label), "metric": s["name"] or s["metric"], "metric_id": s["metric"],
                   "conditions": s["conditions_raw"] or None, "origin": label["origin"]}
                  for s, label in kept if label["role"] == "objective"]
    objectives = [{k: o[k] for k in OBJECTIVE_KEYS} for o in objectives]
    constraints = [{**spec_item(s, label), "parameter": s["metric"]} for s, label in kept if label["role"] == "constraint"]
    constraints = fold_shared([{k: c[k] for k in CONSTRAINT_KEYS} for c in constraints])
    sim = {"source_type": (captions or {}).get("source_type"), "corner": None, "temperature_C": None, "analysis": [], "other": [],
           "evidence_ids": []}
    for s in [s for s, label in kept if label["role"] == "test_condition"]:
        if s["kind"] == "test_condition" and isinstance(s["value"], str):    # "room temperature"
            sim["other"].append({"parameter": "temperature", "value": s["value"], "evidence_ids": s["evidence_ids"]})
        elif s["kind"] == "test_condition" and sim["temperature_C"] is None:
            sim["temperature_C"] = s["value"]
            sim["evidence_ids"] += s["evidence_ids"]
        if s["kind"] == "corner" and sim["corner"] is None:
            sim["corner"] = s["value"]
            sim["evidence_ids"] += s["evidence_ids"]

    # keep only evidence that an output item points at, then add the topology caption
    design_variables = fold_shared(list(design_variables), name="component_ref")
    used = set(all_evidence_ids([objectives, constraints, design_variables, sim]))
    evidence = [e for e in evidence if e["id"] in used]
    topo_ids = []
    fig = next((f for f in doc["figures"] if f["label"] == figure), None)
    if fig:
        quote = caption_line(doc, fig["label"], fig["page"]) or fig["caption"]
        topo_ids = ["e0"]   # merge numbers its evidence from e1
        evidence.append({"id": topo_ids[0], "page": fig["page"] + 1, "pages": [fig["page"] + 1],
                         "locator": fig["label"] + " caption", "quote": quote})

    # one design per label (doc["designs"]); they share the paper's circuit type and topology figure
    variants = doc.get("designs", ["main"])
    designs = [{"variant": v, "role": "proposed", "description": None,
                "circuit_type": meta["circuit_type"], "function": None,
                "topology_ref": {"value": None, "structures": None,
                                 "figure": figure, "evidence_ids": topo_ids}} for v in variants]
    missing = []          # the checklist items are added by missing_information()
    if not fig:
        missing.append({"field": f"designs[{variants[0]}].topology_ref.figure", "reason": "not_stated",
                        "note": "no schematic figure recommended by RoCktNet"})

    return {"source": {"paper_id": doc["paper_id"], "title": meta["title"],
                       "doi": meta["doi"], "year": meta["year"]},
            "designs": designs, "objectives": objectives, "constraints": constraints, "design_variables": design_variables,
            "simulation_conditions": sim, "evidence": evidence, "missing_information": missing}


def present(entry, task):
    """Is a checklist entry in the task? "simulation_conditions.corner", "constraints.vdd", or metric ids
    ("iip3|p1db_in": either one)."""
    if entry.startswith("simulation_conditions."):
        sim, key = task["simulation_conditions"], entry.split(".")[1]
        as_text = [o for o in sim["other"] if o["parameter"].lower().startswith(key.split("_")[0])]   # "room temperature"
        return sim[key] is not None or bool(as_text)
    if entry.startswith("constraints."):
        name = entry.split(".")[1]
        return any(c["parameter"] in CHECK_PARAMETERS.get(name, {name}) for c in task["constraints"])
    return any(o["metric_id"] in entry.split("|") for o in task["objectives"])


def missing_information(task, doc, vocab):
    """missing_information[] items. One per checklist entry (metrics.yaml: common + the circuit type's)
    that the task lacks: reason only_in_plot if a result-plot caption names the metric (S4), else not_stated.
    (needs_condition items are left out: on val they added 10 items and matched 1.)"""
    plot_metrics = set(scan_captions(doc, vocab)["plot_metrics"])
    checklist = vocab["checklists"]["common"] + vocab["checklists"].get(doc["meta"]["circuit_type"], [])
    items = []
    for entry in checklist:
        if present(entry, task):
            continue
        in_plot = any(m in plot_metrics for m in entry.split("|"))
        items.append({"field": entry if "." in entry else "objectives." + entry,
                      "reason": "only_in_plot" if in_plot else "not_stated",
                      "note": "shown only in a result plot" if in_plot else "not found in the text or tables"})
    return items


def all_evidence_ids(node):
    """Every id listed under an 'evidence_ids' key anywhere in the task."""
    ids = []
    if isinstance(node, dict):
        for key, value in node.items():
            ids += list(value) if key == "evidence_ids" else all_evidence_ids(value)
    elif isinstance(node, list):
        for item in node:
            ids += all_evidence_ids(item)
    return ids


def table_text(t):
    """All the OCR text of one table (S8 output), whitespace dropped."""
    parts = t["header"] + [r["label"] for r in t["rows"]] + [c for r in t["rows"] for c in r["cells"]] + t["notes"]
    return squash(" ".join(parts))


def quote_found(e, doc):
    """A table quote ("<pick> | <label> | <cell>") must have every part in that table's OCR text;
    any other quote must be on its page(s)."""
    table = next((t for t in doc.get("tables", []) if t["label"] == e["locator"] and t.get("rows")), None)
    if table:
        return all(squash(part) in table_text(table) for part in e["quote"].split(" | "))
    return any(squash(e["quote"]) in "".join(squash(pages[p - 1]) for p in (e["pages"] or [e["page"]]))
               for pages in (doc["pages"], doc["body_pages"]))


def validate(task, schema, doc):
    """S13: list of problem strings. Never edits the task."""
    problems = [f"schema: {'/'.join(map(str, e.path))}: {e.message}"
                for e in jsonschema.Draft202012Validator(schema).iter_errors(task)]
    quotes = {e["id"]: e for e in task["evidence"]}
    for eid in all_evidence_ids(task):
        if eid not in quotes:
            problems.append(f"evidence id {eid} does not exist")
    for e in task["evidence"]:
        if e["page"] is None:
            problems.append(f"{e['id']}: no page")
        elif e["pages"] and e["page"] != e["pages"][0]:
            problems.append(f"{e['id']}: page {e['page']} is not the first of pages {e['pages']}")
        elif not quote_found(e, doc):
            problems.append(f"{e['id']}: quote not found on page {e['page']}")
    for key in ["objectives", "constraints", "design_variables"]:
        for index, item in enumerate(task[key]):
            item_quotes = [squash(quotes[i]["quote"]) for i in item["evidence_ids"] if i in quotes]
            if not any(squash(item["raw"]) in q for q in item_quotes):
                problems.append(f"{key}[{index}]: raw '{item['raw']}' not in any of its quotes")
    return problems
