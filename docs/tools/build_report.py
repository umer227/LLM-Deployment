"""Build the assignment report (DOCX, then PDF through Microsoft Word).

Usage:  .venv\\Scripts\\python.exe docs\\tools\\build_report.py
Output: docs\\report\\MLOps_Project_3_K8s_Deployment.docx / .pdf
"""
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
SHOTS = DOCS / "screenshots"
OUT = DOCS / "report"
TRIMMED = OUT / "_img"
sys.path.insert(0, str(DOCS))
import report_content as C  # noqa: E402

NAME = "MLOps_Project_3_K8s_Deployment"
# browser screenshots are listed here; everything else is a PowerShell console window
WEB_SHOTS = {"fig12_kfp_ui_home.png", "fig15_kfp_experiment.png", "fig16_kfp_run_graph.png", "fig17_kfp_artifacts.png",
             "fig20_kfp_run_graph_register.png", "fig23_mlflow_experiment.png", "fig24_mlflow_registered_model.png",
             "fig25_mlflow_model_version.png", "fig32_jenkins_stage_view.png", "fig33_jenkins_console.png",
             "fig35_mlflow_versions_after_cicd.png"}


def trim_console(src: Path) -> Path:
    """Crop the empty console area below the last line of text (keeps title bar)."""
    im = Image.open(src).convert("RGB")
    w, h = im.size
    px = im.load()
    if src.name in WEB_SHOTS or src.name.startswith("web_"):          # browser screenshot
        return trim_light(im, src.name)
    top, right_margin, bottom_margin = 32, 30, 20          # title bar / scrollbars
    last, right = top, 0
    for y in range(top, h - bottom_margin):
        for x in range(w - right_margin - 1, -1, -2):      # scan from the right
            r, g, b = px[x, y]
            if r > 90 or g > 90 or b > 90:                 # text pixel on black background
                last = y
                right = max(right, x)
                break
    cut_h = min(h, last + 14)
    cut_w = min(w, max(right + 24, 560))
    TRIMMED.mkdir(parents=True, exist_ok=True)
    dst = TRIMMED / src.name
    im.crop((0, 0, cut_w, cut_h)).save(dst)
    return dst


def trim_light(im, name):
    """Browser screenshot: cut empty white rows at the bottom (right 75% of width)."""
    w, h = im.size
    px = im.load()
    last = 0
    for y in range(h - 1, -1, -1):
        if any(sum(px[x, y]) < 700 for x in range(w // 4, w - 20, 3)):
            last = y
            break
    TRIMMED.mkdir(parents=True, exist_ok=True)
    dst = TRIMMED / name
    im.crop((0, 0, w, min(h, max(last + 30, 300)))).save(dst)
    return dst


def shade(cell, hex_fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def label(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    p.paragraph_format.space_after = Pt(2)
    return p


def code_block(doc, lines):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = t.rows[0].cells[0]
    shade(cell, "F2F2F2")
    cell.paragraphs[0].text = ""
    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(line)
        r.font.name = "Consolas"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
        r.font.size = Pt(9)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def figure(doc, n, file, caption):
    src = SHOTS / file
    if not src.exists():
        p = doc.add_paragraph(f"[missing screenshot: {file}]")
        p.runs[0].font.color.rgb = RGBColor(0xC0, 0, 0)
        return
    img = trim_console(src)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    px_w = Image.open(img).size[0]
    p.add_run().add_picture(str(img), width=Inches(min(6.3, px_w / 135)))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(f"Figure {n}: {caption}")
    r.italic = True
    r.font.size = Pt(9.5)


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Inches(1)
    sec.top_margin = sec.bottom_margin = Inches(0.9)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)

    # ---- cover ---------------------------------------------------------
    doc.add_paragraph(C.COVER["title"], style="Title")
    table = doc.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    for k, v in C.COVER["rows"]:
        row = table.add_row().cells
        row[0].text, row[1].text = k, v
        row[0].paragraphs[0].runs[0].bold = True
        shade(row[0], "DCE6F1")
    doc.add_paragraph()
    doc.add_paragraph(C.INTRO)
    label(doc, "Workflow:")
    p = doc.add_paragraph(C.WORKFLOW)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].bold = True

    # ---- sections ------------------------------------------------------
    fig = 0
    for s in C.SECTIONS:
        doc.add_heading(s["title"], level=1)
        for st in s["steps"]:
            doc.add_heading(st["title"], level=2)
            if st.get("code_file"):
                label(doc, f"File: {st['code_file']}")
                code_block(doc, (ROOT / st["code_file"]).read_text(encoding="utf-8").rstrip().splitlines())
            if st.get("commands"):
                label(doc, "Command:" if len(st["commands"]) == 1 else "Commands:")
                code_block(doc, st["commands"])
            for f, cap in st.get("figures", []):
                fig += 1
                figure(doc, fig, f, cap)
            if st.get("explanation"):
                label(doc, "Explanation:")
                doc.add_paragraph(st["explanation"]).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    OUT.mkdir(parents=True, exist_ok=True)
    docx_path = OUT / f"{NAME}.docx"
    doc.save(docx_path)
    print("DOCX:", docx_path)
    return docx_path


def to_pdf(docx_path: Path):
    import win32com.client
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    try:
        d = word.Documents.Open(str(docx_path), ReadOnly=True)
        pdf = docx_path.with_suffix(".pdf")
        d.ExportAsFixedFormat(str(pdf), 17)   # 17 = wdExportFormatPDF
        d.Close(False)
        print("PDF: ", pdf)
    finally:
        word.Quit()


if __name__ == "__main__":
    to_pdf(build())
