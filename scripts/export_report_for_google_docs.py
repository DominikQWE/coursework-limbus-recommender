"""
Export coursework report for Google Docs workflow.

Run from project root:
    python scripts/export_report_for_google_docs.py

Outputs:
- reports/coursework_limbus_report_google_docs_ready.md
- reports/coursework_limbus_report_google_docs_ready.html
- reports/coursework_limbus_report_google_docs_ready.docx (if python-docx available)
- reports/google_docs_import_instruction.md
- reports/export_google_docs_report.log
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORTS = PROJECT_ROOT / "reports"
DEFENSE = PROJECT_ROOT / "defense_artifacts"
TABLES = DEFENSE / "tables"
FIGURES = DEFENSE / "figures"

BASE_MD = PROJECT_ROOT / "docs" / "coursework_report_final_draft.md"
OUT_MD = REPORTS / "coursework_limbus_report_google_docs_ready.md"
OUT_HTML = REPORTS / "coursework_limbus_report_google_docs_ready.html"
OUT_DOCX = REPORTS / "coursework_limbus_report_google_docs_ready.docx"
INSTRUCTION = REPORTS / "google_docs_import_instruction.md"
LOG_PATH = REPORTS / "export_google_docs_report.log"

FIGURES = [
    ("identity_verification_distribution.png", "Рисунок 1 — Розподіл verified/unverified Identity"),
    ("audit_issues_summary.png", "Рисунок 2 — Розподіл audit issues за severity"),
    ("build_profile_proxy_scores.png", "Рисунок 3 — Proxy score за build profile"),
    ("proxy_ml_model_comparison.png", "Рисунок 4 — Порівняння ML-моделей на proxy-score"),
]


def log(msg: str, lines: list[str]) -> None:
    lines.append(msg)
    print(msg)


def read_text(path: Path) -> str:
    if not path.is_file():
        return f"<!-- missing: {path} -->\n"
    return path.read_text(encoding="utf-8")


def replace_section(md: str, heading: str, new_body: str) -> str:
    """Replace content from `heading` until the next ## or # heading."""
    pattern = rf"({re.escape(heading)}\n)(.*?)(?=\n## |\n# |\Z)"
    return re.sub(pattern, rf"\1{new_body}\n", md, count=1, flags=re.DOTALL)


def md_table_to_markdown(table_md: str) -> str:
    lines = [ln.strip() for ln in table_md.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if len(lines) < 2:
        return table_md
    header_line = lines[0]
    if not header_line.startswith("|"):
        return table_md
    headers = [h.strip() for h in header_line.strip("|").split("|") if h.strip()]
    rows: list[list[str]] = []
    for line in lines[2:]:
        if not line.startswith("|"):
            continue
        if re.match(r"^\|\s*[-:]+\s*\|", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and any(cells):
            rows.append(cells)
    if not rows:
        return table_md
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out) + "\n"


def build_google_docs_markdown() -> str:
    base = read_text(BASE_MD)
    business = read_text(TABLES / "business_to_ml_objectives.md")
    ml_canvas = read_text(TABLES / "ml_canvas.md")
    dataset_q = read_text(TABLES / "dataset_quality_summary.md")
    eval_sum = read_text(TABLES / "evaluation_summary.md")
    proxy_ml = read_text(TABLES / "proxy_ml_experiment_results.md")
    deploy = read_text(TABLES / "deployment_commands.md")
    structure = read_text(TABLES / "project_structure_summary.md")
    monitoring = read_text(TABLES / "monitoring_plan.md")

    profile_text = (
        "Профілі з найвищим proxy-score: tremor (87.58), bleed (86.29), rupture (85.22). "
        "Найнижчий — sinking (69.76). Середній proxy-score: 79.78. "
        "Це внутрішня proxy-оцінка для порівняння команд у межах MVP, а не supervised accuracy.\n\n"
        "| Profile | Proxy score | Коментар |\n"
        "| --- | --- | --- |\n"
        "| tremor | 87.58 | повне core, другорядні теги |\n"
        "| bleed | 86.29 | повне core, другорядні теги |\n"
        "| rupture | 85.22 | повне core, Heishou механіки |\n"
        "| burn | 78.87 | повне core burn |\n"
        "| charge | 76.51 | sin/ego proxy |\n"
        "| poise | 74.24 | core poise |\n"
        "| sinking | 69.76 | часткове core (50%) |\n\n"
        + md_table_to_markdown(eval_sum)
    )

    base = replace_section(
        base,
        "## 1.1 Business objective -> ML objective",
        md_table_to_markdown(business),
    )
    base = replace_section(
        base,
        "## 1.3 Data quality / EDA",
        md_table_to_markdown(dataset_q)
        + "\n\nЗафіксований аудит quality issues; passive uncertainty враховується у штрафах.",
    )
    base = replace_section(
        base,
        "## 4.2 Результати по профілях (best proxy)",
        profile_text,
    )
    base = replace_section(
        base,
        "## 4.3 Machine Learning Canvas",
        md_table_to_markdown(ml_canvas),
    )
    proxy_section = (
        "## 4.4 ML approximation (proxy-score experiment)\n\n"
        "Додатковий експеримент наближує proxy-score за team-level features. "
        "Це не supervised-модель на реальній бойовій ефективності.\n\n"
        + md_table_to_markdown(proxy_ml)
        + "\n"
    )
    if "## 4.4 ML approximation" not in base:
        base = base.replace("# РОЗДІЛ 5. РОЗГОРТАННЯ MVP", proxy_section + "\n# РОЗДІЛ 5. РОЗГОРТАННЯ MVP")
    base = replace_section(
        base,
        "## 5.2 Deployment commands",
        md_table_to_markdown(deploy),
    )
    base = replace_section(
        base,
        "## 6.1 Monitoring plan",
        md_table_to_markdown(monitoring),
    )
    appendix_extra = (
        "\n\n## Додаток А — структура проєкту\n\n"
        + md_table_to_markdown(structure)
        + "\n\n## Додаток Б — proxy ML experiment\n\n"
        + md_table_to_markdown(proxy_ml)
    )
    base = base.replace("# ДОДАТКИ", "# ДОДАТКИ" + appendix_extra)

    figures_block = "\n## Ілюстрації\n\n"
    for idx, (fname, caption) in enumerate(FIGURES, start=1):
        figures_block += (
            f"![{caption}](../defense_artifacts/figures/{fname})\n\n"
            f"*{caption}*\n\n"
        )
    base = base.replace("# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ", figures_block + "# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ")

    header = (
        "# РОЗРОБКА РЕКОМЕНДАЦІЙНОЇ СИСТЕМИ ДЛЯ ФОРМУВАННЯ БІЛДІВ У LIMBUS COMPANY\n\n"
        "*(Версія для Google Docs — coursework_limbus_report_google_docs_ready)*\n\n"
    )
    return header + base


def markdown_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    in_code = False
    in_table = False
    table_rows: list[str] = []

    def flush_table() -> None:
        nonlocal table_rows, in_table
        if not table_rows:
            return
        out.append('<table class="data-table">')
        for i, row in enumerate(table_rows):
            tag = "th" if i == 0 else "td"
            out.append("<tr>")
            for cell in row:
                out.append(f"<{tag}>{html.escape(cell)}</{tag}>")
            out.append("</tr>")
        out.append("</table>")
        table_rows = []
        in_table = False

    for line in lines:
        raw = line.rstrip()
        if raw.startswith("```"):
            in_code = not in_code
            out.append(f"<pre><code>{html.escape(raw)}</code></pre>")
            continue
        if raw.startswith("|") and "|" in raw:
            if re.match(r"^\|\s*[-:]+\s*\|", raw):
                continue
            if not in_table:
                in_table = True
            table_rows.append([c.strip() for c in raw.strip("|").split("|")])
            continue
        if in_table and raw == "":
            flush_table()
            continue
        if in_table:
            flush_table()

        if raw.startswith("### "):
            flush_table()
            out.append(f"<h3>{html.escape(raw[4:].strip())}</h3>")
            continue
        if raw.startswith("## "):
            flush_table()
            out.append(f"<h2>{html.escape(raw[3:].strip())}</h2>")
            continue
        if raw.startswith("# "):
            flush_table()
            out.append(f"<h1>{html.escape(raw[2:].strip())}</h1>")
            continue
        if raw.startswith("!["):
            m = re.match(r"!\[(.*?)\]\((.*?)\)", raw)
            if m:
                alt, src = m.group(1), m.group(2)
                if src.endswith(".png"):
                    out.append(
                        f'<figure><img src="{html.escape(src)}" alt="{html.escape(alt)}">'
                        f"<figcaption>{html.escape(alt)}</figcaption></figure>"
                    )
                else:
                    out.append(f'<p><a href="{html.escape(src)}">{html.escape(alt)}</a></p>')
            continue
        if raw.startswith("*") and raw.endswith("*"):
            flush_table()
            out.append(f"<p><em>{html.escape(raw.strip('*'))}</em></p>")
            continue
        if raw.strip() == "---":
            out.append("<hr>")
            continue
        if raw.strip():
            flush_table()
            out.append(f"<p>{html.escape(raw)}</p>")
        else:
            out.append("<br>")

    body = "\n".join(out)
    css = """
body { font-family: "Times New Roman", Times, serif; font-size: 14pt; line-height: 1.5; color: #000; max-width: 17cm; margin: 0 auto; }
h1 { font-size: 18pt; font-weight: bold; margin-top: 1.2em; margin-bottom: 0.6em; }
h2 { font-size: 16pt; font-weight: bold; margin-top: 1.1em; margin-bottom: 0.5em; }
h3 { font-size: 14pt; font-weight: bold; margin-top: 0.8em; margin-bottom: 0.4em; }
p { text-align: justify; margin: 0.4em 0; text-indent: 1.25cm; }
p:first-of-type, h1 + p, h2 + p, h3 + p { text-indent: 0; }
table.data-table { width: 100%; border-collapse: collapse; margin: 0.8em 0; font-size: 13pt; }
table.data-table th, table.data-table td { border: 1px solid #333; padding: 6px 8px; vertical-align: top; }
table.data-table th { background: #f2f2f2; font-weight: bold; text-align: center; }
figure { margin: 1em 0; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; height: auto; border: 1px solid #ccc; }
figcaption { font-size: 12pt; font-style: italic; margin-top: 0.4em; }
pre { background: #f8f8f8; padding: 8px; border: 1px solid #ddd; overflow-x: auto; }
code { font-family: Consolas, monospace; font-size: 11pt; }
"""
    return f"<!DOCTYPE html>\n<html lang=\"uk\">\n<head>\n<meta charset=\"utf-8\">\n<title>Курсова робота — Limbus recommender</title>\n<style>{css}</style>\n</head>\n<body>\n{body}\n</body>\n</html>"


def try_create_docx(md: str) -> tuple[bool, str]:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
        from docx.shared import Cm, Pt
    except ImportError:
        return False, "python-docx not installed"

    doc = Document()
    section = doc.sections[0]
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(1.5)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(14)
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.first_line_indent = Cm(1.25)

    for line in md.splitlines():
        raw = line.rstrip()
        if not raw:
            doc.add_paragraph("")
            continue
        if raw.startswith("# "):
            p = doc.add_paragraph(raw[2:].strip())
            p.runs[0].bold = True
            p.runs[0].font.size = Pt(18)
            continue
        if raw.startswith("## "):
            p = doc.add_paragraph(raw[3:].strip())
            p.runs[0].bold = True
            p.runs[0].font.size = Pt(16)
            continue
        if raw.startswith("### "):
            p = doc.add_paragraph(raw[4:].strip())
            p.runs[0].bold = True
            continue
        if raw.startswith("|"):
            # skip complex table parsing in quick docx path
            doc.add_paragraph(raw)
            continue
        if raw.startswith("!["):
            m = re.match(r"!\[(.*?)\]\((.*?)\)", raw)
            if m and m.group(2).endswith(".png"):
                img_path = PROJECT_ROOT / m.group(2).replace("/", "\\")
                if img_path.is_file():
                    doc.add_picture(str(img_path), width=Cm(14))
                    cap = doc.add_paragraph(m.group(1))
                    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    cap.runs[0].italic = True
            continue
        p = doc.add_paragraph(raw)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    doc.save(OUT_DOCX)
    return True, str(OUT_DOCX)


def write_instruction() -> None:
    text = """# Інструкція: імпорт звіту в Google Docs (без Microsoft Word)

## Кроки

1. Відкрити у браузері файл `reports/coursework_limbus_report_google_docs_ready.html`.
2. Виділити весь вміст сторінки: `Ctrl+A`.
3. Скопіювати: `Ctrl+C`.
4. Відкрити Google Docs (новий документ) і вставити: `Ctrl+V`.
5. Перевірити, чи підтягнулися таблиці й рисунки.
6. Якщо рисунки не підтягнулися — вставити їх вручну з `defense_artifacts/figures/`:
   - `identity_verification_distribution.png`
   - `audit_issues_summary.png`
   - `build_profile_proxy_scores.png`
   - `proxy_ml_model_comparison.png`
7. У Google Docs виставити:
   - шрифт Times New Roman, 14 pt;
   - міжрядковий інтервал 1.5;
   - поля: 2.5 см зліва, 1.5 см справа, 2 см зверху/знизу;
   - нумерацію сторінок;
   - оновити зміст (Insert -> Table of contents).

## Альтернатива

- Markdown-джерело: `reports/coursework_limbus_report_google_docs_ready.md`
- DOCX (якщо є Word/LibreOffice): `reports/coursework_limbus_report_google_docs_ready.docx`

Повторна генерація:

```bash
python scripts/export_report_for_google_docs.py
```

## Позиціонування на захисті

- data-centric ML MVP
- rule-based baseline
- proxy-score (не ground truth)
- ML approximation (додатковий експеримент)
- foundation for Learning-to-Rank

Не стверджувати: «supervised-модель на реальних оцінках білдів» або «гарантовано оптимальна команда».
"""
    INSTRUCTION.write_text(text, encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    logs: list[str] = []
    REPORTS.mkdir(parents=True, exist_ok=True)

    md_content = build_google_docs_markdown()
    OUT_MD.write_text(md_content, encoding="utf-8")
    log(f"Created: {OUT_MD}", logs)

    html_content = markdown_to_html(md_content)
    OUT_HTML.write_text(html_content, encoding="utf-8")
    log(f"Created: {OUT_HTML}", logs)

    ok_docx, docx_msg = try_create_docx(md_content)
    if ok_docx:
        log(f"Created DOCX: {docx_msg}", logs)
    else:
        log(f"DOCX warning: {docx_msg}", logs)

    write_instruction()
    log(f"Created: {INSTRUCTION}", logs)

    LOG_PATH.write_text("\n".join(logs) + "\n", encoding="utf-8")

    print("\n=== Export for Google Docs completed ===")
    for line in logs:
        print(line)
    print("\nOpen in browser for Google Docs:")
    print(f"  {OUT_HTML}")
    print("\nMarkdown source:")
    print(f"  {OUT_MD}")
    print("\nStudent manual steps:")
    print(f"  {INSTRUCTION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())