"""Genera los PDF del proyecto a partir de las fuentes Markdown.

Uso:
    python docs/build_pdfs.py

Los PDF originales se copian una sola vez a ``docs/originales/`` antes de
regenerar ``Informe.pdf`` y ``Manual Técnico.pdf``.
"""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image as PDFImage, ListFlowable, ListItem,
                                Preformatted, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BACKUPS = DOCS / "originales"


def register_fonts() -> tuple[str, str, str]:
    regular = Path(r"C:\Windows\Fonts\arial.ttf")
    bold = Path(r"C:\Windows\Fonts\arialbd.ttf")
    mono = Path(r"C:\Windows\Fonts\consola.ttf")
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("Proyecto", str(regular)))
        pdfmetrics.registerFont(TTFont("Proyecto-Bold", str(bold)))
        pdfmetrics.registerFontFamily(
            "Proyecto", normal="Proyecto", bold="Proyecto-Bold",
            italic="Proyecto", boldItalic="Proyecto-Bold",
        )
        body, bold_name = "Proyecto", "Proyecto-Bold"
    else:
        body, bold_name = "Helvetica", "Helvetica-Bold"
    if mono.exists():
        pdfmetrics.registerFont(TTFont("Proyecto-Mono", str(mono)))
        mono_name = "Proyecto-Mono"
    else:
        mono_name = "Courier"
    return body, bold_name, mono_name


def build_styles(body: str, bold: str, mono: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "body": ParagraphStyle(
            "Body", parent=base["BodyText"], fontName=body, fontSize=10,
            leading=14, spaceAfter=6, alignment=4,
        ),
        "h1": ParagraphStyle(
            "H1", parent=base["Heading1"], fontName=bold, fontSize=17,
            leading=21, spaceBefore=8, spaceAfter=10,
            textColor=colors.HexColor("#1f3864"),
        ),
        "h2": ParagraphStyle(
            "H2", parent=base["Heading2"], fontName=bold, fontSize=13.5,
            leading=17, spaceBefore=10, spaceAfter=7,
            textColor=colors.HexColor("#2e5496"),
        ),
        "h3": ParagraphStyle(
            "H3", parent=base["Heading3"], fontName=bold, fontSize=11.5,
            leading=15, spaceBefore=8, spaceAfter=5,
            textColor=colors.HexColor("#2e5496"),
        ),
        "h4": ParagraphStyle(
            "H4", parent=base["Heading4"], fontName=bold, fontSize=10.5,
            leading=14, spaceBefore=7, spaceAfter=4,
            textColor=colors.HexColor("#365f91"),
        ),
        "h5": ParagraphStyle(
            "H5", parent=base["Heading5"], fontName=bold, fontSize=10,
            leading=13, spaceBefore=6, spaceAfter=3,
            textColor=colors.HexColor("#4b6584"),
        ),
        "table": ParagraphStyle(
            "Table", parent=base["BodyText"], fontName=body, fontSize=8,
            leading=10,
        ),
        "table_header": ParagraphStyle(
            "TableHeader", parent=base["BodyText"], fontName=bold, fontSize=8,
            leading=10,
        ),
        "code": ParagraphStyle(
            "Code", parent=base["Code"], fontName=mono, fontSize=8.5,
            leading=11,
        ),
    }


PDF_GLYPHS = {
    "⋃": "union",
    "∈": " in ",
    "⇒": "=>",
    "⇐": "<=",
    "∅": "vacío",
    "⊆": "subconjunto de",
}


def sanitize(text: str) -> str:
    for source, replacement in PDF_GLYPHS.items():
        text = text.replace(source, replacement)
    return text


def inline(text: str, mono: str) -> str:
    text = html.escape(sanitize(text), quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(
        r"`(.+?)`",
        lambda match: f'<font name="{mono}" size="9">{match.group(1)}</font>',
        text,
    )
    return text


def build_table(lines: list[str], styles: dict[str, ParagraphStyle],
                mono: str) -> Table:
    rows: list[list[str]] = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    column_count = max(len(row) for row in rows)
    rows = [row + [""] * (column_count - len(row)) for row in rows]
    data = []
    for index, row in enumerate(rows):
        style = styles["table_header"] if index == 0 else styles["table"]
        data.append([Paragraph(inline(cell, mono), style) for cell in row])
    available = A4[0] - 4 * cm
    table = Table(data, colWidths=[available / column_count] * column_count,
                  repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce6f1")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9db3c8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def build_story(markdown: str, styles: dict[str, ParagraphStyle],
                mono: str, source_path: Path) -> list:
    story: list = []
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 5))
            index += 1
            continue
        if stripped.startswith("```"):
            code: list[str] = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(lines[index])
                index += 1
            index += 1
            story.append(Preformatted(sanitize("\n".join(code)), styles["code"]))
            story.append(Spacer(1, 6))
            continue
        if stripped.startswith("|"):
            table_lines = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            story.append(build_table(table_lines, styles, mono))
            story.append(Spacer(1, 8))
            continue
        heading = re.match(r"^(#{1,5})\s+(.+?)\s*$", stripped)
        if heading:
            level = len(heading.group(1))
            title = re.sub(r"\s+#+\s*$", "", heading.group(2))
            story.append(Paragraph(inline(title, mono), styles[f"h{level}"]))
            index += 1
            continue
        image_match = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", stripped)
        if image_match:
            image_path = (source_path.parent / image_match.group(2)).resolve()
            if not image_path.is_file():
                raise FileNotFoundError(
                    f"No se encontró la imagen Markdown: {image_path}"
                )
            image = PDFImage(str(image_path))
            max_width = A4[0] - 4 * cm
            max_height = A4[1] - 6 * cm
            scale = min(1.0, max_width / image.imageWidth,
                        max_height / image.imageHeight)
            image.drawWidth = image.imageWidth * scale
            image.drawHeight = image.imageHeight * scale
            image.hAlign = "CENTER"
            story.append(image)
            story.append(Spacer(1, 8))
            index += 1
            continue
        if stripped.startswith("- "):
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                content = lines[index].strip()[2:]
                items.append(ListItem(
                    Paragraph(inline(content, mono), styles["body"]),
                    leftIndent=12,
                ))
                index += 1
            story.append(ListFlowable(items, bulletType="bullet", start="•",
                                      leftIndent=12))
            story.append(Spacer(1, 4))
            continue
        if re.match(r"^\d+\.\s", stripped):
            items = []
            while (index < len(lines)
                   and re.match(r"^\d+\.\s", lines[index].strip())):
                content = re.sub(r"^\d+\.\s", "", lines[index].strip())
                items.append(ListItem(
                    Paragraph(inline(content, mono), styles["body"]),
                    leftIndent=14,
                ))
                index += 1
            story.append(ListFlowable(items, bulletType="1", leftIndent=14))
            story.append(Spacer(1, 4))
            continue
        story.append(Paragraph(inline(stripped, mono), styles["body"]))
        index += 1
    return story


def footer(canvas, document, body_font: str) -> None:
    canvas.saveState()
    canvas.setFont(body_font, 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(2 * cm, 1.2 * cm,
                      "Proyecto Red - Análisis y Diseño de Algoritmos")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm,
                           f"Página {document.page}")
    canvas.restoreState()


def build(source: Path, output: Path, title: str, body: str, bold: str,
          mono: str) -> None:
    styles = build_styles(body, bold, mono)
    markdown = source.read_text(encoding="utf-8")
    document = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm,
        title=title, author="Proyecto Red",
    )
    document.build(
        build_story(markdown, styles, mono, source),
        onFirstPage=lambda canvas, doc: footer(canvas, doc, body),
        onLaterPages=lambda canvas, doc: footer(canvas, doc, body),
    )


def backup(path: Path) -> None:
    if not path.exists():
        return
    BACKUPS.mkdir(parents=True, exist_ok=True)
    target = BACKUPS / path.name
    if not target.exists():
        shutil.copy2(path, target)


def main() -> None:
    body, bold, mono = register_fonts()
    informe = ROOT / "Informe.pdf"
    manual = ROOT / "Manual Técnico.pdf"
    backup(informe)
    backup(manual)
    build(DOCS / "Informe.md", informe, "Informe Proyecto Red",
          body, bold, mono)
    build(DOCS / "Manual_Tecnico.md", manual, "Manual Técnico Proyecto Red",
          body, bold, mono)
    print(f"PDF generados: {informe.name}, {manual.name}")


if __name__ == "__main__":
    main()
