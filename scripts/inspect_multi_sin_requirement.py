
import re

import requests
from bs4 import BeautifulSoup
from bs4.element import Tag


URL = (
    "https://limbuscompany.wiki.gg/wiki/"
    "Heishou_Pack_-_Wei_Branch_Don_Quixote"
)

PASSIVE_NAME = "Flesh-Rending Horn Growth"

SIN_PATTERN = re.compile(
    r"^LcbSin(Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)\.png$",
    re.IGNORECASE,
)


def main():
    response = requests.get(
        URL,
        headers={
            "User-Agent": (
                "LimbusDiploma/0.1 "
                "(academic source validation)"
            )
        },
        timeout=20,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    for text_node in soup.find_all(string=True):
        if text_node.strip() != PASSIVE_NAME:
            continue

        container = text_node.parent

        while container is not None:
            icons = [
                img
                for img in container.find_all("img")
                if SIN_PATTERN.fullmatch(img.get("alt", ""))
            ]

            if icons:
                break

            container = container.parent

        if container is None:
            continue

        print("=== Support Passive ===")
        print(PASSIVE_NAME)

        print("\n=== Direct requirement elements ===")

        for child in container.children:
            if not isinstance(child, Tag):
                continue

            if child.name == "br":
                break

            if child.name == "img":
                alt = child.get("alt", "")
                match = SIN_PATTERN.fullmatch(alt)

                if match:
                    print("SIN:", match.group(1))

            else:
                text = child.get_text(" ", strip=True)

                if text:
                    print("TEXT:", repr(text[:100]))

        return

    print("Passive container not found.")


if __name__ == "__main__":
    main()
