"""X8 · The LLM takes over pipeline blocks.

python experiments/llm_blocks.py                                   (val: every arm, Haiku and Opus, 3 runs)
python experiments/llm_blocks.py --rungs haiku --papers 1201998 --runs 1 --experiment x8_check   (cost check)
python experiments/llm_blocks.py --show table                      (print the first table prompt and stop)
python experiments/llm_blocks.py --split eval --arms x             (test papers, once; pass rule in docs/RESULTS.md)

Each LLM call gets the structured data the pipeline has built up to the block it replaces:
  table call   one per table: its S8 cells, every cell addressed r<row>c<col>, + title, abstract, design labels
               (replaces S6 table picking and the table and device-size rules)
  text call    one per text unit (the abstract and each section): its sentences, numbered, + title and abstract
               (replaces the S7 sentence scan)
The LLM cites a cell or a sentence number; the code builds the quote from it and keeps a fact only when every
number of its value is in that sentence, or in that cell's row (W and L often sit in two cells), so no fact can rest on a quote we can't find.
Arms (all go through the same S9-S13 and scorer, both procedures):
  t     LLM tables + rules text          x     rules tables + LLM text
  tx    LLM tables + LLM text            u     rules + LLM tables + LLM text (S10 merges the duplicates)
  txl   tx, then the L1 labelling call (Opus, whole paper) relabels its specs
LLM facts keep the LLM's role/origin/variant; rules facts keep the rules'. Design labels (variants) are the
rules' (S6) in every arm. Results: experiments/out/<experiment>/summary.md.
"""
import argparse
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT_ROOT  # noqa: E402
from llm_common import (LABEL_SYSTEM, ORIGINS, ROLE_TEXT, ROLES, RUNS, TASK_TEXT, VOCAB, WORKERS,  # noqa: E402
                        added_candidate, label_schema, labelled_specs, metric_ids, metric_list, paper_parts,
                        paper_text, rules_arm, spec_lines, summarise, variants, variants_text)
from partA import llm, rules  # noqa: E402
from partA.extract import scan_text, split_sentences, text_units  # noqa: E402
from partA.normalize import squash  # noqa: E402
from partA.read import load_papers  # noqa: E402
from partA.run import postprocess  # noqa: E402
from partA.tables import device_candidates, select_tables, table_candidates  # noqa: E402

EXPERIMENT = "x8_blocks"
RUNGS = ["haiku", "opus"]
ARMS = ["t", "x", "tx", "u", "txl"]
LABEL_RUNG = "opus"          # txl: the X5 best labeller
CELL = re.compile(r"^r(\d+)c(\d+)$")
DIGITS = re.compile(r"\d+(?:\.\d+)?")

# ---------------------------------------------------------------- prompts

ITEM_TEXT = """For each item:
- at: {at}
- metric (specs only): one id from the metric list in the user message.
- component (design variables only): the component's name as printed ("M1", "Lg", "R3").
- value_as_printed: the value exactly as printed there ("52.3 dB", "0.18-µm", "800/4").
- numbers: the number(s) of the value as printed ("-97"); two for a range, or W then L for a transistor size;
  none for a process name.
- unit: the unit as printed; when the value itself has none, the unit given in its row label, column header
  or caption ("dB", "µm"); "" if there is none.
- conditions: the conditions printed with it ("at 1 MHz"), else "".
- role, origin, variant: as defined above."""

WHAT_TEXT = """1. specs: every value that is an objective, constraint or test temperature of the circuit this paper
   proposes (or, for the process, the process name).
2. design_variables: every size or value of a component of the proposed circuit (transistor W/L, resistor,
   capacitor, inductor, bias current or voltage of a named element). A line naming several components
   ("M1, M2") gives one item per component.
Leave out values of other designs (prior work, references, circuits the paper only compares with), numbers
from equations or examples, and anything that is not a property of the proposed circuit."""

ROLES_TEXT = ROLE_TEXT.replace("- discard: anything else", "- (leave out of specs) anything else") + \
    "\n(Component sizes and values are not specs: they go in design_variables.)"

TABLE_SYSTEM = TASK_TEXT + """
The user message shows one table of the paper, read by OCR. Every cell has an address r<row>c<column>;
c0 is the row label. A column or row counts as the proposed circuit's when it reports that circuit, whatever
it is called. From this table only, list:
""" + WHAT_TEXT + "\n\n" + ROLES_TEXT + "\n\n" + ITEM_TEXT.format(
    at='the address of the one cell that holds the value ("r3c2").')

TEXT_SYSTEM = TASK_TEXT + """
The user message gives the paper's title and abstract for context, then one part of the paper split into
numbered sentences. From the numbered sentences only, list:
""" + WHAT_TEXT + "\n\n" + ROLES_TEXT + "\n\n" + ITEM_TEXT.format(
    at="the number of the one sentence that states the value.")


def item_schema(designs, vocab, at, component=False):
    props = {"at": at, "value_as_printed": {"type": "string"},
             "numbers": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
             "unit": {"type": "string"}, "conditions": {"type": "string"}, "variant": {"enum": variants(designs)}}
    if component:
        props["component"] = {"type": "string"}
    else:
        props.update(metric={"enum": metric_ids(vocab)}, role={"enum": ROLES[:3]}, origin={"enum": ORIGINS})
    return {"type": "object", "additionalProperties": False, "required": sorted(props), "properties": props}


def reply_schema(designs, vocab, at):
    return {"type": "object", "additionalProperties": False, "required": ["specs", "design_variables"],
            "$defs": {"spec": item_schema(designs, vocab, at), "dv": item_schema(designs, vocab, at, True)},
            "properties": {"specs": {"type": "array", "items": {"$ref": "#/$defs/spec"}},
                           "design_variables": {"type": "array", "items": {"$ref": "#/$defs/dv"}}}}


def head(doc):
    designs = doc["designs"]
    text = f'Paper: "{doc["meta"]["title"]}"\n\nAbstract: {doc["abstract"]}\n'
    if designs != ["main"]:
        text += f"The paper reports these designs: {', '.join(designs)}.\n"
    return text + "\n" + metric_list(VOCAB) + "\n\n"


def table_grid(t):
    lines = [f"{t['label']}: {t['caption']}", "header: " + " | ".join(
        f"c{k}: {h}" for k, h in enumerate(t["header"]))]
    for i, r in enumerate(t["rows"], 1):
        lines.append(f"r{i}: c0: {r['label']} | " + " | ".join(f"c{k}: {c}" for k, c in enumerate(r["cells"], 1)))
    return "\n".join(lines + [f"note: {n}" for n in t.get("notes", [])])


def units(doc):
    """The text units of the paper as (locator, zone, sentences), the abstract first (S7's split)."""
    return [(loc, zone, split_sentences(text)) for zone, loc, text, _ in text_units(doc) if text.strip()]


def requests(row):
    """Every LLM call for one paper: {("table", label) or ("text", unit index): ask() arguments}."""
    doc = paper_parts(row, VOCAB)[0]
    out = {}
    system_t = TABLE_SYSTEM.format(variants=variants_text(doc["designs"]))
    system_x = TEXT_SYSTEM.format(variants=variants_text(doc["designs"]))
    for t in doc.get("tables", []):
        if t.get("rows"):
            out[("table", t["label"])] = {"system": system_t, "user": head(doc) + table_grid(t),
                                          "schema": reply_schema(doc["designs"], VOCAB,
                                                                 {"type": "string", "pattern": CELL.pattern})}
    for i, (loc, _, sentences) in enumerate(units(doc)):
        numbered = "\n".join(f"[{k}] {s}" for k, s in enumerate(sentences, 1))
        out[("text", i)] = {"system": system_x, "user": head(doc) + f"=== {loc} ===\n" + numbered,
                              "schema": reply_schema(doc["designs"], VOCAB, {"type": "integer", "minimum": 1})}
    return out


# ---------------------------------------------------------------- replies -> candidates

def grounded_item(item, source, numbers_in=None, design_variable=False):
    """The item with its value as printed in the source, or None when a number of the value isn't in
    numbers_in (default: the source; for a table, its whole row, as W and L often sit in two cells).
    A design variable (a component value) also needs at least one number."""
    if design_variable and not item["numbers"]:
        return None
    src = squash(source).lower()
    where = squash(numbers_in).lower() if numbers_in is not None else src
    nums = [n for x in item["numbers"] for n in DIGITS.findall(x)] or DIGITS.findall(item["value_as_printed"])
    if any(n not in where for n in nums):
        return None
    value = item["value_as_printed"]
    if not value.strip() or squash(value).lower() not in src:
        if item.get("metric") == "process" or not nums:
            return None                              # a text value must be printed as given
        value = source                               # the number is there, the printed form differs: the cell
    return {**item, "value_as_printed": value}


def table_cands(doc, label, reply, counts):
    t = next(t for t in doc["tables"] if t["label"] == label)
    out = []
    for item, dv in [(i, False) for i in reply["specs"]] + [(i, True) for i in reply["design_variables"]]:
        m = CELL.match(item["at"])
        r, c = (int(m[1]), int(m[2])) if m else (0, 0)
        if not (1 <= r <= len(t["rows"]) and 1 <= c <= len(t["rows"][r - 1]["cells"])):
            counts["dropped"] += 1
            continue
        row = t["rows"][r - 1]
        cell = row["cells"][c - 1]
        g = grounded_item(item, cell, " ".join([row["label"]] + row["cells"]), dv)
        if g is None:
            counts["dropped"] += 1
            continue
        header = t["header"][c] if c < len(t["header"]) else ""
        quote = " | ".join(x for x in (header, row["label"], cell) if x)
        g = {**g, "where": label, "quote": quote}
        out.append(added_candidate(g, doc, None if dv else {k: g[k] for k in ("role", "origin", "variant")}))
    return out


def text_cands(doc, i, reply, counts):
    loc, _, sentences = units(doc)[i]
    out = []
    for item, dv in [(i, False) for i in reply["specs"]] + [(i, True) for i in reply["design_variables"]]:
        k = item["at"]
        g = grounded_item(item, sentences[k - 1], design_variable=dv) if 1 <= k <= len(sentences) else None
        if g is None or g["value_as_printed"] == sentences[k - 1]:     # a sentence is never a value
            counts["dropped"] += 1
            continue
        g = {**g, "where": loc, "quote": sentences[k - 1]}
        out.append(added_candidate(g, doc, None if dv else {k2: g[k2] for k2 in ("role", "origin", "variant")}))
    return out


def classify(specs, doc):
    """LLM facts keep the LLM's label, rules facts the rules' (one rules.classify call over all specs)."""
    base = rules.classify(specs, doc)
    return [dict(s["llm_label"]) if s.get("llm_label") and s["kind"] != "device" else b
            for s, b in zip(specs, base)]


def arm_cands(arm, doc, rules_cands, llm):
    """The candidate list of one arm. rules_cands: {"text", "table"}; llm: {"table", "text"} (LLM candidates)."""
    use = {"t": ("text",), "x": ("table",), "tx": (), "u": ("text", "table"), "txl": ()}[arm]
    llm_use = {"t": ("table",), "x": ("text",)}.get(arm, ("table", "text"))
    return [c for k in use for c in rules_cands[k]] + [c for k in llm_use for c in llm[k]]


# ---------------------------------------------------------------- running

def ask_all(experiment, rung, rows, runs, build):
    """{(paper, key, run): ask() result} for every request build(row) gives, WORKERS at a time."""
    jobs = [(row["paper_id"], key, k, req) for row in rows for key, req in build(row).items()
            for k in range(1, runs + 1)]
    def one(job):
        pid, key, k, req = job
        r = llm.ask(rung, req["system"], req["user"], req["schema"], run=k,
                    log={"experiment": experiment, "arm": f"{key[0]}_{rung}", "paper": pid})
        if not r["ok"]:
            print(f"  {rung} {pid} {key} run {k}: FAILED {str(r['error'])[:120]}", flush=True)
        return (pid, key, k), r
    with ThreadPoolExecutor(WORKERS) as pool:
        return dict(pool.map(one, jobs))


def run_rung(experiment, rung, rows, runs, arms):
    from common import run_arm
    calls = ask_all(experiment, rung, rows, runs, requests)
    out = {}
    label_calls = {}
    for arm in arms:
        res = {"runs": [], "calls": [], "dropped": []}
        if arm == "txl":
            label_calls = label_all(experiment, rows, runs, calls)
        for k in range(1, runs + 1):
            counts = {"dropped": 0}
            def make(row, vocab, k=k, arm=arm, counts=counts):
                doc, _ = paper_parts(row, vocab)
                picks, _ = select_tables(doc)
                rules_cands = {"text": scan_text(doc, vocab),
                               "table": table_candidates(doc["tables"], picks, vocab) + device_candidates(doc["tables"])}
                llm_cands = llm_candidates(row, doc, calls, k, counts)
                cands = arm_cands(arm, doc, rules_cands, llm_cands)
                r = postprocess(doc, cands, vocab, classify)
                if arm == "txl":
                    reply = label_calls.get((row["paper_id"], k))
                    if reply and reply["ok"]:
                        r = relabel(doc, cands, vocab, r["specs"], reply["reply"])
                return r["task"], r["problems"]
            results, _ = run_arm(experiment, f"{arm}_{rung}_r{k}", make, rows)
            res["runs"].append(results)
            res["dropped"].append(counts["dropped"])
        used = {"t": ("table",), "x": ("text",)}.get(arm, ("table", "text"))
        res["calls"] = [r for (pid, key, k), r in calls.items() if key[0] in used]
        if arm == "txl":
            res["calls"] += list(label_calls.values())
        out[f"{arm}_{rung}"] = {"results": res["runs"], "calls": res["calls"], "rung": rung,
                                "dropped": res["dropped"]}
    return out


def llm_candidates(row, doc, calls, k, counts):
    out = {"table": [], "text": []}
    for (pid, key, run), r in calls.items():
        if pid != row["paper_id"] or run != k or not r["ok"]:
            continue
        if key[0] == "table":
            out["table"] += table_cands(doc, key[1], r["reply"], counts)
        else:
            out["text"] += text_cands(doc, key[1], r["reply"], counts)
    return out


def label_all(experiment, rows, runs, calls):
    """txl: one L1 labelling call (whole paper, C4 context) per paper and run, over the tx specs of that run."""
    jobs = []
    for row in rows:
        for k in range(1, runs + 1):
            doc, _ = paper_parts(row, VOCAB)
            cands = arm_cands("tx", doc, {}, llm_candidates(row, doc, calls, k, {"dropped": 0}))
            specs = postprocess(doc, cands, VOCAB, classify)["specs"]
            if not labelled_specs(specs):
                continue
            user = f'Paper: "{doc["meta"]["title"]}"\n\nPaper text:\n{paper_text(doc)}\n\n' + spec_lines(specs)
            jobs.append(((row["paper_id"], k), LABEL_SYSTEM.format(variants=variants_text(doc["designs"])), user,
                         label_schema(specs, doc["designs"])))
    def one(job):
        key, system, user, schema = job
        return key, llm.ask(LABEL_RUNG, system, user, schema, run=key[1],
                            log={"experiment": experiment, "arm": "txl_label", "paper": key[0]})
    with ThreadPoolExecutor(WORKERS) as pool:
        return dict(pool.map(one, jobs))


def relabel(doc, cands, vocab, specs, reply):
    """postprocess again with the L1 labels in place of the extraction labels (devices keep theirs)."""
    asked = spec_lines(specs)
    def classify_l1(specs2, doc):
        assert spec_lines(specs2) == asked, "the specs changed since the label prompt was made"
        ids = {id(s): sid for sid, s in labelled_specs(specs2)}
        base = classify(specs2, doc)
        return [dict(reply["labels"][ids[id(s)]]) if id(s) in ids else b for s, b in zip(specs2, base)]
    return postprocess(doc, cands, vocab, classify_l1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val", choices=["val", "eval"])
    ap.add_argument("--rungs", default=",".join(RUNGS))
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--papers", help="comma-separated paper ids (default: the whole split)")
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--experiment", help="output folder (default x8_blocks, or x8_blocks_eval)")
    ap.add_argument("--show", choices=["table", "text"], help="print the first prompt of that kind and stop")
    args = ap.parse_args()
    rows = [r for r in load_papers(split=args.split) if r["pdf_status"] == "present"
            and (not args.papers or r["paper_id"] in args.papers.split(","))]
    if args.show:
        for row in rows:
            for key, req in requests(row).items():
                if key[0] == args.show:
                    print(req["system"] + "\n\n=== USER ===\n" + req["user"])
                    return
    experiment = args.experiment or (EXPERIMENT if args.split == "val" else EXPERIMENT + "_eval")
    arms = {"l0_rules": rules_arm(experiment, rows)}
    for rung in args.rungs.split(","):
        arms.update(run_rung(experiment, rung, rows, args.runs, args.arms.split(",")))
    summarise(experiment, arms, "l0_rules", len(rows))
    lines = ["", "| Arm | LLM facts dropped (value not in the cited cell or sentence), per run |", "|---|---|"]
    lines += [f"| {name} | {', '.join(map(str, a['dropped']))} |" for name, a in arms.items() if "dropped" in a]
    with open(os.path.join(OUT_ROOT, experiment, "summary.md"), "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
