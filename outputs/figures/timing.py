"""Time each block of the rules pipeline, for the run-time numbers in docs/RESULTS.md (no figure uses them).

python outputs/figures/timing.py                    rules pipeline blocks, every paper with a PDF (main env)
.venv_ocr/bin/python outputs/figures/timing.py ocr  PaddleOCR time per table, on a sample (OCR env)

Writes outputs/figures/data/timing.csv (blocks) and outputs/figures/data/timing_ocr.csv (OCR).
The rules run reads the caches (OCR cells, RoCktNet), so "read" and "find" are the cached costs; the OCR
run measures what building that cache costs once.
"""
import csv
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(HERE, "data")
OCR_SAMPLE = 12          # tables timed in the OCR run
REPEATS = 3              # rules pipeline runs per paper; the median is kept

# pipeline function -> the stage it belongs to (the five stages of figure pipeline_overview.png)
STAGES = {
    "read_paper": "Read", "read_cells": "Find", "select_tables": "Find",
    "scan_text": "Extract", "table_candidates": "Extract", "device_candidates": "Extract",
    "find_design_variables": "Extract", "scan_captions": "Extract",
    "normalize": "Normalize", "apply_context": "Normalize", "split_technology": "Normalize", "merge": "Normalize",
    "classify": "Assemble & check", "assemble": "Assemble & check", "missing_information": "Assemble & check",
    "validate": "Assemble & check", "pick_topology_figure": "Assemble & check",
}


def time_rules():
    sys.path.insert(0, REPO)
    from partA import run, rules
    totals = {}

    def timed(name, fn):
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                totals[name] = totals.get(name, 0.0) + time.perf_counter() - start
        return wrapper

    for name in STAGES:                                   # wrap the names run.py and rules calls
        for module in (run, rules):
            if hasattr(module, name):
                setattr(module, name, timed(name, getattr(module, name)))
    run.CLASSIFIERS["rules"] = rules.classify

    vocab, schema = run.load_vocab(), run.load_schema()
    rows = []
    for row in run.load_papers():
        if row["pdf_status"] != "present":
            continue
        per_run = []
        for _ in range(REPEATS):
            totals.clear()
            start = time.perf_counter()
            run.pipeline(row, vocab, schema=schema)
            per_run.append((time.perf_counter() - start, dict(totals)))
        total, blocks = sorted(per_run, key=lambda r: r[0])[REPEATS // 2]
        for name, seconds in blocks.items():
            rows.append({"paper_id": row["paper_id"], "split": row["split"], "block": name,
                         "stage": STAGES[name], "seconds": round(seconds, 4)})
        rows.append({"paper_id": row["paper_id"], "split": row["split"], "block": "total", "stage": "total",
                     "seconds": round(total, 4)})
        print(f"{row['paper_id']}: {total:.2f} s", flush=True)
    write(os.path.join(DATA, "timing.csv"), rows)


def time_ocr():
    """Render + PaddleOCR for the first OCR_SAMPLE table regions; nothing is written to the cache."""
    sys.path.insert(0, REPO)
    import pymupdf
    from paddleocr import PaddleOCR
    from partA import tables
    from partA.read import DATA_DIR, load_papers
    start = time.perf_counter()
    ocr = PaddleOCR(text_detection_model_name=tables.DET_MODEL, text_recognition_model_name=tables.REC_MODEL,
                    use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
                    device="cpu", enable_mkldnn=False)
    rows = [{"paper_id": "", "table": "", "seconds": round(time.perf_counter() - start, 3), "what": "model load"}]
    png = os.path.join(DATA, "_timing.png")
    for row in load_papers():
        if row["pdf_status"] != "present" or len(rows) > OCR_SAMPLE:
            continue
        with pymupdf.open(os.path.join(DATA_DIR, row["pdf_file"])) as pdf:
            for t in tables.find_table_regions(pdf):
                if t["kind"] == "empty" or len(rows) > OCR_SAMPLE:
                    continue
                start = time.perf_counter()
                pdf[t["page"]].get_pixmap(clip=pymupdf.Rect(t["bbox"]), dpi=tables.DPI).save(png)
                ocr.predict(png)
                rows.append({"paper_id": row["paper_id"], "table": t["label"],
                             "seconds": round(time.perf_counter() - start, 3), "what": "table"})
                print(rows[-1], flush=True)
    os.remove(png)
    write(os.path.join(DATA, "timing_ocr.csv"), rows)


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("wrote", path)


if __name__ == "__main__":
    time_ocr() if sys.argv[1:] == ["ocr"] else time_rules()
