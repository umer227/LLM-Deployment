"""Turn the Act PDF into section-aware chunks with page numbers for citations.

Every chunk keeps: section number, section heading, PDF page.  Page headers
("The Punjab Laws", running title + page number) are removed.  Footnotes that only
repeat the *old* (substituted / omitted) wording are not current law and are left out of
the index; the enactment footnote of page 2 (dates of passing / assent) is kept.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path

from pypdf import PdfReader

# "4. Illegal possession.–"  or with amendment markers  "4[4. Illegal possession.–"
# (an amendment footnote marker is one digit directly followed by "[", e.g. "4[4." or "1[16.")
SECTION_RE = re.compile(
    r"^\s*(?:\d\s*\[\s*)?(\d{1,2})\s*\.\s+([A-Z][^\n]{2,90}?)\s*[.\-–—\u2212]+\s*[–—\-\u2212]", re.M)
OMITTED_RE = re.compile(r"^\s*\d\s*\[\s*(\d{1,2})\s*\.\s*\*", re.M)
FOOTNOTE_START = re.compile(
    r"^\s*\d\s*(Substituted|Inserted|The following|This Act was passed)", re.M)
HEADER_RE = re.compile(
    r"^\s*(\d{1,2}\s+The Punjab Laws|The Punjab Protection of Ownership of Immovable Property "
    r"Act 2025 \(CI of 2025\)\s*\d{1,2})\s*$", re.M)


@dataclass
class Chunk:
    id: str
    text: str
    section: str        # "4" or "preamble" / "contents"
    heading: str
    page: int

    def to_dict(self):
        return asdict(self)


def _clean(text: str) -> str:
    text = HEADER_RE.sub("", text)
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def _heading(h: str) -> str:
    """'Repeal 1[and saving ]' -> 'Repeal and saving' (drop amendment markers)."""
    h = re.sub(r"\d\s*\[", "", h).replace("[", "").replace("]", "")
    return re.sub(r"\s+", " ", h).strip(" .")


def page_texts(pdf_path: str | Path) -> list[tuple[int, str, str]]:
    """Return (page_no, main_text, footnote_text) for every page (1-based)."""
    reader = PdfReader(str(pdf_path))
    out = []
    for i, page in enumerate(reader.pages, start=1):
        raw = _clean(page.extract_text() or "")
        m = FOOTNOTE_START.search(raw)
        main, foot = (raw[:m.start()], raw[m.start():]) if m else (raw, "")
        out.append((i, main.strip(), foot.strip()))
    return out


def _split(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    parts, start = [], 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):                      # cut at a sentence / clause boundary
            cut = max(text.rfind("\n", start, end), text.rfind("; ", start, end),
                      text.rfind(". ", start, end))
            if cut > start + max_chars // 2:
                end = cut + 1
        parts.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return parts


def load_chunks(pdf_path: str | Path, max_chars: int = 900, overlap: int = 120) -> list[Chunk]:
    pages = page_texts(pdf_path)
    # 1) walk all pages, cut at section starts, remember the page of every piece
    pieces: list[tuple[str, str, int, str]] = []        # (section, heading, page, text)
    cur_sec, cur_head = "preamble", "Title and preamble"
    for page_no, main, foot in pages:
        if page_no == 1:
            pieces.append(("contents", "Table of contents", 1, main))
            continue
        if page_no == 2 and foot.startswith("1This Act was passed") or "This Act was passed" in foot[:40]:
            note = foot.split("2Inserted")[0].split("\n2")[0]
            pieces.append(("note", "Enactment note (passing, assent, publication)", page_no,
                           re.sub(r"^\d", "", note).strip()))
        markers = sorted([(m.start(), m.group(1), _heading(m.group(2))) for m in SECTION_RE.finditer(main)]
                         + [(m.start(), m.group(1), "[Omitted]") for m in OMITTED_RE.finditer(main)])
        pos = 0
        for start, sec, head in markers:
            if start > pos and main[pos:start].strip():
                pieces.append((cur_sec, cur_head, page_no, main[pos:start].strip()))
            cur_sec, cur_head, pos = sec, head, start
        if main[pos:].strip():
            pieces.append((cur_sec, cur_head, page_no, main[pos:].strip()))

    # 2) split long pieces, drop omitted sections (no content)
    chunks: list[Chunk] = []
    for sec, head, page, text in pieces:
        if head == "[Omitted]":
            text = f"Section {sec} has been omitted by the Amendment Act 2026 (XXXVII of 2026)."
        for j, part in enumerate(_split(text, max_chars, overlap)):
            if len(part) < 25:
                continue
            chunks.append(Chunk(id=f"s{sec}-p{page}-{j}", text=part, section=sec, heading=head, page=page))
    return chunks


def citation(c: dict) -> str:
    sec = c["section"]
    if sec.isdigit():
        return f"Section {sec} ({c['heading']}), page {c['page']}"
    return f"{c['heading']}, page {c['page']}"


if __name__ == "__main__":
    import sys
    pdf = sys.argv[1] if len(sys.argv) > 1 else "data/realestate.pdf"
    chunks = load_chunks(pdf)
    ascii_ = str.maketrans({"\u2013": "-", "\u2014": "-", "\u2212": "-", "\u201c": '"', "\u201d": '"',
                            "\u2018": "'", "\u2019": "'", "\n": " "})
    print(f"{'chunk id':14} {'section':9} {'page':4}  {'heading':42} {'chars':>5}  text")
    for c in chunks:
        text = c.text.translate(ascii_)
        print(f"{c.id:14} {c.section:9} {c.page:<4}  {c.heading[:42]:42} {len(c.text):5}  {text[:38]}...")
    print(f"\n{len(chunks)} chunks, {len({c.section for c in chunks if c.section.isdigit()})} sections, "
          f"pages {min(c.page for c in chunks)}-{max(c.page for c in chunks)}")
