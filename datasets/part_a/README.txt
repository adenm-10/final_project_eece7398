PART A DATASET: analog circuit papers -> JSON design tasks

30 papers, one annotation worksheet each. 29 have a PDF; lmwc.2010.2056675 has none and is left out of every run.
Circuit types: lna 5; op_amp, ldo, pa 3 each; tia, vco, adc, mixer, bandgap 2 each; 6 others.
Sources: RoCktNet paper set (github.com/xz-group/RoCktNet), mostly 2000s IEEE JSSC, plus 3 handout papers (2024).

Splits (papers.csv)
  val   10 papers, 5 shallow    tuning papers: every rule and prompt was developed on these
  eval  20 papers, 5 shallow    test papers: run once after everything was frozen (19 with a PDF)
  The two shallow sets come from the pilot papers, one per circuit type (op-amp, LDO, bandgap, LNA, TIA),
  so the quick val and eval scores are comparable. Papers also used in Part B are in eval in both parts.

papers.csv       metadata, split, shallow, file paths, manual check results
pdfs/            <paper_id>.pdf (not in the repo: download them from the IEEE Xplore links, column `link`, in papers.csv)
annotations/worksheets/   the hand annotations, one per paper (not in the repo: annotated copies of the papers)
ground_truth/    <paper_id>.json, the answer key (737 scored facts: 262 val, 475 eval), generated from the
                 worksheets (partA/part_a.schema.json).
                 All 30 generated 2026-12-02 by a converter script that is not part of this repo; all pass
                 the schema and are review_status "ready". How the worksheets were filled: docs/ANNOTATION_GUIDE.md
table_ocr/       PaddleOCR boxes of every table (the tables are pictures); made by partA/tables.py

Page offset: 1435603 is a repository copy with a cover sheet (PDF page = IEEE page + 1).
