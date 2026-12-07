"""S11 and the design-variable step: the rule-based judgement blocks.

classify() labels each merged value (objective, constraint, test condition or discard; measured or simulated;
which design it belongs to). The LLM version is in experiments/llm_common.py (label_request builds the prompt;
label_task applies the reply through a classify() with this same signature), so run.py
(--classifier rules|haiku|sonnet|opus) and the experiments can swap one for the other on the same inputs.
find_design_variables() turns device values ("Lg = 1.4 nH", W/L table rows) into design_variables[].
"""
import re

from partA.extract import caption_source_type

# vocabulary kind of a merged spec -> its role in the design task
ROLE_BY_KIND = {"metric": "objective", "constraint": "constraint", "technology": "constraint",
                "test_condition": "test_condition", "corner": "test_condition"}
# the word closest before a value says where it comes from ("Simulated bandwidth 52.5–73.5 GHz")
ORIGIN_WORDS = re.compile(r"\b(?:(?P<simulated>simulat\w*)|(?P<measured>measur\w*)"
                          r"|(?P<target_stated>targets?|targeted|goals?|specifications?|specified))\b", re.I)
ORIGIN_WINDOW = 80          # characters before the value that are searched for those words
# which figure caption shows the proposed circuit's topology
TOPOLOGY_WORD = re.compile(r"\bschematic|\btopology\b|\bstructure\b|\bcircuit diagram\b", re.I)
NOT_TOPOLOGY = re.compile(r"conceptual|classical|conventional|\[\d|photo|micrograph|measur|simulat|layout|model|setup"
                          r"|equivalent|noise|cross section", re.I)          # prior work, or not a schematic
WHOLE_WORD = re.compile(r"\b(?:complete|entire|overall|full)\b", re.I)        # +2: the whole circuit
SCHEMATIC_WORD = re.compile(r"\bschematic", re.I)                              # +1: a schematic, not a sketch
PART_WORD = re.compile(r"\b(?:input|output)\s+(?:stage|network)|\bbias|\bcore\b|\bconnections?\b|\bstartup\b"
                       r"|\bsub-?circuit|\bblock\b|\bbuffer\b|\bcomparator\b", re.I)   # -2: one part of it
CIRCUIT_WORDS = {"op_amp": r"amplifier|op-?amp|OTA", "ota": r"OTA|transconductance amplifier", "ldo": r"LDO|regulator",
                 "bandgap": r"bandgap|reference", "voltage_reference": r"reference", "comparator": r"comparator",
                 "lna": r"LNA|low-noise amplifier", "pa": r"PA|power amplifier", "mixer": r"mixer", "vco": r"VCO|oscillator",
                 "tia": r"TIA|transimpedance", "pga_vga": r"PGA|VGA|variable-gain", "filter": r"filter", "adc": r"ADC",
                 "dac": r"DAC", "pll": r"PLL|synthesizer"}                   # +1 with "proposed": names the circuit

# kind of a design variable from its SI unit; anything else (e.g. a width in m) is "other"
KIND_BY_UNIT = {"F": "capacitance", "H": "inductance", "Ω": "resistance", "A": "bias_current", "V": "bias_voltage"}


def topology_score(caption, circuit_type):
    """How well a caption describes the whole proposed circuit; None if it isn't a topology figure."""
    caption = caption.replace("ﬁ", "fi").replace("ﬂ", "fl")        # "ampliﬁer"
    if not TOPOLOGY_WORD.search(caption) or NOT_TOPOLOGY.search(caption):
        return None
    names = re.search(r"\b(?:" + CIRCUIT_WORDS.get(circuit_type, r"(?!)") + r")\b", caption, re.I)
    return (2 * bool(WHOLE_WORD.search(caption)) + bool(SCHEMATIC_WORD.search(caption))
            + bool(names or re.search(r"\bproposed\b", caption, re.I)) - 2 * bool(PART_WORD.search(caption)))


def pick_topology_figure(doc):
    """Label of the figure showing the circuit topology, or None.
    The highest topology_score() caption ("Complete schematic of the proposed LDO" beats "Schematic of
    the LNA input network"); ties go to the earliest figure. No candidate: RoCktNet's circuit_meta suggestion."""
    scored = [(topology_score(f["caption"], doc["meta"]["circuit_type"]), k, f["label"])
              for k, f in enumerate(doc["figures"])]
    scored = [(s, k, label) for s, k, label in scored if s is not None]
    if not scored:
        return doc["meta"]["topology_figure"]
    return max(scored, key=lambda x: (x[0], -x[1]))[2]


def origin_of(spec, default):
    """The origin word nearest before the value in its sentence; else the paper default."""
    end = spec["span"][1] if spec.get("span") else len(spec["quote"])
    words = list(ORIGIN_WORDS.finditer(spec["quote"][max(0, end - ORIGIN_WINDOW):end]))
    return words[-1].lastgroup if words else default


def shared_variant(doc):
    """Variant of items that belong to every design: "main" in a one-design paper, else "all"."""
    return "main" if doc.get("designs", ["main"]) == ["main"] else "all"


def variant_of(spec, doc):
    """The spec's design label (from its table column or row, or a label printed right after a text value:
    normalize.named_design, set in S10), else shared."""
    designs = doc.get("designs", ["main"])
    return spec["design"] if spec.get("design") in designs else shared_variant(doc)


def classify(specs, doc):
    """One label per merged spec (S10 output), in the same order:
    {"role": objective | constraint | test_condition | discard, "origin": measured | simulated |
     target_stated | None, "variant": design label}.
    Role: from the vocabulary kind; specs from the introduction are discarded (probably prior work;
    the rule ablation's intro_filter group tests this); anything else (e.g. device names, which go to design variables) is discarded.
    Origin (objectives only): the nearest origin word before the value; if there is none, "measured"
    when the paper's result captions say measured (S4), else None. Variant: variant_of()."""
    source = caption_source_type(doc["figures"])
    default = "measured" if source in ("measured", "both") else None
    labels = []
    for spec in specs:
        role = "discard" if spec["zone"] == "intro" else ROLE_BY_KIND.get(spec["kind"], "discard")
        origin = origin_of(spec, default) if role == "objective" else None
        labels.append({"role": role, "origin": origin, "variant": variant_of(spec, doc)})
    return labels


def find_design_variables(doc, cands):
    """design_variables[] items from device candidates (merged S7 specs such as "Lg = 1.4 nH",
    found only in proposed/design sections, and S8 device-size table rows). Kind from the value ({W, L}:
    transistor_W_L) or the unit; variant variant_of() (build.fold_shared makes a value printed for
    every design "all"). Values without a readable unit are skipped."""
    items = []
    for c in cands:
        if c["kind"] != "device" or not c["known"]:
            continue
        kind = "transistor_W_L" if isinstance(c["value"], dict) else KIND_BY_UNIT.get(c["unit"], "other")
        items.append({"variant": variant_of(c, doc), "name": c["name"], "kind": kind,
                      "component_ref": c["name"], "value": c["value"], "unit": c["unit"], "raw": c["raw"],
                      "status": c["status"], "evidence_ids": c["evidence_ids"]})
    return items
