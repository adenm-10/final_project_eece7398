"""Make every presentation figure from the experiment results.

python outputs/figures/figures.py                                   all figures -> outputs/figures/*.png
python outputs/figures/figures.py results_tuning_all_arms           only the figures named

Inputs: experiments/out/<experiment>/summary.csv, summary.md (costs), compare.csv (X1, X2), the per-arm folders
(errors.csv), and outputs/figures/data/facts_<split>.csv (written by failures.py).

Scores: precision = share of the output facts that match the answer key; recall = share of the answer-key facts
found; F1 = their harmonic mean (0 to 1, higher is better).

Figures (one takeaway each; the title says it), named by group:
  pipeline_overview, pipeline_rules_vs_llm, pipeline_one_fact         how the pipeline works
  results_tuning_all_arms, results_llm_labels, results_llm_reads_blocks, results_test_papers,
  results_rule_ablation                                                how well each setup scores
  failures_where_lost, failures_by_cause, failures_recall_by_fact_type, failures_llm_recovery
                                                                       where and why facts are missed
"""
import csv
import os
import sys
from collections import Counter, defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
EXP = os.path.join(REPO, "experiments", "out")
DATA = os.path.join(HERE, "data")

# ---------------------------------------------------------------- style
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e7e7e7", "#ffffff"
RULES = "#8c8c8c"                       # rules / no LLM: neutral grey
LLM = "#6a4ce2"                         # "the LLM does this" in the diagrams
LLM_LIGHT = "#c9c0f6"
MODEL = {"rules": RULES, "haiku": "#257de0", "opus": "#f47230", "sonnet": "#00b894", "qwen": "#f2a600"}
MARKER = {"rules": "s", "haiku": "o", "opus": "D", "sonnet": "^", "qwen": "v"}
MODEL_NAME = {"rules": "Rules", "haiku": "Haiku", "opus": "Opus", "sonnet": "Sonnet", "qwen": "Qwen3-4B"}
CRITICAL = "#dc3c3d"                    # status colour: invented values only
SIZE = (11, 6.2)                        # 16:9 slide figure, inches

plt.rcParams.update({
    "font.family": ["Noto Sans", "DejaVu Sans"], "font.size": 11, "text.color": INK,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "axes.linewidth": 1, "axes.spines.top": False,
    "axes.spines.right": False, "xtick.color": INK2, "ytick.color": INK2, "xtick.major.size": 0,
    "ytick.major.size": 0, "axes.grid": False, "grid.color": GRID, "grid.linewidth": 1,
    "legend.frameon": False, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.dpi": 200,
})

# ---------------------------------------------------------------- data
def summary(experiment):
    """arm -> measure -> [value per run] from experiments/out/<experiment>/summary.csv (None if missing)."""
    path = os.path.join(EXP, experiment, "summary.csv")
    if not os.path.exists(path):
        return None
    out = defaultdict(lambda: defaultdict(list))
    for r in csv.DictReader(open(path, encoding="utf-8")):
        out[r["arm"]][r["measure"]].append(float(r["value"]))
    return out


def compare(experiment):
    """arm -> measure -> value from the X1/X2 compare.csv (the ALL rows)."""
    out = defaultdict(dict)
    for r in csv.DictReader(open(os.path.join(EXP, experiment, "compare.csv"), encoding="utf-8")):
        if r["group"] == "ALL" and r["value"]:
            out[r["arm"]][r["measure"]] = float(r["value"])
    return out


def costs(experiment):
    """arm -> list-price $/paper, from the first table of summary.md."""
    lines = [l for l in open(os.path.join(EXP, experiment, "summary.md"), encoding="utf-8") if l.startswith("|")]
    header = [c.strip() for c in lines[0].strip("|\n").split("|")]
    col = header.index("cost $/paper (list)")
    out = {}
    for line in lines[2:]:
        cells = [c.strip() for c in line.strip("|\n").split("|")]
        if len(cells) != len(header):
            break
        out[cells[0]] = float(cells[col]) if cells[col] else 0.0
    return out


def mean(values):
    return sum(values) / len(values)


def facts(split):
    return list(csv.DictReader(open(os.path.join(DATA, f"facts_{split}.csv"), encoding="utf-8")))


# ---------------------------------------------------------------- helpers
def new(title, subtitle, size=SIZE):
    fig, ax = plt.subplots(figsize=size)
    head(fig, title, subtitle)
    return fig, ax


def head(fig, title, subtitle):
    fig.text(0.03, 0.965, title, fontsize=17, fontweight="bold", va="top")
    fig.text(0.03, 0.895, subtitle, fontsize=11.5, color=INK2, va="top")


def save(fig, name, top=0.82, bottom=0.12, left=0.08, right=0.97):
    fig.subplots_adjust(top=top, bottom=bottom, left=left, right=right)
    path = os.path.join(HERE, name + ".png")
    fig.savefig(path)
    plt.close(fig)
    print("wrote", os.path.relpath(path, REPO))


def box(ax, x, y, w, h, text, fc, ec=None, color=INK, size=12, weight="normal", family=None, ha="center"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12", fc=fc,
                                ec=ec or fc, lw=1.2))
    tx = x + w / 2 if ha == "center" else x + 0.15
    ax.text(tx, y + h / 2, text, ha=ha, va="center", fontsize=size, color=color, fontweight=weight,
            family=family, linespacing=1.35)


def arrow(ax, x0, y0, x1, y1, color=INK2, style="-|>", lw=1.6, ls="-", rad=0.0):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle=style, mutation_scale=14, color=color,
                                 lw=lw, linestyle=ls, connectionstyle=f"arc3,rad={rad}"))


def hbar(ax, y, left, width, color, height=0.55, **kw):
    """A bar with a 2px surface gap around it (the gap between neighbouring fills)."""
    ax.barh(y, width, left=left, height=height, color=color, edgecolor=SURFACE, linewidth=2, **kw)


# ---------------------------------------------------------------- pipeline figures
STAGES = [("Read", "S1 S2 S4 S5", "PyMuPDF text\nglyph repair\nRoCktNet metadata", "pages, sections"),
          ("Find", "S3 S6 S8", "TABLE-caption rules\nPaddleOCR cells\n\"this work\" picks", "tables as cells"),
          ("Extract", "S7", "regex keyword scan\ntable + device rules", "candidate facts"),
          ("Normalize", "S9 S10", "SI units (mA → A)\nmetric vocabulary\nmerge duplicates", "value + unit + id"),
          ("Assemble\n& check", "S11 S12 S13", "role rules\nmissing info\nJSON Schema + grounding", "design task")]


def pipeline_overview():
    fig, ax = plt.subplots(figsize=SIZE)
    head(fig, "From a paper PDF to a checked design task, in five stages",
         "Every stage is plain code; the LLM can be given one job (violet) instead of the whole paper")
    ax.set_xlim(0, 24.6)
    ax.set_ylim(0, 10)
    ax.axis("off")
    box(ax, 0.2, 4.6, 2.0, 1.8, "Paper\nPDF", "#f4f4f4", GRID, size=12, weight="bold")
    x, w = 2.9, 3.1
    for i, (name, steps, tools, out) in enumerate(STAGES):
        bx = x + i * (w + 0.6)
        ax.text(bx + w / 2, 6.75, steps, ha="center", fontsize=9, color=INK2)
        box(ax, bx, 4.6, w, 1.8, name, "#eef0f3", "#c9ced6", size=13, weight="bold")
        ax.text(bx + w / 2, 4.25, tools, ha="center", va="top", fontsize=9.5, color=INK2, linespacing=1.35)
        ax.text(bx + w / 2, 2.35, "→ " + out, ha="center", va="top", fontsize=9.5, color=INK, style="italic")
        arrow(ax, bx - 0.55, 5.5, bx - 0.02, 5.5)
    end = x + 5 * (w + 0.6)
    arrow(ax, end - 0.55, 5.5, end - 0.02, 5.5)
    box(ax, end, 4.6, 1.6, 1.8, "JSON\ntask", "#f4f4f4", GRID, size=12, weight="bold")
    # where the LLM can come in
    centre = [x + i * (w + 0.6) + w / 2 for i in range(5)]
    for cx, label in [(centre[1], "X8: LLM reads\nthe table cells"), (centre[2], "L2: LLM adds facts\nX8: LLM reads sentences"),
                      (centre[4], "L1: LLM labels\neach fact's role")]:
        box(ax, cx - 1.8, 0.2, 3.6, 1.25, label, LLM_LIGHT, LLM, size=9)
        arrow(ax, cx, 1.48, cx, 1.9, color=LLM)
    ax.annotate("", xy=(end + 0.8, 6.5), xytext=(1.2, 6.5),
                arrowprops=dict(arrowstyle="-|>", color=LLM, lw=1.4, ls="--", connectionstyle="arc3,rad=-0.2"))
    ax.text(12.3, 9.2, "L4: the LLM reads the whole PDF itself (no structure)", ha="center", fontsize=10,
            color=LLM)
    save(fig, "pipeline_overview", top=0.86, bottom=0.02, left=0.02, right=0.98)


def pipeline_rules_vs_llm():
    rows = [("Rules only", "L0", "", ["r", "r", "r", "r", "r"]),
            ("LLM labels the facts", "L1", "", ["r", "r", "r", "r", "L"]),
            ("LLM labels + adds facts", "L2", "", ["r", "r", "b", "r", "L"]),
            ("LLM reads the PDF", "L4", "", ["L", "L", "L", "r", "L"]),
            ("LLM reads tables", "X8 t", "", ["r", "L", "b", "r", "r"]),
            ("LLM reads sentences", "X8 x", "", ["r", "r", "b", "r", "r"]),
            ("LLM reads both", "X8 tx", "", ["r", "L", "L", "r", "r"]),
            ("Both, then LLM labels", "X8 txl", "", ["r", "L", "L", "r", "L"])]
    fig, ax = plt.subplots(figsize=SIZE)
    head(fig, "What each configuration hands to the LLM",
         "Rows are the experiment arms; a violet cell means the LLM does that stage's job")
    ax.set_xlim(-3.6, 5.1)
    ax.set_ylim(len(rows) + 0.3, -1.3)
    ax.axis("off")
    for j, (name, *_rest) in enumerate(STAGES):
        ax.text(j + 0.5, -0.3, name, ha="center", va="bottom", fontsize=11, fontweight="bold")
    fill = {"r": ("#f1f1f1", INK2, "rules"), "L": (LLM, SURFACE, "LLM"), "b": (LLM_LIGHT, INK, "rules + LLM")}
    for i, (name, code, _, cells) in enumerate(rows):
        ax.text(-3.5, i + 0.5, name, va="center", fontsize=11)
        ax.text(-0.15, i + 0.5, code, va="center", ha="right", fontsize=10, color=INK2)
        for j, c in enumerate(cells):
            fc, tc, label = fill[c]
            ax.add_patch(FancyBboxPatch((j + 0.05, i + 0.08), 0.9, 0.84, boxstyle="round,pad=0,rounding_size=0.08",
                                        fc=fc, ec=SURFACE, lw=2))
            ax.text(j + 0.5, i + 0.5, label, ha="center", va="center", fontsize=9, color=tc)
    ax.text(-3.5, len(rows) + 0.1, "Normalize stays code in every arm: units and metric names are never left to "
            "the LLM.", fontsize=9.5, color=INK2, va="top")
    save(fig, "pipeline_rules_vs_llm", top=0.86, bottom=0.03, left=0.02, right=0.98)


def table_crop(paper_id, label, pad=4):
    """The table region as an image array, rendered from the PDF (the region S3 found, from the OCR cache)."""
    import json
    import numpy as np
    import pymupdf
    region = json.load(open(os.path.join(REPO, "datasets", "part_a", "table_ocr", f"{paper_id}__{label.replace(' ', '_')}.json")))
    x0, y0, x1, y1 = region["bbox"]
    with pymupdf.open(os.path.join(REPO, "datasets", "part_a", "pdfs", paper_id + ".pdf")) as pdf:
        pix = pdf[region["page"]].get_pixmap(clip=pymupdf.Rect(x0 - pad, y0 - pad, x1 + pad, y1 + pad), dpi=220)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)


def pipeline_one_fact():
    fig = plt.figure(figsize=SIZE)
    head(fig, "One fact's journey: a table cell becomes a checked spec",
         "Paper 1015682 (7-GHz CMOS LNA), IIP3 from TABLE I; real pipeline output")
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.8])
    ax.set_xlim(0, 24)
    ax.set_ylim(0, 10)
    ax.axis("off")
    cards = [(0.3, 6.6, "In the paper"), (7.6, 4.6, "Found and read"), (12.9, 4.6, "Normalized"),
             (18.2, 5.6, "In the design task")]
    for i, (x, w, title) in enumerate(cards):
        ax.text(x, 8.9, f"{i + 1}  {title}", fontsize=12.5, fontweight="bold")
        if i:
            arrow(ax, cards[i - 1][0] + cards[i - 1][1] + 0.1, 5.6, x - 0.1, 5.6)
    try:                                                    # card 1: the real table crop
        img = table_crop("1015682", "TABLE I")
        inset = fig.add_axes([0.02 + 0.96 * 0.3 / 24, 0.02 + 0.8 * 3.2 / 10, 0.96 * 6.6 / 24, 0.8 * 5.2 / 10])
        inset.imshow(img, aspect="equal")
        inset.set_xticks([])
        inset.set_yticks([])
        for side in inset.spines.values():
            side.set_visible(True)
            side.set_color(GRID)
        ax.text(0.3, 2.7, "TABLE I, page 4 of the PDF", fontsize=9.5, color=INK2)
    except (OSError, IndexError, KeyError):                 # no PDF: a text stand-in
        box(ax, 0.3, 3.2, 6.6, 5.2, "TABLE I · page 4\n\nIIP3 [dBm]  |  +8.4", "#f6f7f9", GRID)
    box(ax, 7.6, 3.2, 4.6, 5.2, "caption \"TABLE I\" →\ntable region\n\nPaddleOCR cell:\n\"+8.4\"\n\nrow name:\n\"IIP3[dBm]\"",
        "#f6f7f9", GRID, size=10.5)
    box(ax, 12.9, 3.2, 4.6, 5.2, "name → metric id\niip3\n\nunit\ndBm\n\nvalue\n8.4", "#f6f7f9", GRID, size=10.5)
    box(ax, 18.2, 3.2, 5.6, 5.2, '{"metric_id": "iip3",\n "operator": "=",\n "value": 8.4,\n "unit": "dBm",\n'
        ' "origin": "measured",\n "evidence": {\n   "page": 4,\n   "locator": "TABLE I",\n'
        '   "quote": "IIP3[dBm] | +8.4"}}', "#eef0f3", "#c9ced6", size=8.8, family="monospace", ha="left")
    ax.text(0.3, 1.5, "Units become SI (6.9 mA → 0.0069 A). The grounding check finds the quote on that page and the "
            "number in the quote,", fontsize=10.5, color=INK2)
    ax.text(0.3, 0.8, "so every value in the output can be traced back to the paper.", fontsize=10.5, color=INK2)
    path = os.path.join(HERE, "pipeline_one_fact.png")
    fig.savefig(path)
    plt.close(fig)
    print("wrote", os.path.relpath(path, REPO))


# ---------------------------------------------------------------- results figures
# Plain bar charts on a 0-1 axis. results_tuning_all_arms puts one F1 bar per arm of every experiment side by side;
# the other three each zoom in on 2-4 arms and show precision, recall and F1 for each.
ARM_COLORS = [RULES, "#257de0", "#f47230", "#00b894"]    # fixed order: the baseline first, then the arms it is compared with
METRICS = [("precision", "Precision\nshare of output that is right"), ("recall", "Recall\nshare of answer key found"),
           ("f1", "F1\nharmonic mean of the two")]


def scores(experiment, arm):
    """(precision, recall, f1) of one arm, mean over its runs."""
    s = summary(experiment)[arm]
    return {m: mean(s[m]) for m in ("precision", "recall", "f1")}


def x1_scores(arm, experiment="x1_structure"):
    c = compare(experiment)[arm]
    return {m: c[m] for m in ("precision", "recall", "f1")}


def results_tuning_all_arms():
    groups = [
        ("Rules only: how the paper is read", [
            ("Plain text", x1_scores("plain")["f1"], RULES, "55 invented values per run"),
            ("+ page order, glyph repair", x1_scores("pages")["f1"], RULES, ""),
            ("+ sections", x1_scores("sections")["f1"], RULES, ""),
            ("+ tables (PaddleOCR) = rules pipeline", x1_scores("paddle", "x2_tables")["f1"], RULES, "")]),
        ("Rules + LLM labels the facts the rules found", [
            ("Haiku", scores("x5_models", "l1_haiku")["f1"], LLM, ""),
            ("Opus", scores("x5_models", "l1_opus")["f1"], LLM, ""),
            ("Sonnet, also adds facts (L2)", scores("x4_integration", "l2_sonnet")["f1"], LLM, "")]),
        ("Rules + LLM reads one kind of block (X8, Opus)", [
            ("LLM reads the tables", scores("x8_blocks", "t_opus")["f1"], LLM, ""),
            ("LLM reads the sentences", scores("x8_blocks", "x_opus")["f1"], LLM, ""),
            ("LLM reads both", scores("x8_blocks", "tx_opus")["f1"], LLM, "")]),
        ("LLM alone", [
            ("Sonnet reads the whole PDF (L4)", scores("x4_integration", "l4_sonnet")["f1"], LLM,
             "129 invented values per run")]),
    ]
    rows = []                                   # (label, f1, colour, note) or a group title
    for title, arms in groups:
        rows += [title] + arms
    fig, ax = new("Structure makes the big difference; the LLM arms are all close to the rules",
                  "F1 (harmonic mean of precision and recall; 0–1, higher is better) on the 10 tuning papers, one bar per arm "
                  "(LLM arms: mean of 3 runs)", size=(11, 7.4))
    ticks, labels = [], []
    for y, row in enumerate(rows):
        if isinstance(row, str):
            ax.text(-0.005, y + 0.15, row, transform=ax.get_yaxis_transform(), ha="right", va="center",
                    fontsize=10.5, fontweight="bold")
            continue
        name, value, color, note = row
        ax.barh(y, value, height=0.62, color=color, edgecolor=SURFACE, linewidth=2)
        ax.text(value + 0.01, y, f"{value:.2f}", va="center", fontsize=10)
        if note:
            ax.text(value + 0.06, y, "▲ " + note, va="center", fontsize=9.5, color=CRITICAL)
        ticks.append(y)
        labels.append(name)
    rules = x1_scores("paddle", "x2_tables")["f1"]
    ax.axvline(rules, color=INK2, lw=1, ls="--")
    ax.text(rules, -0.6, f"rules pipeline {rules:.2f}", fontsize=9, color=INK2, ha="center", va="bottom")
    ax.set_yticks(ticks, labels, fontsize=10)
    ax.set_ylim(len(rows) - 0.4, -1.0)
    ax.set_xlim(0, 1)
    ax.set_xlabel("F1 (0–1, higher is better)")
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    fig.legend([plt.Rectangle((0, 0), 1, 1, color=RULES), plt.Rectangle((0, 0), 1, 1, color=LLM)],
               ["rules only", "uses an LLM"], loc="upper left", bbox_to_anchor=(0.02, 0.86), ncol=2, fontsize=10)
    save(fig, "results_tuning_all_arms", top=0.84, bottom=0.08, left=0.33)


def metric_bars(name, title, subtitle, arms, note=""):
    """Grouped bars: precision, recall, F1 for 2-4 arms. arms = [(label, scores)]."""
    fig, ax = new(title, subtitle, size=(11, 6.2))
    w = 0.8 / len(arms)
    base = arms[0][1]
    for j, (label, s) in enumerate(arms):
        color = ARM_COLORS[j]
        for i, (m, _) in enumerate(METRICS):
            x = i + (j - (len(arms) - 1) / 2) * w
            ax.bar(x, s[m], width=w * 0.92, color=color, edgecolor=SURFACE, linewidth=2, label=label if i == 0 else None)
            ax.text(x, s[m] + 0.015, f"{s[m]:.2f}", ha="center", fontsize=11, fontweight="bold")
            if j:
                d = s[m] - base[m]
                ax.text(x, s[m] + 0.065, f"{d:+.2f}", ha="center", fontsize=9.5,
                        color=INK2)
    ax.set_xticks(range(len(METRICS)), [l for _, l in METRICS], fontsize=11)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score (0–1)")
    ax.yaxis.grid(True)
    ax.set_axisbelow(True)
    fig.legend(loc="upper left", bbox_to_anchor=(0.08, 0.86), ncol=len(arms), fontsize=10.5)
    if note:
        fig.text(0.08, 0.025, note, fontsize=9.5, color=INK2)
    save(fig, name, top=0.78, bottom=0.14)


def results_llm_labels():
    metric_bars("results_llm_labels",
                "An LLM labeller cleans the output but cannot add what the rules missed",
                "10 tuning papers. The LLM gets the facts the rules found and labels each one (L1). "
                "Grey numbers: change vs rules.",
                [("Rules", scores("x5_models", "l0_rules")),
                 ("+ Haiku labels", scores("x5_models", "l1_haiku")),
                 ("+ Opus labels", scores("x5_models", "l1_opus"))],
                note="Recall barely moves: the labeller only sees the facts the rules already extracted.")


def results_llm_reads_blocks():
    metric_bars("results_llm_reads_blocks",
                "An LLM reading the sentences finds facts the rules miss",
                "10 tuning papers. The LLM takes over one kind of block and must cite the cell or sentence (X8, Opus). "
                "Grey numbers: change vs rules.",
                [("Rules", scores("x5_models", "l0_rules")),
                 ("LLM reads the tables", scores("x8_blocks", "t_opus")),
                 ("LLM reads the sentences", scores("x8_blocks", "x_opus"))],
                note="Recall up, precision down: the LLM finds more values, and some of them are not answer-key facts.")


def results_test_papers():
    invented = mean(summary("x9_l4_eval")["l4_sonnet"]["invented"])
    metric_bars("results_test_papers", "Held-out test papers: the LLM arms lose less than the rules",
                "19 test papers, scored once after everything was frozen. Grey numbers: change vs rules.",
                [("Rules", scores("x6_final_eval", "l0_rules")),
                 ("+ Opus labels (L1)", scores("x6_final_eval", "l1_opus")),
                 ("LLM reads the sentences (X8, Opus)", scores("x8_blocks_eval", "x_opus")),
                 ("LLM reads the whole PDF (L4, Sonnet)", scores("x9_l4_eval", "l4_sonnet"))],
                note=f"Only L4 has values that fail the evidence check: {invented:.0f} per run "
                     "(every other arm: 0).")


# ---------------------------------------------------------------- failure figures
MODE_NAMES = {"device_table": "Device-size table, unfamiliar layout",
              "cell": "Table read, cell not turned into a value",
              "sentence": "Value written in a sentence",
              "figure": "Value inside a figure",
              "this_work": "Table skipped: no \"this work\" column",
              "other": "Other"}
MODE_EXAMPLES = {"device_table": "M1, M2 | 800.0/4.0",
                 "cell": "SR+ / SR−  |  6.58 / 6.41 V/µs",
                 "sentence": "\"…input transistor M1(W/L = 320/0.18 µm)…\"",
                 "figure": "numbers drawn on a schematic",
                 "this_work": "Parameter | Simulated | Measured",
                 "other": "empty OCR, formulas"}
WHERE = {"device_table": "table", "cell": "table", "this_work": "table", "sentence": "sentence",
         "figure": "figure", "other": "figure"}
WHERE_NAMES = [("table", "In a table"), ("sentence", "In a sentence"), ("figure", "In a figure / other")]
LOST = [("correct", "Correct", "#257de0"), ("wrong", "Found, wrong value or unit", "#bdbdbd"),
        ("table", "Missed: in a table", "#f47230"), ("sentence", "Missed: in a sentence", "#f9b98f"),
        ("figure", "Missed: figure / other", "#e2e2e2")]


def lost_group(f):
    if f["rules_label"] == "correct":
        return "correct"
    if f["rules_label"] != "missed":
        return "wrong"
    return WHERE[f["mode"]]


def failures_where_lost():
    fig, ax = new("On the test papers, most facts are missed, not misread",
                  "Every answer-key fact, by what the rules pipeline did with it")
    for y, split, name in [(0, "val", "Tuning papers"), (1, "eval", "Test papers")]:
        rows = facts(split)
        counts = Counter(lost_group(f) for f in rows)
        left = 0
        for key, label, color in LOST:
            share = counts[key] / len(rows)
            hbar(ax, y, left, share, color, height=0.5)
            if share > 0.05:
                ax.text(left + share / 2, y, f"{share:.0%}", ha="center", va="center", fontsize=11,
                        color=SURFACE if key == "correct" else INK)
            left += share
        ax.text(1.01, y, f"{len(rows)} facts", va="center", fontsize=10, color=INK2)
    ax.set_yticks([0, 1], ["Tuning papers", "Test papers"], fontsize=11.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.1)
    ax.set_xticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in LOST], [l for _, l, _ in LOST],
              ncol=5, loc="upper center", bbox_to_anchor=(0.46, -0.12), fontsize=9.5)
    save(fig, "failures_where_lost", bottom=0.24, left=0.14)


def failures_by_cause():
    rows = [f for f in facts("eval") if f["rules_label"] == "missed"]
    by_mode = Counter(f["mode"] for f in rows)
    order = sorted(MODE_NAMES, key=lambda m: -by_mode[m])
    fig, ax = new("Why the rules miss facts on new papers",
                  f"The {len(rows)} answer-key facts the rules missed on the 19 test papers, by cause; "
                  "an example of each on the right")
    for i, m in enumerate(order):
        hbar(ax, i, 0, by_mode[m], "#f47230" if WHERE[m] == "table" else "#f9b98f" if m == "sentence" else "#cfcfcf",
             height=0.6)
        ax.text(by_mode[m] + 1.5, i, f"{by_mode[m]}", va="center", fontsize=11, fontweight="bold")
        ax.text(max(by_mode.values()) * 1.12, i, MODE_EXAMPLES[m], va="center", fontsize=9.5, color=INK2,
                family="monospace")
    ax.set_yticks(range(len(order)), [MODE_NAMES[m] for m in order], fontsize=10.5)
    ax.invert_yaxis()
    ax.set_xlim(0, max(by_mode.values()) * 2.0)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Missed facts")
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in ("#f47230", "#f9b98f", "#cfcfcf")],
              ["in a table", "in a sentence", "figure / other"], loc="lower right", fontsize=10)
    save(fig, "failures_by_cause", left=0.3)


def recovered(arm_dir, missed):
    """Share of the rules' missed facts (per place: table / sentence / figure) that the arm gets right."""
    path = os.path.join(EXP, arm_dir, "errors.csv")
    right = Counter()
    for e in csv.DictReader(open(path, encoding="utf-8")):
        if e["label"] == "correct":
            right[(e["paper"], e["gt_role"], e["gt_variant"], e["gt_id"], e["gt_raw"], e["gt_value"])] += 1
    out, total = Counter(), Counter()
    for f in missed:
        key = (f["paper"], f["gt_role"], f["gt_variant"], f["gt_id"], f["gt_raw"], f["gt_value"])
        total[WHERE[f["mode"]]] += 1
        if right[key] > 0:
            right[key] -= 1
            out[WHERE[f["mode"]]] += 1
    return {m: out[m] / total[m] for m in total}


def failures_llm_recovery():
    missed = [f for f in facts("eval") if f["rules_label"] == "missed"]
    total = Counter(WHERE[f["mode"]] for f in missed)
    arms = [("+ Opus labels (L1)", recovered("x6_final_eval/l1_opus_r1", missed)),
            ("LLM reads the sentences (X8)", recovered("x8_blocks_eval/x_opus_r1", missed)),
            ("LLM reads the whole PDF (L4)", recovered("x9_l4_eval/l4_sonnet_r1", missed))]
    fig, ax = new("An LLM can only recover the facts in the blocks it is given",
                  "Share of the facts the rules missed on the test papers that each arm gets right, by where the "
                  "fact is in the paper")
    w = 0.8 / len(arms)
    for j, (label, share) in enumerate(arms):
        color = ARM_COLORS[j]
        for i, (where, _) in enumerate(WHERE_NAMES):
            x = i + (j - (len(arms) - 1) / 2) * w
            v = share.get(where, 0)
            ax.bar(x, v, width=w * 0.92, color=color, edgecolor=SURFACE, linewidth=2, label=label if i == 0 else None)
            ax.text(x, v + 0.015, f"{v:.0%}", ha="center", fontsize=11, fontweight="bold")
    ax.set_xticks(range(len(WHERE_NAMES)), [f"{n}\n{total[w]} missed facts" for w, n in WHERE_NAMES], fontsize=11)
    ax.set_ylim(0, 1)
    ax.set_yticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_ylabel("Missed facts recovered")
    ax.yaxis.grid(True)
    ax.set_axisbelow(True)
    fig.legend(loc="upper left", bbox_to_anchor=(0.08, 0.86), ncol=3, fontsize=10.5)
    fig.text(0.08, 0.025, "The labeller (grey) recovers almost none, by design: it only sees facts the rules already found.",
             fontsize=9.5, color=INK2)
    save(fig, "failures_llm_recovery", top=0.78, bottom=0.16)


def failures_recall_by_fact_type():
    roles = [("objective", "Objectives\ne.g. gain, power"), ("constraint", "Constraints\ne.g. supply, load"),
             ("design_variable", "Design variables\ne.g. transistor W/L")]
    fig, ax = new("The rules overfit most on design variables",
                  "Recall of the rules pipeline by fact type, tuning papers vs held-out test papers", size=(10, 6.2))
    for j, (split, name, color) in enumerate([("val", "Tuning papers", "#84b9f3"), ("eval", "Test papers", "#1b64be")]):
        rows = facts(split)
        for i, (role, _) in enumerate(roles):
            of_role = [f for f in rows if f["gt_role"] == role]
            r = sum(f["rules_label"] == "correct" for f in of_role) / len(of_role)
            x = i + (j - 0.5) * 0.34
            ax.bar(x, r, width=0.32, color=color, edgecolor=SURFACE, linewidth=2, label=name if i == 0 else None)
            ax.text(x, r + 0.02, f"{r:.2f}", ha="center", fontsize=12, fontweight="bold")
    ax.set_xticks(range(3), [n for _, n in roles], fontsize=11)
    ax.set_ylim(0, 1)
    ax.set_ylabel("Recall (share of answer key found)")
    ax.yaxis.grid(True)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", fontsize=10.5)
    save(fig, "failures_recall_by_fact_type", bottom=0.14)


def ablation_rows():
    """(group, what it does, F1 lost on tuning, F1 lost on test) from experiments/out/rule_ablation/."""
    folder = os.path.join(EXP, "rule_ablation")
    f1 = {(r["group"], r["split"]): float(r["f1"])
          for r in csv.DictReader(open(os.path.join(folder, "summary.csv"), encoding="utf-8"))}
    what = {}
    for line in open(os.path.join(folder, "summary.md"), encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) > 2:
            what[cells[0]] = cells[1]
    groups = [g for g, split in f1 if split == "val" and g != "all rules"]
    return [(g, what.get(g, g), f1[("all rules", "val")] - f1[(g, "val")],
             f1[("all rules", "eval")] - f1[(g, "eval")]) for g in groups]


def results_rule_ablation():
    rows = ablation_rows()
    shown = sorted([r for r in rows if max(r[2], r[3]) >= 0.01], key=lambda r: -r[2])
    rest = len(rows) - len(shown)
    fig, ax = new("Table rules matter most on tuning papers; the sentence scan on new papers",
                  "F1 lost when one group of hand-written rules is switched off (F1 = harmonic mean of precision "
                  "and recall)")
    for j, (name, color, at) in enumerate([("10 tuning papers", "#84b9f3", 2), ("19 test papers", "#1b64be", 3)]):
        for i, r in enumerate(shown):
            y = i + (j - 0.5) * 0.36
            hbar(ax, y, 0, r[at], color, height=0.34, label=name if i == 0 else None)
            ax.text(r[at] + 0.003, y, f"{r[at]:.3f}", va="center", fontsize=10)
    ax.set_yticks(range(len(shown)), [r[1] for r in shown], fontsize=10.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 0.2)
    ax.set_xlabel("F1 lost without the rule group (higher = the rules matter more)")
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", fontsize=10.5)
    fig.text(0.03, 0.025, f"{rest} other rule groups each change F1 by less than 0.01 on both sets of papers.",
             fontsize=9.5, color=INK2)
    save(fig, "results_rule_ablation", left=0.42, bottom=0.15)


FIGURES = {f.__name__: f for f in [
    pipeline_overview, pipeline_rules_vs_llm, pipeline_one_fact,
    results_tuning_all_arms, results_llm_labels, results_llm_reads_blocks, results_test_papers, results_rule_ablation,
    failures_where_lost, failures_by_cause, failures_recall_by_fact_type, failures_llm_recovery]}

if __name__ == "__main__":
    for key in sys.argv[1:] or FIGURES:
        FIGURES[key]()
