# The rule-based steps S1–S13 (Part A)

Each hand-written step of the rules pipeline: what it does, input → output, where the code is, an example, and its
known limits. How the steps fit together: [PIPELINE.md](PIPELINE.md). The LLM blocks that can replace some of them:
[LLM_BLOCKS.md](LLM_BLOCKS.md).

**How to read the numbers.** Precision = share of the facts we output that match the answer key; recall = share of
the answer-key facts we found; F1 = their harmonic mean, 0 to 1, higher is better. The answer key has 737 scored
facts: 262 on the 10 tuning papers (`val`) and 475 on the 19 test papers with a PDF (`eval`). The **rule ablation**
switches one rule group off, reruns the pipeline and rescores it
([../experiments/rule_ablation.py](../experiments/rule_ablation.py)). The "ablation" lines below give the F1 change
with the group off, from [../experiments/out/rule_ablation/summary.md](../experiments/out/rule_ablation/summary.md);
negative = the rule helps. With all rules on, F1 is 0.687 on tuning papers and 0.389 on test papers.

S-numbers name what a step does, not when it runs: `run.pipeline` runs S1–S3, S8, S6, S7 (using S5), then
`run.postprocess` runs S9, S10, S11, the design-variable step, S12 (which calls S4) and S13.

## S1 Metadata

- **What.** Title, DOI, year, venue and circuit type of the paper. The hand-checked `papers.csv` wins; RoCktNet's
  `circuit_meta` fills blanks and suggests a topology figure.
- **In → out.** a `papers.csv` row + the PDF → `doc["meta"]`.
- **Code.** `read.read_paper` in [../partA/read.py](../partA/read.py).
- **Example.** `circuit_type` "lna" comes from `papers.csv`; `circuit_type_raw` keeps what RoCktNet guessed.
- **Limits.** The circuit type is read from `papers.csv`, not from the paper, so a new paper needs one hand-filled row.

## S2 Text

- **What.** The body text in reading order, split into sections. PyMuPDF text blocks are rebuilt line by line;
  symbols drawn as tiny images (µ, Ω, ≤) are put back from the glyph map ([../partA/glyphs.csv](../partA/glyphs.csv),
  104 images); running headers, footers, footnotes, captions and figure labels are dropped; text after REFERENCES or
  ACKNOWLEDGMENT is cut. Section headings come from RoCktNet; the abstract is read from the page.
- **In → out.** PDF → `doc["sections"]` (text, kind, paragraphs), `doc["abstract"]`, `doc["pages"]`,
  `doc["body_pages"]`.
- **Code.** `page_blocks`, `body_text`, `section_texts`, `read_paper` in [../partA/read.py](../partA/read.py).
- **Example.** "2.5 [image] A" becomes "2.5 µA" when the image's hash is in the glyph map.
- **Limits.** A glyph not in the map becomes the replacement character "�", and its value is dropped as unreadable in S9. Glyphs far from
  any line (equations) are dropped. A heading RoCktNet misses falls back to RoCktNet's own text, which mixes columns.
- **Ablation.** glyph map: −0.023 tuning, −0.041 test. Header/footer removal: 0.000 / 0.000. References cut:
  −0.004 / −0.002.

## S3 Table regions

- **What.** One region per "TABLE n" caption, below it: full width if the caption is centred on the page, else its
  column; it ends at the next caption, body paragraph or the footer. The region is tagged by how the table is
  stored: `text`, `image`, `vector` or `empty`.
- **In → out.** PDF → `doc["tables"]` (label, caption, page, kind, bbox).
- **Code.** `find_table_regions` in [../partA/read.py](../partA/read.py).
- **Example.** "TABLE I SUMMARY OF MEASURED RESULTS" on page 4 → a region with kind `image`.
- **Limits.** Assumes the IEEE layout (caption above the table). A table without a "TABLE n" caption is not found.

## S4 Caption scan

- **What.** Reads the figure captions: whether the results are measured, simulated or both, and which metrics are
  shown only in result plots.
- **In → out.** `doc["figures"]` → `{source_type, plot_metrics}`.
- **Code.** `scan_captions`, `caption_source_type` in [../partA/extract.py](../partA/extract.py).
- **Example.** "Fig. 9. Measured noise figure" → source type `measured`; `noise_figure` is a plot metric.
- **Limits.** Word matching only ("measur", "simulat"); values read off plots are out of scope.

## S5 Zones

- **What.** Labels each section by where its numbers come from (`intro`, `results`, `proposed`, …), from the section
  kind RoCktNet gives; a conclusion counts as results.
- **In → out.** section kind → `zone` on every candidate.
- **Code.** `zone_of`, `text_units` in [../partA/extract.py](../partA/extract.py). S11 uses it: values from the
  introduction are discarded as probably prior work.
- **Example.** "a gain of 20 dB was reported in [3]" in the introduction → zone `intro` → discarded.
- **Limits.** A paper that states its own results in the introduction loses them.
- **Ablation.** intro filter: +0.002 tuning, −0.004 test.

## S6 Table picking ("this work")

- **What.** Decides which cells of each table belong to the paper's own design: columns or rows marked "this
  work", "proposed" or "our design"; else, in a comparison table, the ones without a citation like "[11]"; else, if the
  caption says "performance" or "summary", every value column. Skips device-size tables (read later) and picks
  that are mostly not values. The names left after the marker become the design labels.
- **In → out.** S8 tables → `picks` (table, column or row, design, condition) and `doc["designs"]`.
- **Code.** `select_tables`, `pick_columns`, `pick_rows`, `design_labels` in [../partA/tables.py](../partA/tables.py).
- **Example.** Header "This work SMC | This work SMFFC | [4]" → the first two columns, design labels "SMC" and
  "SMFFC" (one picked design gives the single label "main").
- **Limits.** Layout-specific: a "this work" column labelled any other way is missed.
- **Ablation.** "this work" column/row picking: −0.101 tuning, −0.042 test.

## S7 Sentence scan

- **What.** Finds every number + unit in each sentence of the abstract and sections, and names it with the nearest
  vocabulary synonym that fits the unit (84 ids, 284 synonyms in
  [../partA/metric_vocabulary.csv](../partA/metric_vocabulary.csv); allowed units in
  [../partA/metrics.yaml](../partA/metrics.yaml)). Also reads operators ("less than" → `<=`), conditions ("at 1 MHz"),
  lists ("A, B and C are x, y and z, respectively"), technology, temperature, corners and, in design sections,
  component values. Changes and comparisons ("reduced by 1.28 dB") are not named.
- **In → out.** `doc` → `cands` (kind, metric, raw, numbers, unit_raw, quote = the sentence, locator "Sec. III").
- **Code.** `scan_text`, `scan_sentence`, `find_names`, `pick_name`, `pair_respectively`, `pair_parallel` in
  [../partA/extract.py](../partA/extract.py).
- **Example.** "a noise figure of 1.8 dB at 7 GHz" → `noise_figure`, 1.8 dB, condition "7 GHz"; "a 1.8-V supply" →
  `vdd`, 1.8 V.
- **Limits.** A value only counts if a synonym that fits its unit is nearby; new wordings need new synonyms.
- **Ablation.** sentence scan: −0.054 tuning, **−0.144 test** (the most valuable group on test papers). List pairing:
  +0.002 / 0.000. Component values in sentences ("Lg = 1.4 nH"): −0.008 / +0.001.

## S8 Table cells

- **What.** Turns the cached PaddleOCR boxes of each region into a header, rows of cells and footnotes: boxes on one
  line form a row, columns come from the fullest rows, wrapped cells are joined. Then the picked cells (S6) become
  candidates: a bracket in the row label is the unit (`[dBm]`) or a condition; footnote marks bring their note. Device
  tables ("M1 | 80 | 15", "8*(6.15/0.6)") give W/L candidates; spellings like "V/μS" are repaired to V/µs.
- **In → out.** S3 regions + OCR cache → rows of cells; picks → `cands` with quote "<pick> | <row label> | <cell>".
- **Code.** `read_cells`, `read_table`, `table_candidates`, `cell_candidates`, `device_candidates` in
  [../partA/tables.py](../partA/tables.py). OCR itself runs once, offline (`python -m partA.tables ocr`).
- **Example.** Row `IIP3[dBm]`, cell `+8.4` → metric `iip3`, unit dBm, quote `IIP3[dBm] | +8.4`.
- **Limits.** A table never OCR'd is skipped. Column finding fails on irregular layouts; device tables must label
  rows "M1", "Mb2" and print W and L in the two forms above.
- **Ablation.** performance-table values: −0.169 tuning, −0.073 test. Device-size tables: −0.064 / −0.011. Unit
  spelling repairs: −0.019 / 0.000.

## S9 Normalize

- **What.** Converts every candidate to SI (6.9 mA → 0.0069 A; dB, dBm and % kept) and checks its unit against the
  metric's allowed units. Splits "0.18-µm CMOS" into a feature size (1.8e-07 m) and a process ("CMOS"). Applies
  circuit-type context: an LNA's "gain" is `power_gain`. Nothing is dropped; an unreadable value is marked unknown.
- **In → out.** `cands` → `cands` with `value`, `unit`, `operator`, `known`.
- **Code.** `apply_context`, `split_technology`, `normalize`, `parse_unit` in [../partA/normalize.py](../partA/normalize.py).
- **Example.** "VDD = 1.8 V" → value 1.8, unit V; "40 MS/s" → 4e7 S/s.
- **Limits.** Unit spellings not in the tables (`KEEP`, `ALIASES`) are unknown; a plain "m" is never read as metres.
- **Ablation.** circuit-type context: −0.004 tuning, −0.002 test.

## S10 Merge + evidence

- **What.** Groups the known candidates by (kind, metric, design, conditions). Within a group a table value wins over
  the abstract, the abstract over other text; values within 2% (`normalize.TOLERANCE = 0.02`) are the same value. A
  disagreeing value from another table row stays its own fact; any other is dropped into the evidence and the fact
  becomes `ambiguous`. Each distinct quote gets one evidence item with its page.
- **In → out.** `cands` → `specs` (with `status`, `evidence_ids`) and `evidence` (id, page, locator, quote).
- **Code.** `merge`, `value_clusters`, `another_spec`, `fold_into_tables`, `find_pages` in
  [../partA/normalize.py](../partA/normalize.py).
- **Example.** IIP3 +8.4 dBm in TABLE I and in Sec. III → one fact with two evidence items.
- **Limits.** A value for another test case that the scan gave no condition merges into the wrong fact. The 2%
  tolerance is only for merging; the scorer matches values at 6 significant digits with no tolerance
  ([SCORING.md](SCORING.md)).

## S11 Classify

- **What.** Gives each merged fact a role (objective, constraint, test condition or discard) from its vocabulary
  kind; introduction values (S5) and device values are discarded here. Origin for objectives: the nearest
  "measured / simulated / target" word before the value, else the caption default from S4. Variant: the fact's
  design label.
- **In → out.** `specs` + `doc` → one `{role, origin, variant}` per spec.
- **Code.** `classify`, `origin_of`, `variant_of` in [../partA/rules.py](../partA/rules.py). L1 (the LLM labels the
  facts) replaces exactly this function.
- **Example.** a `metric` spec from TABLE I → objective, origin `measured`.
- **Limits.** Role follows the vocabulary kind only: a prior work's value quoted outside the introduction stays
  an objective.

## Design-variable step (no S-number)

- **What.** Turns device values (S7 "Lg = 1.4 nH", S8 W/L rows) into `design_variables[]`; the kind comes from the
  value (`{W, L}` → `transistor_W_L`) or the unit (F → capacitance, A → bias current).
- **In → out.** merged specs of kind `device` → design-variable items.
- **Code.** `find_design_variables` in [../partA/rules.py](../partA/rules.py).
- **Example.** "Cc = 5.2 pF" → kind `capacitance`, value 5.2e-12 F.
- **Limits.** Only values with a component name and a readable unit; recall on design variables falls from 0.39
  (tuning) to 0.04 (test) ([RESULTS.md](RESULTS.md), finding 2).

## S12 Assemble + missing information

- **What.** Files each labelled fact into `objectives`, `constraints` or `simulation_conditions`; one design per
  label; folds a constraint printed for every design into one item with variant "all"; keeps only evidence
  something points at; picks the topology figure by caption words ("complete schematic of the proposed …"). Then
  each checklist entry in `metrics.yaml` (common + the circuit type's) that the task lacks becomes a
  `missing_information` item: `only_in_plot` if a result-plot caption names it (S4), else `not_stated`.
- **In → out.** specs, labels, design variables, captions → `task`.
- **Code.** `assemble`, `fold_shared`, `missing_information` in [../partA/build.py](../partA/build.py);
  `pick_topology_figure` in [../partA/rules.py](../partA/rules.py).
- **Example.** An LNA paper with no IIP3 or P1dB → `{"field": "objectives.iip3|p1db_in", "reason": "not_stated"}`.
- **Limits.** The checklist is fixed per circuit type; it cannot tell "not stated" from "stated in words we missed".

## S13 Validate (the evidence check)

- **What.** Checks the task against the JSON Schema, that every evidence id exists and has a page, that every quote
  is on its page (a table quote: every part in that table's OCR text), and that each value's printed text is in one
  of its quotes. It lists problems and never edits the task.
- **In → out.** `task` + `doc` → `problems` (strings).
- **Code.** `validate`, `quote_found` in [../partA/build.py](../partA/build.py).
- **Example.** A quote with "μ" where the page has "µ" → "e7: quote not found on page 3".
- **Limits.** It checks that a value is printed where it says, not that it means what the label says. The scorer
  counts every flagged value as **invented**; the rules pipeline has 0.

## Why the rules overfit

F1 falls from 0.69 on the tuning papers to 0.39 on the test papers ([RESULTS.md](RESULTS.md), finding 2), and the
loss is in extraction, not reading: 285 of the 309 missed test values are in sentences or tables the pipeline
reads; only 17 are printed inside a figure (7 more are in empty-OCR or formula cells). Every rule was
written to fix a failure seen on a tuning paper, so the tuning set is the rules' training set. The layout-specific
table rules (S6, S8) carry the most on tuning papers and keep only a sixth to a half of it on test papers; the
generic rules go the other way (the S7 sentence scan and the S2 glyph map are worth more on test papers). Paper
layouts are a long tail, and a rule matches a layout exactly or not at all.

| Rule group (step) | F1 change when off, tuning (F1 is 0–1; negative = the rule helps) | F1 change when off, test |
|---|---|---|
| Performance-table values (S8) | −0.169 | −0.073 |
| "This work" column/row (S6) | −0.101 | −0.042 |
| Device-size tables (S8) | −0.064 | −0.011 |
| Sentence scan (S7) | −0.054 | −0.144 |
| Glyph map (S2) | −0.023 | −0.041 |
| Table unit repairs (S8) | −0.019 | 0.000 |
| Six other groups (S2, S5, S7, S9) | within ±0.01 | within ±0.01 |
