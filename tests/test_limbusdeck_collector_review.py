import hashlib
import json
import sys

import pytest

import scripts.collect_limbusdeck_batch as collector


URL = (
    "https://limbusdeck.com/en/database/identities/"
    "offline-test-identity"
)

HTML = b"<html><body>Offline test fixture</body></html>"


class AllowedRobots:
    def can_fetch(self, agent, url):
        return True


def fake_identity(valid):
    skills = []

    for slot in (1, 2, 3):
        skills.append({
            "slot": slot,
            "name": f"Skill {slot}",
            "base_power": 5,
            "coin_power": 3,
            "coin_count": 1,
            "shown_max": 8 if valid else 99,
            "nominal_max_check": valid,
        })

    return {
        "source": "LimbusDeck",
        "source_url": URL,
        "identity_name": "Offline Test Identity",
        "skills": skills,
        "defense_skills": [],
        "passives": [],
    }


@pytest.mark.parametrize(
    "scenario,expected_status,expected_issue",
    [
        (
            "parser_error",
            "needs_review",
            "parser_error:",
        ),
        (
            "power_mismatch",
            "needs_review",
            "nominal_check_failed_s1",
        ),
        (
            "valid",
            "candidate_requires_level_and_uptie_verification",
            None,
        ),
    ],
)
def test_collector_preserves_candidates(
    tmp_path,
    monkeypatch,
    scenario,
    expected_status,
    expected_issue,
):
    html_dir = tmp_path / "html"
    json_dir = tmp_path / "json"

    monkeypatch.setattr(collector, "HTML_DIR", html_dir)
    monkeypatch.setattr(collector, "JSON_DIR", json_dir)

    monkeypatch.setattr(
        collector,
        "get_robots",
        lambda: AllowedRobots(),
    )

    monkeypatch.setattr(
        collector,
        "discover_identity_urls",
        lambda robots: [URL],
    )

    monkeypatch.setattr(
        collector,
        "fetch",
        lambda url: HTML,
    )

    if scenario == "parser_error":
        def fake_parser(*args, **kwargs):
            raise ValueError("Simulated parser failure")
    else:
        def fake_parser(*args, **kwargs):
            return fake_identity(
                valid=(scenario == "valid")
            )

    monkeypatch.setattr(
        collector,
        "parse_identity_html",
        fake_parser,
    )

    monkeypatch.setattr(
        sys,
        "argv",
        ["collector", "--limit", "1"],
    )

    collector.main()

    html_path = html_dir / "offline-test-identity.html"
    json_path = json_dir / "offline-test-identity.json"

    assert html_path.is_file()
    assert json_path.is_file()

    assert html_path.read_bytes() == HTML

    result = json.loads(
        json_path.read_text(encoding="utf-8")
    )

    assert result["status"] == expected_status

    assert (
        result["target_standard_verified_by_page"]
        is False
    )

    assert result["source_snapshot"]["sha256"] == (
        hashlib.sha256(HTML).hexdigest()
    )

    assert result["source_snapshot"]["url"] == URL

    issues = result.get("collection_issues", [])

    if expected_issue is None:
        assert issues == []
    else:
        assert any(
            expected_issue in issue
            for issue in issues
        )
