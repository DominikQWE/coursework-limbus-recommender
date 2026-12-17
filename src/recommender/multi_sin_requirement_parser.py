import unicodedata
import re

from bs4 import BeautifulSoup
from bs4.element import Tag


SIN_PATTERN = re.compile(
    r"^LcbSin(Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)\.png$",
    re.IGNORECASE,
)

NUMBER_PATTERN = re.compile(
    r"^(\d+)(?:\s+(Owned|Res|Resonance))?$",
    re.IGNORECASE,
)

def normalize_passive_name(value: str) -> str:
    """Normalize passive names for reliable HTML matching."""
    normalized = unicodedata.normalize("NFKC", str(value))
    return " ".join(normalized.casefold().split())

def extract_multi_sin_requirement(
    html: str,
    passive_name: str,
) -> dict | None:

    soup = BeautifulSoup(html, "html.parser")

    for text_node in soup.find_all(string=True):
        if normalize_passive_name(text_node.strip()) != normalize_passive_name(passive_name):
            continue

        container = text_node.parent

        while isinstance(container, Tag):
            icons = [
                img
                for img in container.find_all("img")
                if SIN_PATTERN.fullmatch(img.get("alt", ""))
            ]

            if icons:
                break

            container = container.parent

        if not isinstance(container, Tag):
            continue

        requirements = []
        current_sin = None
        pending_amount = None
        activation_type = None

        for child in container.children:
            if not isinstance(child, Tag):
                continue

            if child.name == "br":
                break

            if child.name == "img":
                match = SIN_PATTERN.fullmatch(
                    child.get("alt", "")
                )

                if match:
                    current_sin = match.group(1).capitalize()

            else:
                text = child.get_text(" ", strip=True)

                match = NUMBER_PATTERN.fullmatch(text)

                if match and current_sin:
                    amount = int(match.group(1))
                    kind = match.group(2)

                    requirements.append({
                        "sin": current_sin,
                        "amount": amount,
                    })

                    current_sin = None

                    if kind:
                        activation_type = kind.lower()

        if not requirements:
            continue

        return {
            "passive_name": passive_name,
            "requirements": requirements,
            "activation_type": activation_type,
            "logical_operator": "unknown",
        }

    return None
