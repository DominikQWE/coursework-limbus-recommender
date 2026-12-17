
import re

from bs4 import BeautifulSoup


SIN_PATTERN = re.compile(
    r"^LcbSin(Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)\.png$",
    re.IGNORECASE,
)


REQUIREMENT_PATTERN = re.compile(
    r"\b(\d+)\s+(Owned|Res)\b",
    re.IGNORECASE,
)


def extract_support_requirement(
    html: str,
    passive_name: str,
) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")

    for container in soup.find_all("div"):
        direct_text = container.get_text(
            " ",
            strip=True,
        )

        if passive_name not in direct_text:
            continue

        sin_icons = []

        for img in container.find_all("img"):
            alt = str(img.get("alt", "")).strip()
            match = SIN_PATTERN.fullmatch(alt)

            if match:
                sin_icons.append(match.group(1).capitalize())

        if len(sin_icons) != 1:
            continue

        requirement = REQUIREMENT_PATTERN.search(
            direct_text
        )

        if requirement:
            return {
                "passive_name": passive_name,
                "sin": sin_icons[0],
                "amount": int(requirement.group(1)),
                "type": requirement.group(2).lower(),
            }

    return None



def main():
    from pathlib import Path

    html_path = Path("tests/fixtures/nightly_stroll.html")

    html = html_path.read_text(encoding="utf-8")

    result = extract_support_requirement(
        html,
        "Nightly Stroll",
    )

    print("=== Real HTML Test ===")
    print("Parsed Support Passive:", result)

    assert result is not None, "Не вдалося знайти умову"

    assert result["sin"] == "Pride"
    assert result["amount"] == 3
    assert result["type"] == "owned"

    print("TEST PASSED")
if __name__ == "__main__":
    main()