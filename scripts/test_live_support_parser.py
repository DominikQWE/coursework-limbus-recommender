
import requests

from src.recommender.support_requirement_parser import (
    extract_support_requirement_from_html,
)


URL = (
    "https://limbuscompany.wiki.gg/wiki/"
    "Blade_Lineage_Salsu_Don_Quixote"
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

    print("HTTP:", response.status_code)
    print("HTML bytes:", len(response.content))

    result = extract_support_requirement_from_html(
        response.text,
        "Nightly Stroll",
    )

    print("\nParsed result:", result)

    if result is None:
        print("RESULT: NOT FOUND")
        return

    expected = {
        "sin": "Pride",
        "amount": 3,
        "type": "owned",
    }

    actual = {
        "sin": result["sin"],
        "amount": result["amount"],
        "type": result["type"],
    }

    if actual == expected:
        print("RESULT: PASSED")
    else:
        print("RESULT: MISMATCH")
        print("Expected:", expected)
        print("Actual:", actual)


if __name__ == "__main__":
    main()
