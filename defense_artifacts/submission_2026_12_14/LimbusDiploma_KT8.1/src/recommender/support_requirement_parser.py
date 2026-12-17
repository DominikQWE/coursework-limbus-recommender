import re
from typing import Any

from bs4 import BeautifulSoup

SIN_PATTERN = re.compile(
    r"^LcbSin(Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)\.png$",
    re.IGNORECASE,
)

REQUIREMENT_PATTERN = re.compile(
    r"\b(\d+)\s+(Owned|Res)\b",
    re.IGNORECASE,
)


def extract_support_requirement_from_html(
    html: str,
    passive_name: str,
) -> dict[str, Any] | None:
    """
    Extract support passive requirement from an HTML fragment.

    Expected output example:
    {
        "passive_name": "Nightly Stroll",
        "sin": "Pride",
        "amount": 3,
        "type": "owned",
        "requirement_text": "3 Pride owned",
    }
    """
    soup = BeautifulSoup(html, "html.parser")

    for container in soup.find_all("div"):
        container_text = container.get_text(" ", strip=True)

        if passive_name not in container_text:
            continue

        sin_icons: list[str] = []

        for img in container.find_all("img"):
            alt = str(img.get("alt", "")).strip()
            match = SIN_PATTERN.fullmatch(alt)
            if match:
                sin_icons.append(match.group(1).capitalize())

        if len(sin_icons) != 1:
            continue

        requirement = REQUIREMENT_PATTERN.search(container_text)
        if not requirement:
            continue

        amount = int(requirement.group(1))
        req_type = requirement.group(2).lower()
        sin_name = sin_icons[0]

        return {
            "passive_name": passive_name,
            "sin": sin_name,
            "amount": amount,
            "type": req_type,
            "requirement_text": f"{amount} {sin_name} {req_type}",
        }

    return None