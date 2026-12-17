
from bs4 import BeautifulSoup
from bs4.element import Tag


def extract_support_effect(
    html: str,
    expected_name: str,
) -> dict:
    """
    Extract the Uptie IV Support Passive block
    from a Limbus Company wiki.gg Identity page.

    This returns raw source text, not classified
    effect tags.
    """

    if not html or not expected_name.strip():
        return {
            "status": "invalid_input",
            "effect_text": "",
            "support_passive_name": expected_name,
        }

    soup = BeautifulSoup(html, "html.parser")

    content = soup.select_one("#mw-content-text")

    if content is None:
        return {
            "status": "content_not_found",
            "effect_text": "",
            "support_passive_name": expected_name,
        }

    headings = [
        tag
        for tag in content.find_all("b")
        if tag.get_text(" ", strip=True)
        == "Support Passive"
    ]

    if len(headings) != 1:
        return {
            "status": "ambiguous_heading",
            "effect_text": "",
            "support_passive_name": expected_name,
            "heading_count": len(headings),
        }

    heading_container = headings[0].parent

    uptie4 = None

    for sibling in heading_container.find_next_siblings():
        if not isinstance(sibling, Tag):
            continue

        element_id = sibling.get("id", "")

        if element_id == "mw-customcollapsible-ut4":
            uptie4 = sibling
            break

        if element_id.startswith(
            "mw-customcollapsible-ut"
        ):
            break

    if uptie4 is None:
        return {
            "status": "uptie4_not_found",
            "effect_text": "",
            "support_passive_name": expected_name,
        }

    raw_text = uptie4.get_text(" ", strip=True)

    if "Locked until Tier" in raw_text:
        return {
            "status": "locked",
            "effect_text": "",
            "support_passive_name": expected_name,
        }

    normalized_text = " ".join(raw_text.split())
    normalized_name = " ".join(expected_name.split())

    if normalized_name.casefold() not in (
        normalized_text.casefold()
    ):
        return {
            "status": "name_mismatch",
            "effect_text": "",
            "support_passive_name": expected_name,
            "raw_preview": normalized_text[:300],
        }

    return {
        "status": "extracted",
        "support_passive_name": expected_name,
        "effect_text": normalized_text,
        "uptie_tier": 4,
    }
