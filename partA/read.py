"""S1 metadata and S2 text: turn one paper PDF into a plain dict ("doc")."""
import csv
import hashlib
import os
import re
import sys

import pymupdf

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO, "datasets", "part_a")
PAPERS_CSV = os.path.join(DATA_DIR, "papers.csv")
CACHE_DIR = os.path.join(REPO, "cache", "rocktnet")

# RoCktNet is cloned next to this repo; ROCKTNET_DIR overrides that.
ROCKTNET_DIR = os.environ.get("ROCKTNET_DIR", os.path.join(REPO, "..", "RoCktNet"))
sys.path.insert(0, os.path.join(ROCKTNET_DIR, "code", "MetaDataExtraction"))
from circuit_meta import analyze_pdf  # noqa: E402

# Abstract as printed: from "Abstract—" to "Index Terms" or the introduction heading.
ABSTRACT_RE = re.compile(r"Abstract\s*[—–-]\s*(.+?)(?=Index Terms|\n\s*I\.\s+INTRODUCTION)", re.S)

# Section bodies are rebuilt from PyMuPDF text blocks, because circuit_meta merges
# side-by-side lines and scrambles about a quarter of the sentences.
HEADER_BAND = 0.06    # running header (journal name, page number) sits above this fraction of page height
FOOTER_BAND = 0.96    # "Authorized licensed use ..." sits below this
CAPTION_RE = re.compile(r"^\s*(Fig\.\s*\d+|TABLE\s+[IVXLC\d]+)\b")
# S3 table regions (find_table_regions)
TABLE_RE = re.compile(r"^\s*TABLE\s+[IVXLC\d]+\b")
CENTRE_BAND = 0.12     # a caption this close to the page centre (fraction of width) heads a full-width table
PROSE_WORDS = 12       # a block with this many words, mostly lowercase, as wide as a column, is body text
MIN_PICTURE = 50       # pt: images wider than this are pictures (smaller ones are glyphs)
# first-page footnotes and copyright line that sit inside the text column
FOOTNOTE_RE = re.compile(r"^\s*(\d{4}-\d{4}/|Manuscript received|Digital Object Identifier|Publisher Item Identifier"
                         r"|[^\n]*\b(is|are) (now )?with (the )?[A-Z]|.*©\s*\d{4}\s*IEEE)")
MIN_BLOCK_WORDS = 4   # shorter blocks without a full stop or a value are figure labels or equation numbers
END_RE = re.compile(r"\n\s*(REFERENCES|ACKNOWLEDGMENTS?)\s*\n")

# Older IEEE PDFs draw symbols (µ, Ω, −, °, ±, √, italic variable names) as tiny inline
# images, so they are missing from the text layer. glyphs.csv maps each image's hash to the
# character it shows (labelled by hand from rendered glyph sheets).
GLYPHS_CSV = os.path.join(REPO, "partA", "glyphs.csv")
GLYPH_MAX = 14            # pt: images smaller than this, next to text, are glyphs
UNKNOWN_GLYPH = "\ufffd"   # inserted for glyphs not in glyphs.csv


def load_papers(split=None, shallow=False, paper_id=None):
    """Rows of papers.csv, filtered by split ("val"/"eval"), shallow flag, or one paper id."""
    with open(PAPERS_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if paper_id:
        rows = [r for r in rows if r["paper_id"] == paper_id]
    if split:
        rows = [r for r in rows if r["split"] == split]
    if shallow:
        rows = [r for r in rows if r["shallow"] == "yes"]
    return rows


def load_glyphs():
    if not os.path.exists(GLYPHS_CSV):
        return {}
    with open(GLYPHS_CSV, newline="", encoding="utf-8") as f:
        return {r["hash"]: r["char"] for r in csv.DictReader(f)}


GLYPHS = load_glyphs()


def glyph_hash(image_block):
    return hashlib.md5(image_block["image"]).hexdigest()


def page_blocks(page):
    """Text blocks of one page as (x0, y0, x1, y1, text), with glyph images put back into
    their lines as characters. A glyph joins the nearest line on its height, within about
    one character width of the line's text; glyphs far from any text (equations) are dropped."""
    raw = page.get_text("rawdict")
    lines = [line for b in raw["blocks"] if b["type"] == 0 for line in b["lines"]]
    extra = {id(line): [] for line in lines}
    reach = {id(line): list(line["bbox"][::2]) for line in lines}   # current [x0, x1] incl. attached glyphs
    glyphs = [b for b in raw["blocks"] if b["type"] == 1
              and b["bbox"][2] - b["bbox"][0] < GLYPH_MAX and b["bbox"][3] - b["bbox"][1] < GLYPH_MAX]
    attached = set()
    # attach left to right, so a run of glyphs after a line chains onto it; then right to left
    for order in (sorted(glyphs, key=lambda g: g["bbox"][0]), sorted(glyphs, key=lambda g: -g["bbox"][2])):
        for g in order:
            if id(g) in attached:
                continue
            gx0, gy0, gx1, gy1 = g["bbox"]
            best, best_cost = None, None
            for line in lines:
                x0, y0, x1, y1 = line["bbox"]
                size = line["spans"][0]["size"] if line["spans"] else 10
                drop = abs((gy0 + gy1) / 2 - (y0 + y1) / 2)    # vertical distance between centres
                left, right = reach[id(line)]
                gap = max(gx0 - right, left - gx1, 0)
                if drop < 0.6 * size and gap < 1.2 * size and (best is None or (drop, gap) < best_cost):
                    best, best_cost = line, (drop, gap)
            if best is not None:
                extra[id(best)].append((gx0, gx1, GLYPHS.get(glyph_hash(g), UNKNOWN_GLYPH)))
                attached.add(id(g))
                r = reach[id(best)]
                r[0], r[1] = min(r[0], gx0), max(r[1], gx1)
    blocks = []
    for b in raw["blocks"]:
        if b["type"] != 0:
            continue
        text = ""
        for line in b["lines"]:
            size = line["spans"][0]["size"] if line["spans"] else 10
            items = [(c["bbox"][0], c["bbox"][2], c["c"]) for s in line["spans"] for c in s["chars"]]
            items += extra[id(line)]
            items.sort(key=lambda e: e[0])
            out, prev_x1 = "", None
            for x0, x1, ch in items:
                if prev_x1 is not None and x0 - prev_x1 > 0.2 * size and out[-1:] != " " and ch != " ":
                    out += " "
                out += ch
                prev_x1 = x1
            text += out + "\n"
        blocks.append((*b["bbox"], text))
    return blocks


def body_text(pdf):
    """All body text in reading order, (page, y0, y1, offset) for each block, and the body text of
    each page. Drops running headers, footers, footnotes, captions and figure labels."""
    text, spans, per_page = "", [], []
    for page_no, page in enumerate(pdf):
        height = page.rect.height
        page_start = len(text)
        for x0, y0, x1, y1, block in page_blocks(page):
            if y1 <= HEADER_BAND * height or y0 >= FOOTER_BAND * height:
                continue
            if CAPTION_RE.match(block) or FOOTNOTE_RE.match(block):
                continue
            if (len(block.split()) < MIN_BLOCK_WORDS and "." not in block and not block.isupper()
                    and not re.search(r"\d\s*[A-Za-zµΩ%]", block)):
                continue   # keep headings ("REFERENCES") and sentence pieces split off by a glyph ("97 dBc/Hz")
            spans.append((page_no, y0, y1, len(text)))
            text += block
        per_page.append(text[page_start:])
    return text, spans, per_page


def is_prose(text, width, column_width):
    """Body text below a table: many words, mostly lowercase, about a column wide."""
    words = text.split()
    return (len(words) >= PROSE_WORDS and width >= 0.8 * column_width
            and sum(w[:1].islower() for w in words) >= 0.4 * len(words))


def union(rects):
    return [min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects)]


def find_table_regions(pdf):
    """S3, first part: one region per "TABLE n" caption (IEEE tables sit below their caption).
    Columns: a caption near the page centre heads a full-width table, otherwise its own column.
    The region runs down to the first body-text block, figure or table caption, or the footer, and is
    then shrunk to what is drawn there (for a picture: the topmost picture under the caption). kind says how the table is stored, i.e. what can read it:
    "text" (a text layer), "image" (a picture: OCR or a vision model), "vector" (text drawn as shapes)."""
    tables = []
    for page_no, page in enumerate(pdf):
        width, height = page.rect.width, page.rect.height
        blocks = sorted(page.get_text("blocks"), key=lambda b: b[1])
        for b in blocks:
            if b[6] != 0 or not TABLE_RE.match(b[4]):
                continue
            centre = (b[0] + b[2]) / 2
            if abs(centre - width / 2) < CENTRE_BAND * width:
                x0, x1, column_width = 0, width, width / 2
            else:
                x0, x1 = (0, width / 2) if centre < width / 2 else (width / 2, width)
                column_width = width / 2
            bottom = FOOTER_BAND * height
            for c in blocks:
                if c[1] > b[3] and x0 <= (c[0] + c[2]) / 2 <= x1 and (
                        CAPTION_RE.match(c[4]) or is_prose(c[4], c[2] - c[0], column_width)):
                    bottom = c[1]
                    break
            area = pymupdf.Rect(x0, b[3], x1, bottom)
            # the table is the topmost picture under the caption; pictures below it are figures
            pictures = sorted([i["bbox"] for i in page.get_image_info()
                               if i["bbox"][2] - i["bbox"][0] > MIN_PICTURE and area.y0 - 5 <= i["bbox"][1] < area.y1
                               and x0 <= (i["bbox"][0] + i["bbox"][2]) / 2 <= x1], key=lambda r: r[1])[:1]
            words = [w[:4] for w in page.get_text("words", clip=area)]
            shapes = [tuple(d["rect"]) for d in page.get_drawings() if d["rect"] in area]
            kind, drawn = ("text", words) if len(words) >= 10 else ("image", pictures) if pictures else \
                ("vector", shapes) if shapes else ("empty", [])
            tables.append({"label": " ".join(b[4].split()[:2]), "caption": " ".join(b[4].split()),
                           "page": page_no, "kind": kind,
                           "bbox": [round(v, 1) for v in (union(drawn) if drawn else area)]})
    return tables


def find_heading(text, spans, section, start):
    """(line_start, end) of this section's heading in text, searching from start; None if not found."""
    words = re.findall(r"\w+", section.title)
    if not words:
        return None
    pattern = re.compile(r"\W+".join(map(re.escape, words)))
    m = None
    # first try the blocks on the heading's page that cover its y position
    for page_no, y0, y1, offset in spans:
        if page_no == section.page and y0 - 3 <= section.header_y <= y1 + 3 and offset >= start:
            m = pattern.search(text, offset, offset + 400)
            if m:
                break
    m = m or pattern.search(text, start)
    if not m:
        return None
    return text.rfind("\n", 0, m.start()) + 1, m.end()


def section_texts(text, spans, sections):
    """(text, source, paragraphs) for each circuit_meta section: block text from its heading to the next.
    paragraphs = the PyMuPDF text blocks inside it (a paragraph broken by a column or page shows as two),
    so " ".join(paragraphs) == text. Falls back to circuit_meta's own text (source "circuit_meta",
    one paragraph) when a heading can't be found."""
    headings, pos = [], 0
    for s in sections:
        h = find_heading(text, spans, s, pos)
        headings.append(h)
        if h:
            pos = h[1]
    out = []
    for i, s in enumerate(sections):
        if headings[i] is None:
            out.append((s.text, "circuit_meta", [s.text]))
            continue
        later = [h for h in headings[i + 1:] if h]
        if later:
            end = later[0][0]
        else:   # last section stops at the references
            m = END_RE.search(text, headings[i][1])
            end = m.start() if m else len(text)
        start = headings[i][1]
        cuts = [start] + [offset for _, _, _, offset in spans if start < offset < end] + [end]
        paragraphs = [" ".join(text[a:b].split()) for a, b in zip(cuts, cuts[1:])]
        out.append((" ".join(text[start:end].split()), "blocks", [p for p in paragraphs if p]))
    return out


def read_paper(row):
    """Run RoCktNet's circuit_meta on the paper and copy out what later steps need."""
    paper_id = row["paper_id"]
    pdf_path = os.path.join(DATA_DIR, row["pdf_file"])
    result = analyze_pdf(pdf_path, os.path.join(CACHE_DIR, paper_id), save_figures=False)
    pm = result.paper_metadata
    ctx = result.paper_circuit_context

    # S1: papers.csv is hand-checked, so it wins; RoCktNet fills blanks.
    topology_figure = None
    for fig in result.figures:
        if fig.id == result.recommended_figure_id:
            topology_figure = fig.label
    meta = {
        "title": row["title"] or pm.title,
        "doi": row["doi"] or pm.doi or None,
        "year": int(row["year"]) if row["year"] else pm.year,
        "venue": row["venue"] or pm.venue,
        "circuit_type": row["circuit_type"] or None,
        "circuit_type_raw": ctx.circuit_type,
        "technology_raw": ctx.technology,
        "topology_figure": topology_figure,
        "sub_blocks": list(ctx.sub_blocks),
    }

    # S2: section headings and figures from circuit_meta; text from PyMuPDF.
    with pymupdf.open(pdf_path) as pdf:
        pages = ["".join(b[4] for b in page_blocks(page)) for page in pdf]
        text, spans, body_pages = body_text(pdf)
        tables = find_table_regions(pdf)
    texts = section_texts(text, spans, result.sections)
    sections = [{"number": s.number, "title": s.title, "kind": s.kind, "page": s.page,
                 "text": t, "text_source": src, "paragraphs": paras}
                for s, (t, src, paras) in zip(result.sections, texts)]
    figures = [{"label": f.label, "caption": f.caption, "role": f.figure_role,
                "page": f.page} for f in result.figures]

    # circuit_meta's abstract often mixes in the other column, so read it from the page.
    m = ABSTRACT_RE.search("\n".join(pages[:2]))
    abstract = " ".join(m.group(1).split()) if m else pm.abstract

    return {"paper_id": paper_id, "meta": meta, "abstract": abstract, "sections": sections,
            "figures": figures, "tables": tables, "pages": pages, "body_pages": body_pages}
