"""
MVP 0.8.2 — Export coursework full draft Markdown to Word (.docx).

Run from project root:

    pip install python-docx
    python scripts/export_coursework_docx.py

Reads docs/coursework_full_draft.md; writes reports/coursework_limbus_recommender_draft.docx.
Does NOT modify identity seed, recommender, or interim CSV data.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterator

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
except ImportError:
    print("Потрібно: pip install python-docx", file=sys.stderr)
    sys.exit(1)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MD_PATH = PROJECT_ROOT / "docs" / "coursework_full_draft.md"
OUT_PATH = PROJECT_ROOT / "reports" / "coursework_limbus_recommender_draft.docx"
REPORT_PATH = PROJECT_ROOT / "docs" / "coursework_docx_generation_report.md"

FONT_NAME = "Times New Roman"
FONT_SIZE_BODY = Pt(14)
FONT_SIZE_CODE = Pt(10)
LINE_SPACING = 1.5
FIRST_LINE_INDENT = Cm(1.25)

MARGIN_LEFT = Cm(2.5)
MARGIN_RIGHT = Cm(1.5)
MARGIN_TOP = Cm(2.0)
MARGIN_BOTTOM = Cm(2.0)

# Headings (normalized uppercase start) that begin a new page.
PAGE_BREAK_ON_HEADING: tuple[str, ...] = (
    "ЗАВДАННЯ",
    "АНОТАЦІЯ",
    "ЗМІСТ",
    "ПЕРЕЛІК СКОРОЧЕНЬ",
    "ВСТУП",
    "РОЗДІЛ 1",
    "РОЗДІЛ 2",
    "РОЗДІЛ 3",
    "РОЗДІЛ 4",
    "РОЗДІЛ 5",
    "РОЗДІЛ 6",
    "ВИСНОВКИ",
    "СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ",
    "ДОДАТКИ",
)

SKIP_SECTIONS = frozenset({"ТИТУЛЬНА СТОРІНКА"})

FIGURE_PLACEHOLDER_RE = re.compile(r"^\*\*\[Рисунок\s+.+\]\*\*", re.IGNORECASE)
TABLE_CAPTION_RE = re.compile(r"^\*\*Таблиця\s+.+\*\*", re.IGNORECASE)
APPENDIX_RE = re.compile(r"^\*\*Додаток\s+[А-ЯA-Z]", re.IGNORECASE)


def _set_document_defaults(doc: Document) -> None:
    section = doc.sections[0]
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    section.left_margin = MARGIN_LEFT
    section.right_margin = MARGIN_RIGHT
    section.top_margin = MARGIN_TOP
    section.bottom_margin = MARGIN_BOTTOM

    normal = doc.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = FONT_SIZE_BODY
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
    pf = normal.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = LINE_SPACING
    pf.first_line_indent = FIRST_LINE_INDENT
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.space_after = Pt(0)
    pf.space_before = Pt(0)

    for level, size in (("Heading 1", 14), ("Heading 2", 14), ("Heading 3", 14)):
        style = doc.styles[level]
        style.font.name = FONT_NAME
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
        hpf = style.paragraph_format
        hpf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        hpf.line_spacing = LINE_SPACING
        hpf.first_line_indent = Cm(0)
        hpf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        hpf.space_before = Pt(12)
        hpf.space_after = Pt(6)


def _add_page_break(doc: Document) -> None:
    doc.add_page_break()


def _add_title_page(doc: Document) -> None:
    lines = [
        "МІНІСТЕРСТВО ОСВІТИ І НАУКИ УКРАЇНИ",
        "ЧЕРНІВЕЦЬКИЙ НАЦІОНАЛЬНИЙ УНІВЕРСИТЕТ",
        "ІМЕНІ ЮРІЯ ФЕДЬКОВИЧА",
        "",
        "Навчально-науковий інститут фізико-технічних та комп’ютерних наук",
        "Кафедра комп’ютерних наук",
        "",
        "КУРСОВА РОБОТА",
        "",
        "на тему:",
        "«Розробка рекомендаційної системи для формування білдів у грі Limbus Company "
        "на основі аналізу ідентичностей, тегів ефектів та якості даних»",
        "",
        "Рівень вищої освіти: другий (магістерський)",
        "Спеціальність: Комп’ютерні науки",
        "",
        "Виконав:",
        "студент ___ курсу, групи ___",
        "[ПІБ СТУДЕНТА]",
        "",
        "Керівник:",
        "[ПІБ КЕРІВНИКА]",
        "",
        "Чернівці – 2026",
    ]
    for text in lines:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        p.paragraph_format.line_spacing = LINE_SPACING
        run = p.add_run(text)
        run.font.name = FONT_NAME
        run.font.size = FONT_SIZE_BODY
        run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
        if text == "КУРСОВА РОБОТА":
            run.bold = True


def _heading_needs_page_break(heading_text: str, level: int) -> bool:
    upper = heading_text.strip().upper()
    for key in PAGE_BREAK_ON_HEADING:
        if upper.startswith(key) or key in upper:
            return True
    if level == 1 and upper.startswith("РОЗДІЛ "):
        return True
    return False


def _parse_table_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def _is_table_separator(line: str) -> bool:
    s = line.strip().replace("|", "").replace(":", "").replace("-", "").strip()
    return s == "" and "|" in line and "-" in line


def _add_runs_with_inline_markup(paragraph, text: str, *, code_font: bool = False) -> None:
    """Parse **bold**, *italic*, and `code` fragments."""
    pattern = re.compile(r"(\*\*.+?\*\*|\*.+?\*|`[^`]+`)")
    pos = 0
    for m in pattern.finditer(text):
        if m.start() > pos:
            _add_run(paragraph, text[pos : m.start()], code_font=code_font)
        chunk = m.group(0)
        if chunk.startswith("**") and chunk.endswith("**"):
            _add_run(paragraph, chunk[2:-2], bold=True, code_font=code_font)
        elif chunk.startswith("*") and chunk.endswith("*"):
            _add_run(paragraph, chunk[1:-1], italic=True, code_font=code_font)
        elif chunk.startswith("`") and chunk.endswith("`"):
            _add_run(paragraph, chunk[1:-1], code_font=True)
        pos = m.end()
    if pos < len(text):
        _add_run(paragraph, text[pos:], code_font=code_font)


def _add_run(paragraph, text: str, *, bold: bool = False, italic: bool = False, code_font: bool = False) -> None:
    if not text:
        return
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    if code_font:
        run.font.name = "Courier New"
        run.font.size = FONT_SIZE_CODE
    else:
        run.font.name = FONT_NAME
        run.font.size = FONT_SIZE_BODY
    run._element.rPr.rFonts.set(qn("w:eastAsia"), run.font.name)


def _add_body_paragraph(doc: Document, text: str = "", *, center: bool = False, caption: bool = False) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = LINE_SPACING
    if center or caption:
        pf.first_line_indent = Cm(0)
        pf.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    else:
        pf.first_line_indent = FIRST_LINE_INDENT
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if text:
        _add_runs_with_inline_markup(p, text)
    return p


def _add_heading(doc: Document, text: str, level: int, *, page_break: bool) -> None:
    if page_break:
        _add_page_break(doc)
    clean = text.strip()
    style = f"Heading {min(level, 3)}"
    p = doc.add_paragraph(style=style)
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run(clean)
    run.font.name = FONT_NAME
    run.font.size = FONT_SIZE_BODY
    run.bold = True


def _add_code_block(doc: Document, lines: list[str]) -> None:
    for line in lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Cm(1.0)
        pf.left_indent = Cm(0.5)
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
        pf.line_spacing = 1.0
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(line)
        run.font.name = "Courier New"
        run.font.size = FONT_SIZE_CODE


def _add_figure_placeholder(doc: Document, line: str) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = LINE_SPACING
    run = p.add_run(line.strip("* "))
    run.font.name = FONT_NAME
    run.font.size = FONT_SIZE_BODY
    run.italic = True
    run.bold = True


def _add_word_table(doc: Document, rows: list[list[str]]) -> None:
    if not rows:
        return
    ncols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncols)
    table.style = "Table Grid"
    for i, row in enumerate(rows):
        for j in range(ncols):
            cell_text = row[j] if j < len(row) else ""
            cell = table.rows[i].cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            _add_runs_with_inline_markup(p, cell_text)
            for run in p.runs:
                if run.font.name != "Courier New":
                    run.font.name = FONT_NAME
                    run.font.size = Pt(12)


def _iter_md_blocks(lines: list[str]) -> Iterator[tuple[str, object]]:
    """Yield ('heading', (level, text)), ('para', str), ('table', rows), ('code', lines), ('hr', None)."""
    i = 0
    n = len(lines)
    skip_section = False

    while i < n:
        raw = lines[i]
        line = raw.rstrip("\n\r")

        if line.strip() == "---":
            i += 1
            continue

        if line.startswith("```"):
            i += 1
            code_lines: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i].rstrip("\n\r"))
                i += 1
            if i < n:
                i += 1
            yield ("code", code_lines)
            continue

        if line.startswith("|") and "|" in line[1:]:
            table_rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                if not _is_table_separator(lines[i]):
                    table_rows.append(_parse_table_row(lines[i]))
                i += 1
            yield ("table", table_rows)
            continue

        if line.startswith("#"):
            hashes = len(line) - len(line.lstrip("#"))
            text = line.lstrip("#").strip()
            upper = text.upper()
            if upper in SKIP_SECTIONS:
                skip_section = True
                i += 1
                continue
            if skip_section and hashes <= 2:
                skip_section = False
            if skip_section:
                i += 1
                continue
            yield ("heading", (hashes, text))
            i += 1
            continue

        if skip_section:
            i += 1
            continue

        if line.strip().startswith("\\[") or line.strip() == "\\]":
            math_lines = [line.strip()]
            i += 1
            while i < n and not lines[i].strip().endswith("\\]"):
                math_lines.append(lines[i].rstrip("\n\r"))
                i += 1
            if i < n:
                math_lines.append(lines[i].rstrip("\n\r"))
                i += 1
            yield ("code", math_lines)
            continue

        if not line.strip():
            i += 1
            continue

        if FIGURE_PLACEHOLDER_RE.match(line.strip()):
            yield ("figure", line.strip())
            i += 1
            # optional italic description on next line
            if i < n and lines[i].strip().startswith("*") and not lines[i].strip().startswith("**"):
                yield ("para", lines[i].strip().strip("*"))
                i += 1
            continue

        if TABLE_CAPTION_RE.match(line.strip()) or APPENDIX_RE.match(line.strip()):
            yield ("caption", line.strip().strip("*"))
            i += 1
            continue

        # Skip duplicate document title and draft meta (title page covers these)
        if i < 5 and (
            line.startswith("# РОЗРОБКА")
            or "Чернетка пояснювальної" in line
            or "Для верстки в Microsoft Word" in line
        ):
            i += 1
            continue

        yield ("para", line)
        i += 1


def build_document(md_path: Path) -> tuple[Document, dict]:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    doc = Document()
    _set_document_defaults(doc)
    _add_title_page(doc)

    stats = {
        "paragraphs": 0,
        "tables": 0,
        "headings": 0,
        "code_blocks": 0,
        "figure_placeholders": 0,
        "placeholders": [],
    }

    content_started = False

    for kind, payload in _iter_md_blocks(lines):
        if kind == "heading":
            level, heading_text = payload
            page_break = _heading_needs_page_break(heading_text, level)
            if not content_started or page_break:
                _add_page_break(doc)
            content_started = True
            _add_heading(doc, heading_text, level, page_break=False)
            stats["headings"] += 1
            if "[" in heading_text and "]" in heading_text:
                stats["placeholders"].append(heading_text)

        elif kind == "para":
            _add_body_paragraph(doc, payload)
            stats["paragraphs"] += 1
            if payload.strip().startswith("*[") or "[ПІБ" in payload or "PLACEHOLDER" in payload.upper():
                stats["placeholders"].append(payload[:120])

        elif kind == "caption":
            if APPENDIX_RE.match(payload):
                _add_page_break(doc)
            p = _add_body_paragraph(doc, payload.strip("*"))
            p.paragraph_format.first_line_indent = Cm(0)
            for run in p.runs:
                run.bold = True
            stats["paragraphs"] += 1
            if "Додаток" in payload:
                stats["placeholders"].append(payload[:80])

        elif kind == "table":
            _add_word_table(doc, payload)
            stats["tables"] += 1

        elif kind == "code":
            _add_code_block(doc, payload)
            stats["code_blocks"] += 1
            stats["paragraphs"] += len(payload)

        elif kind == "figure":
            _add_figure_placeholder(doc, payload)
            stats["figure_placeholders"] += 1
            stats["placeholders"].append(payload)

    return doc, stats


def _collect_known_placeholders(md_text: str) -> list[str]:
    found: list[str] = []
    patterns = [
        r"\[ПІБ СТУДЕНТА\]",
        r"\[ПІБ КЕРІВНИКА\]",
        r"студент ___ курсу",
        r"\*\[Заповнити",
        r"\*\[Вставити",
        r"\*\[Оновити",
        r"\*\[Рисунок\s+[\d.]+\s+—",
        r"PLACEHOLDER",
    ]
    for pat in patterns:
        for m in re.finditer(pat, md_text, re.IGNORECASE):
            snippet = md_text[max(0, m.start() - 10) : m.end() + 40].replace("\n", " ")
            if snippet not in found:
                found.append(snippet[:100])
    return found


def write_generation_report(stats: dict, placeholders: list[str]) -> None:
    lines = [
        "# Звіт генерації DOCX (MVP 0.8.2)",
        "",
        "## Вихідний файл",
        "",
        f"- **Шлях:** `{OUT_PATH.relative_to(PROJECT_ROOT).as_posix()}`",
        f"- **Джерело Markdown:** `{MD_PATH.relative_to(PROJECT_ROOT).as_posix()}`",
        f"- **Скрипт:** `scripts/export_coursework_docx.py`",
        "",
        "## Статистика документа",
        "",
        f"| Показник | Значення |",
        f"|----------|----------|",
        f"| Абзаців основного тексту (орієнт.) | {stats['paragraphs']} |",
        f"| Таблиць Word | {stats['tables']} |",
        f"| Заголовків | {stats['headings']} |",
        f"| Placeholder рисунків | {stats['figure_placeholders']} |",
        f"| Блоків коду (Courier 10 pt) | {stats['code_blocks']} |",
        "",
        "## Застосоване форматування",
        "",
        "| Параметр | Значення |",
        "|----------|----------|",
        "| Формат сторінки | A4 (21,0 × 29,7 см) |",
        "| Шрифт основного тексту | Times New Roman, 14 pt |",
        "| Міжрядковий інтервал | 1,5 |",
        "| Поля | ліве 25 мм, праве 15 мм, верх/низ 20 мм |",
        "| Абзацний відступ | 1,25 см |",
        "| Вирівнювання | по ширині (титул — по центру) |",
        "| Код | Courier New, 10 pt, одинарний інтервал |",
        "| Розриви сторінок | перед АНОТАЦІЯ, ЗМІСТ, ПЕРЕЛІК СКОРОЧЕНЬ, ВСТУП, РОЗДІЛ 1–6, ВИСНОВКИ, ДЖЕРЕЛА, ДОДАТКИ; кожен Додаток А–Е |",
        "",
        "## Placeholder-и, що залишились",
        "",
    ]
    for item in placeholders[:30]:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "## Розділи для ручного рев’ю",
            "",
            "- Титульна сторінка: ПІБ, курс, група, керівник",
            "- Завдання на курсову (офіційний текст)",
            "- Зміст: вставити поле TOC у Word і оновити номери сторінок",
            "- Рисунки 1.1–6.1: замінити текстові placeholder-и на PNG (див. `coursework_figures_plan.md`)",
            "- Формула score(i,p) у § 1.1.2: перевести в редактор рівнянь Word",
            "- Список джерел: оформлення за ДСТУ",
            "- Додатки А–Е: вставити повні CSV / лістинги згідно `coursework_word_export_notes.md`",
            "- Блок команд у § 4.1: за бажанням перенести повністю в Додаток Д",
            "",
            "## Підтвердження цілісності даних",
            "",
            "- `data/interim/identities_seed.csv` — **не змінювався**",
            "- `data/interim/identities_seed_auto.csv` — **не змінювався**",
            "- Код рекомендера (`src/recommender/*`) — **не змінювався**",
            "- Згенеровані CSV у `data/interim/` — **не змінювались**",
            "",
        ]
    )
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    if not MD_PATH.is_file():
        print(f"Не знайдено: {MD_PATH}", file=sys.stderr)
        return 1

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    md_text = MD_PATH.read_text(encoding="utf-8")
    doc, stats = build_document(MD_PATH)
    doc.save(OUT_PATH)

    placeholders = _collect_known_placeholders(md_text)
    stats["placeholders"] = placeholders
    write_generation_report(stats, placeholders)

    print("MVP 0.8.2 — експорт coursework DOCX")
    print(f"  Джерело: {MD_PATH.relative_to(PROJECT_ROOT)}")
    print(f"  Результат: {OUT_PATH.relative_to(PROJECT_ROOT)}")
    print(f"  Звіт: {REPORT_PATH.relative_to(PROJECT_ROOT)}")
    print(f"  Абзаців (орієнт.): {stats['paragraphs']}")
    print(f"  Таблиць: {stats['tables']}")
    print(f"  Заголовків: {stats['headings']}")
    print(f"  Placeholder рисунків: {stats['figure_placeholders']}")
    print(f"  Блоків коду: {stats['code_blocks']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
