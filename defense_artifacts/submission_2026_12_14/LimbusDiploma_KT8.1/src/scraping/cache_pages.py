from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Iterable

import requests


# Цей модуль призначений тільки для обережного ручного використання.
# Він НЕ запускає масовий обхід сайту і НЕ виконується автоматично при імпорті.
# Ідея MVP 0.5: спочатку безпечно закешувати окремі HTML-сторінки, а вже потім парсити їх локально.

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache" / "html"
DEFAULT_HEADERS = {
    "User-Agent": "coursework-limbus-recommender/0.5 (educational project, respectful caching)",
    "Accept": "text/html,application/xhtml+xml",
}


def _safe_filename_from_url(url: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", url).strip("_").lower()
    return f"{safe[:120]}.html"


def cache_single_page(
    url: str,
    output_filename: str | None = None,
    delay_seconds: float = 1.5,
    timeout_seconds: float = 10.0,
) -> Path:
    """Завантажує одну сторінку й зберігає HTML у data/cache/html/.

    Важливо:
    - функція зроблена для точкового ручного запуску;
    - містить timeout і ввічливу затримку;
    - не призначена для високочастотного завантаження.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    response = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout_seconds)
    response.raise_for_status()

    filename = output_filename or _safe_filename_from_url(url)
    output_path = CACHE_DIR / filename
    output_path.write_text(response.text, encoding="utf-8")

    if delay_seconds > 0:
        time.sleep(delay_seconds)

    return output_path


def cache_pages_manually(
    urls: Iterable[str],
    delay_seconds: float = 2.0,
    timeout_seconds: float = 10.0,
) -> list[Path]:
    """Кешує невеликий список URL у ручному режимі.

    Функція навмисно проста: проходить список один раз без рекурсії, без черги і без crawling.
    """
    saved_paths: list[Path] = []
    for url in urls:
        saved = cache_single_page(
            url=url,
            delay_seconds=delay_seconds,
            timeout_seconds=timeout_seconds,
        )
        saved_paths.append(saved)
    return saved_paths

