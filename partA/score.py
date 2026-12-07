"""The scorer: facts found in the pipeline output vs the hand-annotated ground truth (the answer key).

python -m partA.score --split val [--shallow]
python -m partA.score --paper 1408078

The rules are in docs/SCORING.md. In short:
- A fact is an objective, constraint or design variable with a value, or the simulation temperature.
  Its role is the list it sits in (objective, constraint, design_variable, test_condition).
- Identity: objective metric_id (normalize_name), constraint parameter looked up in
  metric_vocabulary.csv, design variable component_ref (or kind), "temperature".
- An output fact matches a ground-truth fact when value (SI, 6 significant digits), unit and identity
  are equal. Identity is not checked when the ground truth has none. Matching is one to one: most
  matches first, then fewest role differences, then fewest variant differences.
- invented: an output fact that S13 (build.validate) flags. Must be 0.
- Designs are paired first (pair_designs), so output variant labels become GT labels.

Two procedures, always both:
- full: every fact the ground truth has -> score.csv, errors.csv
- confident: only the keys whose ground truth is complete and checkable (objectives, process, feature size,
  design variables). Supply, load, source impedance and temperature are left out of both the output and the
  ground truth -> score_confident.csv, errors_confident.csv

python -m partA.score --split val --dir outputs/l1_opus      scores another output folder (results go there)

score.csv rows: group, measure, num, den, value; errors.csv: one row per fact.
"""
import argparse
import csv
import json
import os
import re
from collections import defaultdict
from itertools import permutations

from scipy.optimize import linear_sum_assignment

from partA.build import load_schema, validate
from partA.normalize import VOCAB_CSV, load_vocab
from partA.read import DATA_DIR, REPO, load_papers
from partA.run import read_with_tables

OUT_DIR = os.path.join(REPO, "outputs")
GT_DIR = os.path.join(DATA_DIR, "ground_truth")
ROLES = {"objectives": "objective", "constraints": "constraint", "design_variables": "design_variable"}
TEMPERATURE = "test_condition"
DIGITS = 6                       # values equal to 6 significant digits (float noise only)
FORBIDDEN = 1e9                  # cost of a pair that is not allowed
ROLE_COST = 1000                 # a role difference costs more than any number of variant differences
INVENTED_RAW = re.compile(r"^(\w+)\[(\d+)\]: raw .* not in any of its quotes$")
INVENTED_QUOTE = re.compile(r"^(\S+): (?:quote not found|no page)")   # "no page": the quote is on no page at all
WEAK_IDS = {"vdd", "load_capacitance", "load_resistance", "source_impedance", "temperature"}   # GT incomplete
CONFIDENT_CONSTRAINTS = {"process", "feature_size"}     # the only constraints every GT file has
PROCEDURES = {"full": "", "confident": "_confident"}    # procedure -> file suffix
ERROR_COLUMNS = ["paper", "label"] + [side + key for side in ("gt_", "out_")
                                      for key in ("role", "variant", "id", "raw", "value", "unit")]
TOPOLOGY_SKIP = {"value", "structures"}    # inside designs[].topology_ref: annotator descriptions, not scored
PAIR_FORBIDDEN = 1e6                       # design pairing: cost of a pair that is not allowed
NUMBER_RE = re.compile(r"[-−]?\d+(?:\.\d+)?")

# Same as metric_forms, normalize_name and their qualifier lists in the converter that built the
# ground-truth files from the annotation worksheets (not part of this repo), so GT constraint names
# get the same ids the converter gave them.
MINUS = str.maketrans({"−": "-", "‒": "-", "﹣": "-", "－": "-"})
METRIC_PREFIXES = r"(?:simulated|measured|reported|worst-case|average|best|mean|typical|maximum|minimum|max|min|" \
                  r"total|target|nominal|overall)\s+"
METRIC_SUFFIXES = r"\s+(?:(?:at|with|without|vs\.?|for|under|in)\s.*|lower bound|upper bound|bound|max|min|" \
                  r"magnitude|extrema|design objective|target|heavy load|light load|statistics)$"


def normalize_name(name):
    return re.sub(r"\s+", " ", (name or "").translate(MINUS).replace("–", "-").lower()).strip()


def metric_forms(name):
    """The name, then progressively shorter forms with instance qualifiers removed."""
    n = normalize_name(name)
    forms = [n]
    def add(x):
        x = x.strip(" ,;:")
        if x and x not in forms:
            forms.append(x)
    add(re.sub(r"\s*\([^)]*\)", "", forms[-1]))
    add(forms[-1].split(",")[0])
    for _ in range(3):
        add(re.sub(r"^" + METRIC_PREFIXES, "", forms[-1]))
        add(re.sub(METRIC_SUFFIXES, "", forms[-1]))
        add(re.sub(r"\s*[+-]$", "", forms[-1]))
    return forms


# ---------------------------------------------------------------- identities and values

def load_aliases():
    """{normalized alias or id: metric_id} from metric_vocabulary.csv (every row, like the converter)."""
    aliases = {}
    with open(VOCAB_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            aliases[row["metric_id"]] = row["metric_id"]
            for alias in row["aliases"].split(";"):
                aliases[normalize_name(alias)] = row["metric_id"]
    return aliases


def constraint_id(parameter, aliases):
    """Vocabulary id of a constraint parameter, or None. The pipeline already writes ids ("vdd")."""
    for form in metric_forms(parameter):
        if form in aliases:
            return aliases[form]
    return None


def component_id(item):
    ref = re.sub(r"\s", "", item.get("component_ref") or "").lower()
    return ref or item.get("kind")


def round_digits(x):
    return float(f"{x:.{DIGITS}g}")


def same_value(a, b):
    """Equal values: numbers to 6 digits, ranges both ends, {W, L} both, text ignoring case and spaces."""
    if isinstance(a, dict) or isinstance(b, dict):
        return isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys() and \
            all(same_value(a[k], b[k]) for k in a)
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and " ".join(a.lower().split()) == " ".join(b.lower().split())
    if a is None or b is None:
        return a is None and b is None
    return round_digits(a) == round_digits(b)


# ---------------------------------------------------------------- facts

def confident(fact):
    """True for a fact the confident procedure scores (§7)."""
    if fact["role"] == "constraint":
        return fact["id"] in CONFIDENT_CONSTRAINTS
    return fact["id"] not in WEAK_IDS


def facts(task, aliases, procedure="full"):
    """Flat list of facts {role, list, index, variant, id, value, unit, raw} of a prepared task (§3.1–3.2).
    procedure "confident" keeps only the facts confident() accepts."""
    out = []
    for key, role in ROLES.items():
        for index, item in enumerate(task.get(key, [])):
            if item.get("value") is None:
                continue
            if key == "objectives":
                fid = item.get("metric_id")
            elif key == "constraints":
                fid = constraint_id(item.get("parameter"), aliases)
            else:
                fid = component_id(item)
            out.append({"role": role, "list": key, "index": index, "variant": item.get("variant", "all"),
                        "id": fid, "value": item["value"], "unit": item.get("unit"), "raw": item.get("raw")})
    temperature = (task.get("simulation_conditions") or {}).get("temperature_C")
    if temperature is not None:
        out.append({"role": TEMPERATURE, "list": "simulation_conditions", "index": 0, "variant": "all",
                    "id": "temperature", "value": temperature, "unit": "°C", "raw": None})
    return [f for f in out if confident(f)] if procedure == "confident" else out


def invented_keys(out_task, problems):
    """{(list, index)} of output facts S13 flags: raw not in its quotes, or citing a quote not found."""
    bad_quotes, keys = set(), set()
    for p in problems:
        m = INVENTED_RAW.match(p)
        if m:
            keys.add((m.group(1), int(m.group(2))))
        m = INVENTED_QUOTE.match(p)
        if m:
            bad_quotes.add(m.group(1))
    for key in ROLES:
        for index, item in enumerate(out_task.get(key, [])):
            if bad_quotes & set(item.get("evidence_ids", [])):
                keys.add((key, index))
    if bad_quotes & set((out_task.get("simulation_conditions") or {}).get("evidence_ids", [])):
        keys.add(("simulation_conditions", 0))
    return keys


# ---------------------------------------------------------------- matching

def can_match(o, g):
    return same_value(o["value"], g["value"]) and o["unit"] == g["unit"] and (g["id"] is None or o["id"] == g["id"])


def variant_differs(o, g):
    return "all" not in (o["variant"], g["variant"]) and o["variant"] != g["variant"]


def match(out_facts, gt_facts):
    """One-to-one pairs (i_out, i_gt): most matches, then fewest role, then fewest variant differences."""
    if not out_facts or not gt_facts:
        return []
    costs = [[ROLE_COST * (o["role"] != g["role"]) + variant_differs(o, g) if can_match(o, g) else FORBIDDEN
              for g in gt_facts] for o in out_facts]
    rows, cols = linear_sum_assignment(costs)
    return [(r, c) for r, c in zip(rows, cols) if costs[r][c] < FORBIDDEN]


# ---------------------------------------------------------------- error table

def side(prefix, fact):
    if fact is None:
        return {}
    return {prefix + k: fact[k] for k in ("role", "variant", "id", "raw", "value", "unit")}


def error_rows(paper, out_facts, gt_facts, pairs, invented):
    """One row per GT fact, then one per unmatched output fact not already linked (§5)."""
    rows, used = [], {i for i, _ in pairs}
    by_gt = {j: i for i, j in pairs}
    for j, g in enumerate(gt_facts):
        o, label = None, "missed"
        if j in by_gt:
            o = out_facts[by_gt[j]]
            label = "correct" if o["role"] == g["role"] else "role_differs"
        elif g["id"] is not None:
            free = [i for i in range(len(out_facts)) if i not in used and out_facts[i]["id"] == g["id"]]
            same_unit = [i for i in free if out_facts[i]["unit"] == g["unit"]]
            if same_unit or free:
                label = "wrong_value" if same_unit else "wrong_unit"
                i = (same_unit or free)[0]
                used.add(i)
                o = out_facts[i]
        rows.append({"paper": paper, "label": label, **side("gt_", g), **side("out_", o)})
    for i, o in enumerate(out_facts):
        if i not in used:
            label = "invented" if (o["list"], o["index"]) in invented else "extra"
            rows.append({"paper": paper, "label": label, **side("out_", o)})
    return rows


# ---------------------------------------------------------------- one paper

def score_paper(out_task, gt_task, vocab, aliases, circuit_type, problems=(), paper="", procedure="full"):
    """({measure: [num, den]}, error rows) for one paper. problems: build.validate messages of out_task.
    procedure: "full" or "confident" (§7)."""
    invented = invented_keys(out_task or {}, problems)
    gt_task = prepare(gt_task, vocab, circuit_type)
    out_task = prepare(out_task or {}, vocab, circuit_type)
    mapping = pair_designs(out_task, gt_task) if out_task.get("designs") else {}
    for key in ROLES:
        out_task[key] = relabel(out_task.get(key, []), mapping)
    out_facts, gt_facts = facts(out_task, aliases, procedure), facts(gt_task, aliases, procedure)
    pairs = match(out_facts, gt_facts)
    same_role = sum(out_facts[i]["role"] == gt_facts[j]["role"] for i, j in pairs)
    # [num, den]; den None = a plain count
    counts = {"invented": [sum((o["list"], o["index"]) in invented for o in out_facts), None],
              "facts_gt": [len(gt_facts), None], "facts_out": [len(out_facts), None], "found": [len(pairs), None],
              "precision": [len(pairs), len(out_facts)], "recall": [len(pairs), len(gt_facts)],
              "role_agreement": [same_role, len(pairs)],
              "qualitative_gt": [sum(g.get("value") is None for g in gt_task.get("objectives", [])), None]}
    found_gt = {j for _, j in pairs}
    for role in sorted({g["role"] for g in gt_facts}):
        idx = [j for j, g in enumerate(gt_facts) if g["role"] == role]
        counts["recall:" + role] = [sum(j in found_gt for j in idx), len(idx)]
    found_out = {i for i, _ in pairs}
    for fid in sorted({f["id"] for f in out_facts + gt_facts if f["role"] in ("constraint", TEMPERATURE)}, key=str):
        gi = [j for j, g in enumerate(gt_facts) if g["id"] == fid]          # per constraint id and temperature
        oi = [i for i, o in enumerate(out_facts) if o["id"] == fid]
        counts[f"recall:{fid}"] = [sum(j in found_gt for j in gi), len(gi)]
        counts[f"precision:{fid}"] = [sum(i in found_out for i in oi), len(oi)]
    return counts, error_rows(paper, out_facts, gt_facts, pairs, invented)


# ---------------------------------------------------------------- command line

def summary_lines(group, counts):
    lines = []
    for measure, (num, den) in counts.items():
        value = num if den is None else (round(num / den, 3) if den else None)
        lines.append([group, measure, num, den, value])
        if measure == "recall":
            p = counts["precision"][0] / counts["precision"][1] if counts["precision"][1] else 0
            r = num / den if den else 0
            lines.append([group, "f1", None, None, round(2 * p * r / (p + r), 3) if p + r else 0.0])
    return lines


def score_tasks(runs, vocab, aliases, procedure="full"):
    """runs: [(papers.csv row, output task or None, build.validate problems)]. Returns (score.csv lines,
    errors.csv rows). The experiments call this too, so every arm is scored the same way."""
    sums = defaultdict(lambda: defaultdict(lambda: [0, 0]))      # group -> measure -> [num, den]
    errors = []
    for row, out_task, problems in runs:
        gt_task = load_json(os.path.join(GT_DIR, row["paper_id"] + ".json"))
        counts, rows = score_paper(out_task, gt_task, vocab, aliases, row["circuit_type"], problems,
                                   row["paper_id"], procedure)
        errors += rows
        for g in (row["paper_id"], "ALL"):
            for measure, (num, den) in counts.items():
                total = sums[g][measure]
                total[0] += num
                total[1] = None if den is None else total[1] + den
    lines = []
    for g in sorted(sums, key=lambda g: (g != "ALL", g)):
        lines += summary_lines(g, sums[g])
    return lines, errors


def write_results(folder, lines, errors, suffix=""):
    """score<suffix>.csv and errors<suffix>.csv in folder; prints the ALL rows and the label counts."""
    with open(os.path.join(folder, f"score{suffix}.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["group", "measure", "num", "den", "value"])
        writer.writerows(lines)
    with open(os.path.join(folder, f"errors{suffix}.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ERROR_COLUMNS)
        writer.writeheader()
        writer.writerows(errors)
    print(f"\n{'measure':28} {'num':>6} {'den':>6} {'value':>7}")
    for line in lines:
        if line[0] == "ALL":
            print(f"{line[1]:28} " + " ".join(f"{'' if v is None else v:>{w}}" for v, w in zip(line[2:], (6, 6, 7))))
    labels = defaultdict(int)
    for e in errors:
        labels[e["label"]] += 1
    print("\nerrors.csv labels: " + ", ".join(f"{k} {v}" for k, v in sorted(labels.items())))
    print(f"wrote {os.path.join(folder, f'score{suffix}.csv')} and errors{suffix}.csv")


# ---------------------------------------------------------------- design pairing
# Designs are paired before facts are matched, so an output "Design 1" can take the GT label "STD".

def round9(x):
    return float(f"{x:.9g}")


def pages_of(ids, task):
    """Sorted pages covered by the given evidence ids (the ids themselves are just labels)."""
    by_id = {e["id"]: e for e in task.get("evidence", [])}
    pages = set()
    for i in ids:
        if i in by_id:
            pages.update(by_id[i]["pages"] or [by_id[i]["page"]])
    return sorted(p for p in pages if p is not None)


def with_pages(node, task):
    """Copy of node with every evidence_ids list replaced by the pages it points to."""
    if isinstance(node, dict):
        return {k: pages_of(v, task) if k == "evidence_ids" else with_pages(v, task) for k, v in node.items()}
    if isinstance(node, list):
        return [with_pages(v, task) for v in node]
    return node


def shape(value):
    """number | range | wl | text | none: only values of the same shape can pair."""
    if value is None:
        return "none"
    if isinstance(value, dict):
        return "wl" if "W" in value else "range"
    return "text" if isinstance(value, str) else "number"


def value_diff(a, b):
    """Relative difference of two values of the same shape (0 = equal)."""
    if isinstance(a, dict):
        return sum(value_diff(a[k], b[k]) for k in a) / len(a)
    if isinstance(a, str):
        return 0.0 if a.strip().lower() == b.strip().lower() else PAIR_FORBIDDEN
    if a is None:
        return 0.0
    big = max(abs(a), abs(b))
    return abs(a - b) / big if big else 0.0


def condition_numbers(text):
    return {round9(float(n.replace("−", "-"))) for n in NUMBER_RE.findall(text or "")}


def jaccard(a, b):
    """Overlap of the numbers in two condition strings; 1 when both have none."""
    x, y = condition_numbers(a), condition_numbers(b)
    return len(x & y) / len(x | y) if x | y else 1.0


def pair_cost(section, o, g):
    """Cost of pairing output item o with ground-truth item g, or PAIR_FORBIDDEN."""
    if o["unit"] != g["unit"] or shape(o["value"]) != shape(g["value"]):
        return PAIR_FORBIDDEN
    if section == "design_variables":
        ref_o, ref_g = (re.sub(r"\s", "", x.get("component_ref") or "").lower() for x in (o, g))
        if ref_o and ref_g and ref_o != ref_g:
            return PAIR_FORBIDDEN
    cost = value_diff(o["value"], g["value"])
    if section == "objectives":
        cost += 0.1 * (1 - jaccard(o.get("conditions"), g.get("conditions")))
    return cost


def pair_group(section, outs, gts):
    """One-to-one pairs (i_out, i_gt) inside a group: most pairs first, then lowest total cost."""
    if not outs or not gts:
        return []
    costs = [[pair_cost(section, o, g) for g in gts] for o in outs]
    rows, cols = linear_sum_assignment(costs)
    return [(r, c) for r, c in zip(rows, cols) if costs[r][c] < PAIR_FORBIDDEN]


def group_key(section, item):
    if section == "objectives":
        return item["metric_id"]
    if section == "constraints":
        return item["unit"]
    return item["kind"]


def pair_items(section, out, gt):
    """Pairs (out item, gt item) for one section. Same-variant groups first; then items whose
    variant is "all" on either side may pair with leftovers of any variant (§3.3)."""
    pairs, used_o, used_g = [], set(), set()

    def run(match_variant):
        groups = defaultdict(lambda: ([], []))
        for i, o in enumerate(out):
            if i not in used_o:
                groups[(o["variant"] if match_variant else "", group_key(section, o))][0].append(i)
        for j, g in enumerate(gt):
            if j not in used_g:
                groups[(g["variant"] if match_variant else "", group_key(section, g))][1].append(j)
        for (variant, _), (oi, gj) in groups.items():
            if not match_variant:       # second pass: one side of each pair must be "all"
                oi_all = [i for i in oi if out[i]["variant"] == "all"]
                gj_all = [j for j in gj if gt[j]["variant"] == "all"]
                for a, b in ((oi_all, gj), (oi, gj_all)):
                    a = [i for i in a if i not in used_o]
                    b = [j for j in b if j not in used_g]
                    for r, c in pair_group(section, [out[i] for i in a], [gt[j] for j in b]):
                        pairs.append((out[a[r]], gt[b[c]]))
                        used_o.add(a[r])
                        used_g.add(b[c])
                continue
            for r, c in pair_group(section, [out[i] for i in oi], [gt[j] for j in gj]):
                pairs.append((out[oi[r]], gt[gj[c]]))
                used_o.add(oi[r])
                used_g.add(gj[c])

    run(match_variant=True)
    run(match_variant=False)
    return pairs


def pair_designs(out_task, gt_task):
    """{output variant: ground-truth variant} that pairs the most objectives (§3)."""
    out_v = [d["variant"] for d in out_task.get("designs", [])]
    gt_v = [d["variant"] for d in gt_task.get("designs", [])]
    if len(out_v) == 1 and len(gt_v) == 1:
        return {out_v[0]: gt_v[0]}
    best, best_score = {}, None
    slots = gt_v + [None] * len(out_v)          # None = this output design pairs with nothing
    for choice in sorted(set(permutations(slots, len(out_v))), key=str):
        mapping = {o: g for o, g in zip(out_v, choice) if g is not None}
        pairs = pair_items("objectives", relabel(out_task.get("objectives", []), mapping),
                           gt_task.get("objectives", []))
        # most pairs first, then most designs paired, then the closest values
        score = (len(pairs), len(mapping), -sum(pair_cost("objectives", o, g) for o, g in pairs))
        if best_score is None or score > best_score:
            best, best_score = mapping, score
    return best


def relabel(items, mapping):
    """Copy of items with output variants renamed to their paired ground-truth variant.
    Unpaired variants get a prefix so they can't match a ground-truth label by accident."""
    rename = lambda v: v if v == "all" else mapping.get(v, "unpaired:" + v)
    return [dict(i, variant=rename(i["variant"])) for i in items]


def prepare(task, vocab, circuit_type):
    """Evidence ids -> pages; pipeline metric_id normalized like the ground truth (§4.1)."""
    task = with_pages(task, task)
    for d in task.get("designs", []):        # topology description is annotator prose: not scored
        d["topology_ref"] = {k: v for k, v in (d.get("topology_ref") or {}).items() if k not in TOPOLOGY_SKIP}
    alias_to_id = {s: mid for s, kind, mid in vocab["synonyms"] if kind == "metric"}
    for o in task.get("objectives", []):
        mid = o["metric_id"]
        if mid is not None and mid not in vocab["metrics"]:
            mid = alias_to_id.get(mid.lower())
        o["metric_id"] = vocab["context"].get((mid, circuit_type), mid)
    return task


def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--split", choices=["val", "eval"])
    group.add_argument("--paper")
    ap.add_argument("--shallow", action="store_true", help="only the 5-paper quick set")
    ap.add_argument("--dir", default=OUT_DIR, help="folder of output tasks to score (default outputs/)")
    args = ap.parse_args()

    runs = []
    for row in load_papers(split=args.split, shallow=args.shallow, paper_id=args.paper):
        pid = row["paper_id"]
        if not os.path.exists(os.path.join(GT_DIR, pid + ".json")):
            print(f"{pid}: no ground truth, skipped")
            continue
        out_task, problems = load_json(os.path.join(args.dir, pid + ".json")), []
        if out_task is None:
            print(f"{pid}: no output (PDF {row['pdf_status']}), scored as empty")
        else:
            problems = validate(out_task, load_schema(), read_with_tables(row)[0])   # table quotes need the cells
        runs.append((row, out_task, problems))
    vocab, aliases = load_vocab(), load_aliases()
    for procedure, suffix in PROCEDURES.items():
        print(f"\n==== {procedure}")
        write_results(args.dir, *score_tasks(runs, vocab, aliases, procedure), suffix)


if __name__ == "__main__":
    main()
