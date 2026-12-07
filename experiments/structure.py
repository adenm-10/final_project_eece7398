"""X1 and X2 · How the paper is read. No LLM.

python experiments/structure.py        (from final_project_eece7398/; X2 needs the tesseract binary)

X1 · Input structure: what do sections and tables add? Arms (everything after the text source is the same
postprocess(): S9, S10, classify, S12, S13):
  plain           PyMuPDF get_text, one "section" per page, no abstract, no zones, no tables
  pages           our page text (read.page_blocks: symbols drawn as images, such as µ ° ±, put back from
                  glyphs.csv), one "section" per page, no abstract, no zones, no tables
  sections        our S2 sections (abstract + numbered sections with their kinds), no tables
  sections_tables S2 sections + table OCR (S8) + table and device-size candidates = the current pipeline
In the three arms without tables there is one design ("main"): design labels come from table columns.

X2 · Table reader: no tables / Tesseract / PaddleOCR, end to end. Every arm reads the same table regions (S3
find_table_regions), rendered at the same DPI. Only the OCR boxes differ; S8 (tables.read_table) turns either
reader's boxes into cells the same way.
  none       X1's "sections" arm: S2 text, no table cells
  tesseract  Tesseract 5 (--psm 4), words on one line merged into cells
  paddle     PaddleOCR PP-OCRv6_medium (the cache in datasets/part_a/table_ocr/) = the current pipeline
Extra measure: recall:table = recall of GT facts whose GT evidence cites a table.
Results: experiments/out/x1_structure/compare.md, experiments/out/x2_tables/compare.md.
"""
import csv
import json
import os
import re
import subprocess
import sys

import pymupdf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT_ROOT, compare, run_arm, val_rows  # noqa: E402
from partA import tables  # noqa: E402
from partA.extract import scan_text  # noqa: E402
from partA.read import DATA_DIR, find_table_regions, read_paper  # noqa: E402
from partA.run import pipeline, postprocess  # noqa: E402
from partA.score import GT_DIR, facts, load_aliases, load_json  # noqa: E402

# ================================================================ X1

X1 = "x1_structure"
PLAIN_KIND = "other"          # a page has no section kind: "other" is the zone that is neither intro nor results


def without_tables(doc):
    doc["tables"], doc["designs"], doc["skipped_tables"] = [], ["main"], []
    return doc


def page_doc(row, glyphs):
    """read_paper's doc (pages kept for the evidence check), with the text replaced by one text per page:
    our glyph-repaired page text, or plain PyMuPDF get_text."""
    doc = without_tables(read_paper(row))
    if glyphs:
        texts = doc["pages"]
    else:
        with pymupdf.open(os.path.join(DATA_DIR, row["pdf_file"])) as pdf:
            texts = [page.get_text() for page in pdf]
    doc["abstract"] = ""
    doc["sections"] = [{"number": None, "title": f"Page {i + 1}", "kind": PLAIN_KIND, "page": i, "text": t,
                        "text_source": "plain", "paragraphs": []} for i, t in enumerate(texts)]
    return doc


def plain(row, vocab):
    doc = page_doc(row, glyphs=False)
    r = postprocess(doc, scan_text(doc, vocab), vocab)
    return r["task"], r["problems"]


def pages(row, vocab):
    doc = page_doc(row, glyphs=True)
    r = postprocess(doc, scan_text(doc, vocab), vocab)
    return r["task"], r["problems"]


def sections(row, vocab):
    doc = without_tables(read_paper(row))
    r = postprocess(doc, scan_text(doc, vocab), vocab)
    return r["task"], r["problems"]


def sections_tables(row, vocab):
    r = pipeline(row, vocab)
    return r["task"], r["problems"]


ARMS = {"plain": plain, "pages": pages, "sections": sections, "sections_tables": sections_tables}



# ================================================================ X2

X2 = "x2_tables"
TESSERACT_CACHE = os.path.join(OUT_ROOT, X2, "tesseract_cache")
TESSERACT_PSM = "4"           # the OCR study's setting (single column of variable-size text)
WORD_GAP = 1.0                # words on one Tesseract line closer than this x word height are one cell
RULE_WORD = re.compile(r"^[|│¦]+$")   # a ruling line Tesseract read as a word: a cell boundary, not text
TABLE_LOCATOR = re.compile(r"\btable\b", re.I)


# ---------------------------------------------------------------- Tesseract boxes in PaddleOCR's format

def tesseract_words(png):
    """[(line key, x0, y0, x1, y1, text, confidence 0-1)] from Tesseract's TSV output."""
    tsv = subprocess.run(["tesseract", png, "stdout", "--psm", TESSERACT_PSM, "tsv"],
                         capture_output=True, check=True).stdout.decode("utf-8", "replace")
    words = []
    for row in list(csv.reader(tsv.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))[1:]:
        if len(row) == 12 and row[11].strip():
            left, top, width, height = map(int, row[6:10])
            words.append(((row[2], row[3], row[4]), left, top, left + width, top + height, row[11],
                          max(float(row[10]), 0) / 100))
    return words


def merge_words(words):
    """Boxes [x0, y0, x1, y1, text, score] like PaddleOCR's: one per run of close words on a line.
    A ruling line ("|") ends the cell and is dropped."""
    boxes, broken = [], False
    for key, x0, y0, x1, y1, text, score in words:
        if RULE_WORD.match(text):
            broken = True
            continue
        last = boxes[-1] if boxes and not broken else None
        broken = False
        if last and last[6] == key and x0 - last[2] < WORD_GAP * max(y1 - y0, last[3] - last[1]):
            last[2], last[1], last[3] = x1, min(last[1], y0), max(last[3], y1)
            last[4] += " " + text
            last[5] = min(last[5], score)
        else:
            boxes.append([x0, y0, x1, y1, text, score, key])
    return [b[:6] for b in boxes]


def build_tesseract_cache(rows):
    """Same regions and DPI as tables.ocr_tables, read by Tesseract; same file names and format."""
    os.makedirs(TESSERACT_CACHE, exist_ok=True)
    for row in rows:
        with pymupdf.open(os.path.join(DATA_DIR, row["pdf_file"])) as pdf:
            for t in find_table_regions(pdf):
                if t["kind"] == "empty":
                    continue
                name = f"{row['paper_id']}__{t['label'].replace(' ', '_')}"
                png = os.path.join(TESSERACT_CACHE, name + ".png")
                pdf[t["page"]].get_pixmap(clip=pymupdf.Rect(t["bbox"]), dpi=tables.DPI).save(png)
                boxes = merge_words(tesseract_words(png))
                os.remove(png)
                with open(os.path.join(TESSERACT_CACHE, name + ".json"), "w", encoding="utf-8") as f:
                    json.dump({"paper_id": row["paper_id"], "label": t["label"], "page": t["page"],
                               "kind": t["kind"], "bbox": t["bbox"], "dpi": tables.DPI,
                               "models": ["tesseract --psm " + TESSERACT_PSM], "boxes": boxes},
                              f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- arms

def with_ocr_dir(folder):
    """An arm that runs the whole pipeline with S8 reading its boxes from folder."""
    def make(row, vocab):
        saved, tables.OCR_DIR = tables.OCR_DIR, folder        # tables.cache_path reads OCR_DIR at call time
        try:
            r = pipeline(row, vocab)
        finally:
            tables.OCR_DIR = saved
        return r["task"], r["problems"]
    return make


def table_recall(errors):
    """(found, total) over GT facts whose GT evidence cites a table. error rows list each paper's GT facts
    first, in facts() order, so they line up with facts() of the raw GT file."""
    aliases, found, total = load_aliases(), 0, 0
    for pid in dict.fromkeys(e["paper"] for e in errors):
        gt = load_json(os.path.join(GT_DIR, pid + ".json"))
        locator = {e["id"]: e["locator"] or "" for e in gt["evidence"]}
        gt_facts = facts(gt, aliases)
        rows = [e for e in errors if e["paper"] == pid][:len(gt_facts)]
        for fact, row in zip(gt_facts, rows):
            assert row["gt_role"] == fact["role"] and row["gt_raw"] == fact["raw"], (pid, fact)
            item = gt["simulation_conditions"] if fact["list"] == "simulation_conditions" else \
                gt[fact["list"]][fact["index"]]
            if any(TABLE_LOCATOR.search(locator.get(i, "")) for i in item["evidence_ids"]):
                total += 1
                found += row["label"] in ("correct", "role_differs")
    return found, total


def x1():
    results = {name: run_arm(X1, name, make)[0] for name, make in ARMS.items()}
    compare(X1, results, baseline="sections_tables",
            extra_measures=["recall:objective", "recall:constraint", "recall:design_variable",
                            "recall:test_condition", "role_agreement"])


def x2():
    build_tesseract_cache(val_rows())
    arms = {"none": sections, "tesseract": with_ocr_dir(TESSERACT_CACHE), "paddle": with_ocr_dir(tables.OCR_DIR)}
    results = {}
    for name, make in arms.items():
        results[name], errors = run_arm(X2, name, make)
        found, total = table_recall(errors)
        results[name][("ALL", "recall:table")] = (found, total, round(found / total, 3))
    compare(X2, results, baseline="paddle",
            extra_measures=["recall:table", "recall:objective", "recall:constraint", "recall:design_variable"])


if __name__ == "__main__":
    x1()
    x2()
