"""
Export final coursework report for Google Docs / DOCX.

Run: python scripts/export_final_report_for_google_docs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import re

from export_report_for_google_docs import (  # noqa: E402
    log,
    markdown_to_html,
    read_text,
    try_create_docx,
)
REPORTS = PROJECT_ROOT / "reports"
DEFENSE = PROJECT_ROOT / "defense_artifacts"
TABLES = DEFENSE / "tables"
FIGURES = DEFENSE / "figures"

BASE_MD = PROJECT_ROOT / "docs" / "coursework_report_final_draft.md"
OUT_MD = REPORTS / "coursework_limbus_final_report_google_docs_ready.md"
OUT_HTML = REPORTS / "coursework_limbus_final_report_google_docs_ready.html"
OUT_DOCX = REPORTS / "coursework_limbus_final_report_updated.docx"
INSTRUCTION = REPORTS / "google_docs_final_import_instruction.md"
LOG_PATH = REPORTS / "export_final_report.log"


def build_final_markdown() -> str:
    base = read_text(BASE_MD)
    inserts = [
        ("## 4.2 Результати по профілях (best proxy)", read_text(TABLES / "evaluation_summary.md")),
        ("## 4.5 Фінальна порівняльна таблиця моделей", read_text(TABLES / "final_model_comparison.md")),
        ("## 4.3 Expert-labeled evaluation", read_text(TABLES / "few_shot_ml_results.md")),
        ("## 1.4 Зовнішні джерела", read_text(TABLES / "external_tier_validation_summary.md")),
    ]
    for heading, body in inserts:
        if body.strip() and heading in base:
            pattern = rf"({re.escape(heading)}\n)(.*?)(?=\n## |\n# |\Z)"

            def _repl(m: re.Match[str], b: str = body) -> str:
                return m.group(1) + b + "\n"

            base = re.sub(pattern, _repl, base, count=1, flags=re.DOTALL)

    figures_block = "\n## Ілюстрації\n\n"
    for fname, caption in [
        ("build_profile_proxy_scores.png", "Рисунок — Proxy score за build profile (rule-based baseline)"),
        ("few_shot_model_comparison.png", "Рисунок — Few-shot ML (CV MAE)"),
        (
            "active_learning_curve.png",
            "Рисунок 3.2 – Порівняння QBC та випадкового добору в active learning симуляції",
        ),
        ("identity_verification_distribution.png", "Рисунок — Розподіл verified/unverified"),
    ]:
        if (FIGURES / fname).is_file():
            figures_block += (
                f"![{caption}](../defense_artifacts/figures/{fname})\n\n*{caption}*\n\n"
            )

    if "# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ" in base:
        base = base.replace("# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ", figures_block + "# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ")

    header = (
        "# РОЗРОБКА РЕКОМЕНДАЦІЙНОЇ СИСТЕМИ ДЛЯ ФОРМУВАННЯ БІЛДІВ У LIMBUS COMPANY\n\n"
        "*(Фінальна версія звіту — coursework_limbus_final_report)*\n\n"
    )
    return header + base


def write_instruction() -> None:
    INSTRUCTION.write_text(
        """# Фінальний імпорт у Google Docs

1. Відкрити `reports/coursework_limbus_final_report_google_docs_ready.html` у браузері.
2. `Ctrl+A` → `Ctrl+C` → вставити в Google Docs (`Ctrl+V`).
3. Перевірити таблиці та рисунки з `defense_artifacts/figures/`.
4. Формат: Times New Roman 14, інтервал 1.5, поля 2.5 / 1.5 / 2 / 2 см.
5. Оновити зміст і нумерацію сторінок.

Альтернатива: `reports/coursework_limbus_final_report_updated.docx` (якщо згенеровано).

Повторна генерація: `python scripts/export_final_report_for_google_docs.py`
""",
        encoding="utf-8",
    )


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    logs: list[str] = []
    REPORTS.mkdir(parents=True, exist_ok=True)

    md = build_final_markdown()
    OUT_MD.write_text(md, encoding="utf-8")
    log(f"Created: {OUT_MD}", logs)

    html = markdown_to_html(md)
    OUT_HTML.write_text(html, encoding="utf-8")
    log(f"Created: {OUT_HTML}", logs)

    # Patch OUT_DOCX in try_create_docx by temporarily swapping global in module
    import export_report_for_google_docs as erg

    erg.OUT_DOCX = OUT_DOCX
    ok, msg = try_create_docx(md)
    if ok:
        log(f"Created DOCX: {msg}", logs)
    else:
        log(f"DOCX warning: {msg}", logs)

    write_instruction()
    log(f"Created: {INSTRUCTION}", logs)
    LOG_PATH.write_text("\n".join(logs) + "\n", encoding="utf-8")

    print("=== Final report export done ===")
    for line in logs:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
