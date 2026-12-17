
import re

from bs4 import BeautifulSoup


SIN_ICON_PATTERN = re.compile(
    r"^LcbSin(Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)\.png$",
    flags=re.IGNORECASE,
)


def extract_sin_from_icon(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")

    for img in soup.find_all("img"):
        alt = str(img.get("alt", "")).strip()
        match = SIN_ICON_PATTERN.fullmatch(alt)

        if match:
            return match.group(1).capitalize()

    return None


def main():
    examples = {
        "Pride": '<img alt="LcbSinPride.png">',
        "Lust": '<img alt="LcbSinLust.png">',
        "Gluttony": '<img alt="LcbSinGluttony.png">',
        "Unknown": '<img alt="Unknown.png">',
    }

    for label, html in examples.items():
        result = extract_sin_from_icon(html)
        print(f"{label}: {result}")


if __name__ == "__main__":
    main()
