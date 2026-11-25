
import requests

from src.recommender.multi_sin_requirement_parser import (
    extract_multi_sin_requirement,
)


URL = (
    "https://limbuscompany.wiki.gg/wiki/"
    "Heishou_Pack_-_Wei_Branch_Don_Quixote"
)

PASSIVE_NAME = "Flesh-Rending Horn Growth"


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

    result = extract_multi_sin_requirement(
        response.text,
        PASSIVE_NAME,
    )

    print("=== Multi-Sin Support Passive Test ===")
    print("HTTP:", response.status_code)
    print("Parsed result:", result)

    assert result is not None, "Passive requirement not found"

    assert result["requirements"] == [
        {"sin": "Gluttony", "amount": 3},
        {"sin": "Gloom", "amount": 3},
    ], "Incorrect Sin requirements"

    assert result["activation_type"] == "owned"
    assert result["logical_operator"] == "unknown"

    print("RESULT: PASSED")


if __name__ == "__main__":
    main()
