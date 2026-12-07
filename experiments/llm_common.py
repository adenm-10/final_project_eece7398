"""Shared by the LLM experiments (llm_ladder.py, llm_blocks.py, weak_keys.py): prompts, the parallel runner, and the
summary over 3 runs.

Every LLM arm reuses the rules pipeline's steps (paper_parts) and the same postprocess() (S9 normalize, S10
merge + evidence, S11 label, design variables, S12 assemble, S13 validate), so arms differ only in what the LLM decides:
  label      X3 / X4 L1   the LLM labels the specs the rules found (role, origin, variant); C2 or C4 context
  add        X4 L2        the same, and it adds specs the rules missed, each with a verbatim quote
  pdf        X4 L4        the LLM reads the PDF and lists every spec and design variable itself
An arm is sent as 3 runs; each run is scored on its own (experiments/out/<x>/<arm>_r<k>/) and the summary gives
the mean and the range. A paper whose reply is still invalid after one retry gets no output (scored as empty);
nothing is filled in for it.
"""
import copy
import csv
import json
import os
import re
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MEASURES_NOTE, OUT_ROOT, run_arm, val_rows  # noqa: E402
from partA import llm, rules  # noqa: E402
from partA.build import table_text  # noqa: E402
from partA.extract import candidate, locator_of, scan_text, zone_of  # noqa: E402
from partA.normalize import VOCAB_CSV, load_vocab  # noqa: E402
from partA.read import DATA_DIR  # noqa: E402
from partA.run import postprocess, read_with_tables  # noqa: E402
from partA.tables import design_labels, device_candidates, select_tables, table_candidates  # noqa: E402

RUNS = 3                    # runs per arm (Claude models take no temperature: spread over runs instead)
WORKERS = 4                 # LLM calls in flight at once
ROLES = ["objective", "constraint", "test_condition", "discard"]
ORIGINS = ["measured", "simulated", "target_stated", None]
UNFOUND = ("no page", "quote not found")          # S13 problems of a quote that is not in the PDF text
NUMBER = re.compile(r"\d+(?:\.\d+)?")
SUMMARY_MEASURES = ["f1", "precision", "recall", "role_agreement", "invented", "f1_confident",
                    "precision_confident", "recall_confident"]
OTHER_IDS = {"process": ("technology", "technology"), "feature_size": ("technology", "feature_size"),
             "temperature": ("test_condition", "temperature")}   # id -> (candidate kind, metric) as S7 writes them
VOCAB = load_vocab()

# ---------------------------------------------------------------- prompts

TASK_TEXT = """You help turn a published circuit design paper into a design task: the circuit the paper proposes,
the performance it reaches (objectives) and the fixed conditions it is designed for (constraints)."""

ROLE_TEXT = """role
- objective: a performance figure of the circuit proposed in this paper (gain, bandwidth, noise, linearity,
  power consumption, area, ...), measured, simulated or a design target.
- constraint: a fixed design condition of the proposed circuit: supply voltage, process technology, feature
  size, load capacitance or resistance.
- test_condition: the temperature or process corner at which the paper's results were obtained.
- discard: anything else, for example a figure of prior work or of another design the paper only compares
  with (often in the introduction or in a comparison table), a value of one transistor or sub-block, a number
  from an equation or an example, or a value that is not a property of the proposed circuit.
origin (objectives only; null for every other role)
- measured, simulated, target_stated (a goal or specification the design had to meet), or null when the paper
  does not say.
variant: {variants}"""

LABEL_SYSTEM = TASK_TEXT + """
A rule-based extractor found the numbered specifications listed by the user. Label every one of them.

""" + ROLE_TEXT

ADD_SYSTEM = LABEL_SYSTEM + """

Then add the specifications the extractor missed: every objective, constraint and test temperature of the
proposed circuit that the paper states with a number (or, for the process, as text) and that is not in the list
already. Do not add sizes or values of individual components (transistors, resistors, capacitors, inductors).
For each added specification:
- metric: one id from the metric list in the user message.
- value_as_printed: the value exactly as printed, copied from the quote (e.g. "52.3 dB", "0.18-µm", "1.2").
- numbers: the number(s) in it as printed ("-97"); two numbers for a range; none for a process name.
- unit: the unit as printed ("MHz", "dBm", "µm"); "" if none.
- conditions: the conditions printed with it ("at 1 MHz"), else "".
- where: the section or table name exactly as written in a === header of the paper text ("Sec. III", "Abstract",
  "TABLE II").
- quote: for a value in the text, the sentence that holds it, copied character for character from the paper text
  above (keep its hyphens and odd characters); for a value in a table, "<column header> | <row label> | <cell>"
  copied from that table. value_as_printed must appear in the quote.
- role, origin, variant: as above."""

PDF_SYSTEM = TASK_TEXT + """
Read the whole paper with the Read tool (the PDF named in the user message), then list:
1. specs: every objective, constraint and test temperature of the proposed circuit that the paper states with a
   number (or, for the process, as text).
2. design_variables: every size or value of a component of the proposed circuit that the paper prints
   (transistor W/L, resistor, capacitor, inductor, bias current or voltage of a named element).

""" + ROLE_TEXT.replace("- discard: anything else", "- (leave out) anything else") + """

For each item:
- metric (specs only): one id from the metric list in the user message.
- component (design variables only): the component's name as printed ("M1", "Lg", "R3").
- value_as_printed: the value exactly as printed, copied from the quote.
- numbers: the number(s) in it as printed; two for a range, or W then L for a transistor size; none for a
  process name.
- unit: the unit as printed ("MHz", "dBm", "µm"); "" if none.
- conditions: the conditions printed with it ("at 1 MHz"), else "".
- where: where it is printed: "Abstract", "Sec. III" (the section number), or the table's label ("TABLE II").
- quote: the sentence or table row that holds it, copied character for character from the paper.
  value_as_printed must appear in the quote."""


def variants_text(designs):
    if designs == ["main"]:
        return 'always "main" (the paper proposes one design).'
    return (f'the design label ({", ".join(designs)}) when the value belongs to that design only, '
            '"all" when it holds for every design.')


def variants(designs):
    return ["main"] if designs == ["main"] else list(designs) + ["all"]


def value_text(spec):
    unit = spec.get("unit_raw") or ""
    return spec["raw"] if not unit or unit in spec["raw"] else f"{spec['raw']} {unit}"


def labelled_specs(specs):
    """[(id, spec)] of the specs the LLM labels: every spec except device sizes (those stay with the rule)."""
    out = [s for s in specs if s["kind"] != "device"]
    return [(f"s{k + 1}", s) for k, s in enumerate(out)]


def spec_lines(specs):
    lines = ["Specifications (id | metric | value | conditions | where | sentence, or for a table value "
             "'column | row | cell'):"]
    for sid, s in labelled_specs(specs):
        name = s["metric"] if s["name"] in (None, s["metric"]) else f"{s['metric']} ({s['name']})"
        lines.append(f'{sid} | {name} | {value_text(s)} | {s["conditions_raw"] or "-"} | {s["locator"]} | '
                     f'"{s["quote"]}"')
    return "\n".join(lines)


def paper_text(doc):
    """C4 / L2 context: the abstract, every S2 section, the tables (S8 cells) and the figure captions."""
    parts = ["=== Abstract ===", doc["abstract"]]
    for s in doc["sections"]:
        where = locator_of(s)
        parts += [f"=== {where}: {s['title']} ===" if where != s["title"] else f"=== {where} ===", s["text"]]
    for t in doc.get("tables", []):
        if not t.get("rows"):
            continue
        parts += [f"=== {t['label']} === {t['caption']}", "columns: " + " | ".join(t["header"])]
        parts += [" | ".join([r["label"]] + r["cells"]) for r in t["rows"]]
        parts += t.get("notes", [])
    parts += ["=== Figure captions ==="] + [f["caption"] for f in doc.get("figures", [])]
    return "\n".join(parts)


def metric_list(vocab):
    """The ids an added spec may use: those the pipeline extracts (metrics.yaml) plus process, feature size and
    temperature, with their CSV description and units."""
    keep = set(vocab["metrics"]) | set(vocab["constraints"]) | set(OTHER_IDS)
    lines = ["Metric list (id: description [units]):"]
    with open(VOCAB_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["metric_id"] in keep:
                lines.append(f"{row['metric_id']}: {row['description']} [{row['units'] or 'text'}]")
    lines.append("temperature: test temperature [°C]")
    return "\n".join(lines)


def metric_ids(vocab):
    return sorted(set(vocab["metrics"]) | set(vocab["constraints"]) | set(OTHER_IDS))


# ---------------------------------------------------------------- reply formats (JSON Schema)

def label_def(designs):
    return {"type": "object", "additionalProperties": False, "required": ["role", "origin", "variant"],
            "properties": {"role": {"enum": ROLES}, "origin": {"enum": ORIGINS}, "variant": {"enum": variants(designs)}}}


def item_def(designs, vocab, roles, component=False):
    """One added spec (or, with component=True, one design variable)."""
    props = {"value_as_printed": {"type": "string"}, "numbers": {"type": "array", "items": {"type": "string"},
                                                                 "maxItems": 2},
             "unit": {"type": "string"}, "conditions": {"type": "string"}, "where": {"type": "string"},
             "quote": {"type": "string"}, "variant": {"enum": variants(designs)}}
    if component:
        props["component"] = {"type": "string"}
    else:
        props.update(metric={"enum": metric_ids(vocab)}, role={"enum": roles}, origin={"enum": ORIGINS})
    return {"type": "object", "additionalProperties": False, "required": sorted(props), "properties": props}


def label_schema(specs, designs):
    ids = [sid for sid, _ in labelled_specs(specs)]
    return {"type": "object", "additionalProperties": False, "required": ["labels"],
            "$defs": {"label": label_def(designs)},
            "properties": {"labels": {"type": "object", "additionalProperties": False, "required": ids,
                                      "properties": {sid: {"$ref": "#/$defs/label"} for sid in ids}}}}


def add_schema(specs, designs, vocab):
    schema = label_schema(specs, designs)
    schema["required"] = ["labels", "added"]
    schema["$defs"]["added"] = item_def(designs, vocab, ROLES[:3])
    schema["properties"]["added"] = {"type": "array", "items": {"$ref": "#/$defs/added"}}
    return schema


def pdf_schema(designs, vocab):
    return {"type": "object", "additionalProperties": False, "required": ["specs", "design_variables"],
            "$defs": {"spec": item_def(designs, vocab, ROLES[:3]), "dv": item_def(designs, vocab, [], component=True)},
            "properties": {"specs": {"type": "array", "items": {"$ref": "#/$defs/spec"}},
                           "design_variables": {"type": "array", "items": {"$ref": "#/$defs/dv"}}}}


# ---------------------------------------------------------------- the rules pipeline, shared by every arm

PARTS, PARTS_LOCK = {}, threading.Lock()


def paper_parts(row, vocab):
    """(doc, S7 + S8 candidates) of the rules pipeline, the same steps as run.pipeline() before postprocess().
    Read once per paper; every call gets its own copy."""
    with PARTS_LOCK:
        if row["paper_id"] not in PARTS:
            doc, _ = read_with_tables(row)
            picks, doc["skipped_tables"] = select_tables(doc)
            doc["designs"] = design_labels(picks)
            cands = scan_text(doc, vocab) + table_candidates(doc["tables"], picks, vocab) + \
                device_candidates(doc["tables"])
            PARTS[row["paper_id"]] = (doc, cands)
        return copy.deepcopy(PARTS[row["paper_id"]])


def rules_result(row, vocab):
    doc, cands = paper_parts(row, vocab)
    return postprocess(doc, cands, vocab)


# ---------------------------------------------------------------- requests: (row, vocab) -> ask() arguments

def label_request(level):
    """X3: label the rules' specs. level "c2" (each spec with its sentence) or "c4" (+ the whole paper)."""
    def build(row, vocab):
        r = rules_result(row, vocab)
        doc = paper_parts(row, vocab)[0]
        head = f'Paper: "{doc["meta"]["title"]}"\n'
        if level == "c4":
            head += "\nPaper text:\n" + paper_text(doc) + "\n\n"
        return {"system": LABEL_SYSTEM.format(variants=variants_text(doc["designs"])),
                "user": head + spec_lines(r["specs"]), "schema": label_schema(r["specs"], doc["designs"])}
    return build


def add_request(row, vocab):
    """X4 L2: label the rules' specs and add missed ones, with the whole paper (S2 text + tables)."""
    r = rules_result(row, vocab)
    doc = paper_parts(row, vocab)[0]
    user = (f'Paper: "{doc["meta"]["title"]}"\n\nPaper text:\n{paper_text(doc)}\n\n{metric_list(vocab)}\n\n'
            + spec_lines(r["specs"]))
    return {"system": ADD_SYSTEM.format(variants=variants_text(doc["designs"])), "user": user,
            "schema": add_schema(r["specs"], doc["designs"], vocab)}


def pdf_request(row, vocab):
    """X4 L4: everything from the PDF (Claude Code's Read tool)."""
    doc = paper_parts(row, vocab)[0]
    name = llm.attach(os.path.join(DATA_DIR, row["pdf_file"]))
    designs = doc["designs"]
    user = (f"The paper is the PDF file {name}.\n"
            + (f"It reports these designs: {', '.join(designs)}.\n" if designs != ["main"] else "")
            + f"\n{metric_list(vocab)}")
    return {"system": PDF_SYSTEM.format(variants=variants_text(designs)), "user": user,
            "schema": pdf_schema(designs, vocab), "tools": "Read"}


# ---------------------------------------------------------------- replies -> tasks

def zone_for(where, doc):
    if where == "Abstract":
        return "abstract"
    section = next((s for s in doc["sections"] if locator_of(s) == where), None)
    if section:
        return zone_of(section["kind"])
    return "results" if any(t["label"] == where for t in doc.get("tables", [])) else "other"


def added_candidate(item, doc, label=None):
    """An LLM-listed spec or design variable as an S7 candidate. The label rides along in the candidate (S10's
    merge keeps a spec's best candidate as it is), so classify can read it back."""
    table = any(t["label"] == item["where"] and t.get("rows") for t in doc.get("tables", []))
    source = "table" if table and " | " in item["quote"] else "text"      # "<column> | <row> | <cell>" or "<row> | <cell>"
    design = item["variant"] if item["variant"] in doc["designs"] and doc["designs"] != ["main"] else ""
    if "component" in item:
        kind, metric = "device", item["component"]
    else:
        kind, metric = OTHER_IDS.get(item["metric"], ("metric", item["metric"]))
        if item["metric"] not in OTHER_IDS and item["metric"] in VOCAB["constraints"]:
            kind = "constraint"
    c = candidate(kind, metric, item.get("component") or item["metric"], item["value_as_printed"].strip(),
                  item["quote"], zone_for(item["where"], doc), item["where"], numbers=item["numbers"],
                  unit_raw=item["unit"], conditions_raw=item["conditions"], source=source, design=design,
                  operator="range" if len(item["numbers"]) == 2 and kind != "device" else "=", approximate=False,
                  tolerance_raw=None)
    if label:
        c["llm_label"] = label
    return c


def spec_key(s):
    """Identity of a merged spec across two postprocess() runs over (some of) the same candidates."""
    return (s["kind"], s["metric"], s["design"], s["conditions_raw"].lower().strip(), json.dumps(s["value"]),
            s["unit"], s["quote"], s["locator"])


def label_task(row, vocab, reply):
    """X3: the rules pipeline with the LLM's labels in place of rules.classify (device sizes keep theirs)."""
    asked = spec_lines(rules_result(row, vocab)["specs"])
    doc, cands = paper_parts(row, vocab)
    def classify(specs, doc):
        assert spec_lines(specs) == asked, "the specs changed since the prompt was made"
        ids = {id(s): sid for sid, s in labelled_specs(specs)}
        return [dict(reply["labels"][ids[id(s)]]) if id(s) in ids else
                {"role": "discard", "origin": None, "variant": rules.variant_of(s, doc)} for s in specs]
    return postprocess(doc, cands, vocab, classify)


def add_task(row, vocab, reply):
    """X4 L2: the rules' candidates plus the LLM's added ones; the LLM's labels for both."""
    first = rules_result(row, vocab)
    given = {}
    for sid, s in labelled_specs(first["specs"]):
        given.setdefault(spec_key(s), reply["labels"][sid])
    doc, cands = paper_parts(row, vocab)
    cands += [added_candidate(item, doc, {k: item[k] for k in ("role", "origin", "variant")})
              for item in reply["added"]]
    misses = []
    def classify(specs, doc):
        out = []
        for s in specs:
            label = s.get("llm_label") or given.get(spec_key(s))
            if s["kind"] == "device" or label is None:
                if label is None and s["kind"] != "device":
                    misses.append(s)              # a rules spec whose best candidate changed: rules label
                label = rules.classify([s], doc)[0] if s["kind"] != "device" else \
                    {"role": "discard", "origin": None, "variant": rules.variant_of(s, doc)}
            out.append(dict(label))
        return out
    r = postprocess(doc, cands, vocab, classify)
    r["unlabelled"] = len(misses)
    return r


def pdf_task(row, vocab, reply):
    """X4 L4: only the LLM's items, through the same S9, S10, design-variable rule and S13."""
    doc, _ = paper_parts(row, vocab)
    cands = [added_candidate(item, doc, {k: item[k] for k in ("role", "origin", "variant")})
             for item in reply["specs"]]
    cands += [added_candidate(item, doc) for item in reply["design_variables"]]
    def classify(specs, doc):
        return [dict(s["llm_label"]) if s.get("llm_label") else
                {"role": "discard", "origin": None, "variant": rules.variant_of(s, doc)} for s in specs]
    return postprocess(doc, cands, vocab, classify)


def values_not_in_text(task, doc):
    """Output facts with a printed number that appears nowhere in our PDF text or table OCR. A weaker check than
    S13's quote check, for L4: its quotes are copied from the PDF as printed, so they often miss our text layer
    (lost glyphs, line-break hyphens, table cells read column by column) while the value itself is there."""
    text = re.sub(r"\s+", "", " ".join(doc["pages"] + doc["body_pages"])) + \
        "".join(table_text(t) for t in doc.get("tables", []) if t.get("rows"))
    items = [x for key in ("objectives", "constraints", "design_variables") for x in task[key]
             if x.get("value") is not None and NUMBER.search(x.get("raw") or "")]
    return sum(any(n not in text for n in NUMBER.findall(x["raw"])) for x in items)


# ---------------------------------------------------------------- running and summarising

def send_all(experiment, arm, rung, build, rows, runs):
    """Every (paper, run) request, WORKERS at a time. Returns {(paper_id, run): ask() result}."""
    vocab = VOCAB
    requests = {(row["paper_id"], k): build(row, vocab) for row in rows for k in range(1, runs + 1)}
    done = {}
    def one(key):
        req = requests[key]
        r = llm.ask(rung, req["system"], req["user"], req["schema"], run=key[1], tools=req.get("tools", ""),
                    log={"experiment": experiment, "arm": arm, "paper": key[0]})
        mark = "cached" if r["cached"] else f"{r['seconds']:.0f} s"
        print(f"  {arm} {key[0]} run {key[1]}: {'ok' if r['ok'] else 'FAILED ' + str(r['error'])[:120]} ({mark})",
              flush=True)
        return key, r
    workers = 1 if llm.MODELS[rung][0] == "ollama" else WORKERS     # the laptop GPU holds one Qwen call at a time
    with ThreadPoolExecutor(workers) as pool:
        for key, r in pool.map(one, list(requests)):
            done[key] = r
    return done


def run_llm_arm(experiment, arm, rung, build, to_task, rows=None, runs=RUNS):
    """Send, then score each run as arm '<arm>_r<k>'. Returns {"runs": [run_arm results], "calls": [ask results],
    "unfound": [quotes not found per run], "absent": [values not in our text per run], "unlabelled": [...]}."""
    rows = rows or val_rows()
    calls = send_all(experiment, arm, rung, build, rows, runs)
    out = {"runs": [], "calls": list(calls.values()), "unfound": [], "absent": [], "unlabelled": []}
    for k in range(1, runs + 1):
        unfound, absent, unlabelled = [0], [0], [0]
        def make(row, vocab, k=k):
            r = calls[(row["paper_id"], k)]
            if not r["ok"]:
                return None, []                     # no output for this paper: scored as empty
            result = to_task(row, vocab, r["reply"])
            unfound[0] += sum(any(u in p for u in UNFOUND) for p in result["problems"])
            absent[0] += values_not_in_text(result["task"], paper_parts(row, vocab)[0])
            unlabelled[0] += result.get("unlabelled", 0)
            return result["task"], result["problems"]
        results, _ = run_arm(experiment, f"{arm}_r{k}", make, rows)
        out["runs"].append(results)
        out["unfound"].append(unfound[0])
        out["absent"].append(absent[0])
        out["unlabelled"].append(unlabelled[0])
    return out


def spread(values):
    values = [v for v in values if v is not None]
    if not values:
        return ""
    mean = statistics.mean(values)
    return f"{mean:.3f}" if len(values) == 1 else f"{mean:.3f} ({min(values):.3f}–{max(values):.3f})"


def call_stats(calls, n_papers, runs):
    ok = [c for c in calls if c["ok"]]
    cost = [c["cost_usd"] for c in calls if c["cost_usd"] is not None]
    return {"failed": len(calls) - len(ok),
            "cost_per_paper": sum(cost) / (n_papers * runs) if cost else None,
            "seconds_per_call": statistics.mean(c["seconds"] for c in calls) if calls else None,
            "in_tokens": statistics.mean(c["input_tokens"] for c in calls) if calls else None,
            "out_tokens": statistics.mean(c["output_tokens"] for c in calls) if calls else None}


def summarise(experiment, arms, baseline, n_papers):
    """arms: {name: {"results": [one per run], "calls": [...], "rung", "unfound", "unlabelled"}}; the
    baseline has one run and no calls. Writes experiments/out/<experiment>/summary.md and summary.csv."""
    md = [MEASURES_NOTE, "", "| Arm | model | runs | " + " | ".join(SUMMARY_MEASURES) + " | failed calls | quotes not found | "
          "values not in our text | cost $/paper (list) | s/call | tokens in / out |",
          "|---" * (len(SUMMARY_MEASURES) + 9) + "|"]
    rows_csv = []
    for name, a in arms.items():
        cells = []
        for m in SUMMARY_MEASURES:
            values = [r[("ALL", m)][2] for r in a["results"]]
            cells.append(spread(values))
            rows_csv += [[name, a.get("rung", ""), k + 1, m, v] for k, v in enumerate(values)]
        s = call_stats(a["calls"], n_papers, len(a["results"])) if a.get("calls") else None
        if s:
            cost = "" if s["cost_per_paper"] is None else f"{s['cost_per_paper']:.4f}"
            cells += [str(s["failed"]), spread(a.get("unfound", [])), spread(a.get("absent", [])), cost,
                      f"{s['seconds_per_call']:.0f}",
                      f"{s['in_tokens']:.0f} / {s['out_tokens']:.0f}"]
        else:
            cells += ["", spread(a.get("unfound", [])), spread(a.get("absent", [])), "", "", ""]
        md.append(f"| {name} | {a.get('rung', 'rules')} | {len(a['results'])} | " + " | ".join(cells) + " |")
    papers = sorted({g for a in arms.values() for g, _ in a["results"][0] if g != "ALL"})
    mean_f1 = {name: {p: statistics.mean(r[(p, "f1")][2] for r in a["results"]) for p in papers}
               for name, a in arms.items()}
    md += ["", "| Paper (F1, mean over runs) | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    md += [f"| {p} | " + " | ".join(f"{mean_f1[a][p]:.3f}" for a in arms) + " |" for p in papers]
    md += ["", f"| Against {baseline} (paper mean F1) | wins | losses | ties |", "|---|---|---|---|"]
    for name in arms:
        if name != baseline:
            d = [mean_f1[name][p] - mean_f1[baseline][p] for p in papers]
            md.append(f"| {name} | {sum(x > 1e-9 for x in d)} | {sum(x < -1e-9 for x in d)} | "
                      f"{sum(abs(x) <= 1e-9 for x in d)} |")
    text = "\n".join(md)
    folder = os.path.join(OUT_ROOT, experiment)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "summary.md"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    with open(os.path.join(folder, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["arm", "rung", "run", "measure", "value"])
        writer.writerows(rows_csv)
    print("\n" + text)
    return text


def rules_arm(experiment, rows=None):
    """The rules pipeline (L0), scored once: the baseline of every LLM experiment."""
    counts = {"unfound": 0, "absent": 0}
    def make(row, vocab):
        r = rules_result(row, vocab)
        counts["unfound"] += sum(any(u in p for u in UNFOUND) for p in r["problems"])
        counts["absent"] += values_not_in_text(r["task"], paper_parts(row, vocab)[0])
        return r["task"], r["problems"]
    results, _ = run_arm(experiment, "rules", make, rows)
    return {"results": [results], "rung": "rules", "unfound": [counts["unfound"]], "absent": [counts["absent"]]}
