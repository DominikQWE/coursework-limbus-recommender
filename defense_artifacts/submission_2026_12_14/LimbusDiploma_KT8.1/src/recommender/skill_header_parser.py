
import re


SKILL_HEADER_PATTERN = re.compile(
    r"(?P<base>\d+)\s*\+\s*(?P<coin>\d+)\s+"
    r"(?P<name>.+?)\s+"
    r"(?P<offense>\d+)\s*"
    r"\(\s*\d+\s*[+-]\s*\d+\s*\)"
    r"\s*Atk\s+Weight",
    re.IGNORECASE,
)


def parse_skill_header(text: str) -> dict | None:
    """
    Extract skill name and power values from
    a wiki.gg skill panel text header.
    """
    match = SKILL_HEADER_PATTERN.search(text)

    if not match:
        return None

    return {
        "name": match.group("name").strip(),
        "base_power": int(match.group("base")),
        "coin_power": int(match.group("coin")),
        "offense_level": int(match.group("offense")),
    }
