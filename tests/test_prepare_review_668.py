import csv
import hashlib
import io
from copy import deepcopy

import pytest

from scripts import prepare_review_668 as review


@pytest.fixture(scope="module")
def frozen():
    return review.load_frozen()


def _csv_rows(packet, reviewer="A"):
    text = review.template_bytes(packet, reviewer).decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=review.DELIMITER))


def _encode(rows, delimiter=review.DELIMITER):
    stream = io.StringIO(newline="")
    csv.writer(stream, delimiter=delimiter).writerows(rows)
    return stream.getvalue().encode("utf-8")


def test_frozen_family_audit_and_poise_asymmetry(frozen):
    packet, manifest = frozen
    audit = review.audit_packet(packet, manifest)
    assert audit["teams"] == 30 and audit["families"] == 10
    assert audit["exact_duplicates"] == 0 and audit["near_pairs"] == 30
    assert audit["cross_family_pairs_checked"] == 405
    assert audit["cross_family_near_pairs"] == audit["cross_family_pairs_at_wider_4_active_or_9_any"] == 0
    assert audit["same_groups_without_sampling_lineage"]
    assert audit["cross_family_pairs_with_shared_ego"] == 36
    assert audit["poise_parser"]["links_per_card_distribution"] == {0: 27, 2: 2, 4: 1}
    assert len(audit["poise_parser"]["families_with_links"]) == 1
    assert audit["poise_parser"]["candidate_links"] == 8
    assert audit["evidence_scope"]["ego_placements_with_candidate_cost"] == 90
    assert audit["evidence_scope"]["ego_placements_with_verified_iv_fields"] == 6


def test_audit_detects_changed_assignment_or_family(frozen):
    packet, manifest = deepcopy(frozen)
    packet["cards"][0]["ego"][0]["slot"] = "different"
    with pytest.raises(ValueError, match="Roster or E.G.O differs"):
        review.audit_packet(packet, manifest)

    packet, manifest = deepcopy(frozen)
    manifest["teams"][0]["family_id"] = "different"
    with pytest.raises(ValueError, match="families differ"):
        review.audit_packet(packet, manifest)


def test_offline_cards_have_uniform_layout_and_keep_source_notes(frozen):
    packet, _ = frozen
    html = review.render_cards(packet)
    appendix = "<details><summary>Додатковий покажчик джерел Poise</summary>"
    assert html.count("<article id=") == html.count(appendix) == 30
    for card in packet["cards"]:
        article = html.split(f'<article id="{card["team_id"]}">', 1)[1].split("</article>", 1)[0]
        assert article.index("Активні Identity") < article.index("Sin та невідомі умови") < article.index(appendix)
        for record in card["poise"]["potential_interactions"]:
            assert review._fields(record) in article
    assert "status_counts" not in html
    assert all(key not in html for key in review.PROHIBITED_KEYS)
    assert "<script" not in html


def test_separate_blank_templates_and_reordered_comma_input(frozen):
    packet, manifest = frozen
    for reviewer in ("A", "B"):
        raw = review.template_bytes(packet, reviewer)
        assert raw.startswith(b"\xef\xbb\xbf")
        expected = {"reviewer_id": review.REVIEWERS[reviewer], "pending": 30, "draft": 0,
                    "numeric": 0, "insufficient_evidence": 0}
        assert review.validate_submission(raw, manifest, reviewer) == expected
        header, *rows = _csv_rows(packet, reviewer)
        assert all(not any(row[len(review.CONTEXT):]) for row in rows)
        assert review.validate_submission(_encode([header, *reversed(rows)], ","), manifest, reviewer) == expected
    with pytest.raises(ValueError, match="Reviewer does not match"):
        review.validate_submission(review.template_bytes(packet, "A"), manifest, "B")


def test_validator_rejects_unknown_duplicate_and_missing_ids_and_extra_fields(frozen):
    packet, manifest = frozen
    rows = _csv_rows(packet)
    rows[1][1] = "t-does-not-exist"
    rows[2][1] = rows[3][1]
    with pytest.raises(ValueError, match="Unknown or duplicate team_id") as error:
        review.validate_submission(_encode(rows), manifest, "A")
    assert "Missing team IDs" in str(error.value)

    rows = _csv_rows(packet)
    rows[0].append("legacy_score")
    with pytest.raises(ValueError, match="exact №668 template headers"):
        review.validate_submission(_encode(rows), manifest, "A")

    rows = _csv_rows(packet)
    rows[1][4] = "obsolete"
    with pytest.raises(ValueError, match="Wrong packet, source fingerprint or rubric version"):
        review.validate_submission(_encode(rows), manifest, "A")


def test_rating_vocabulary_has_distinct_blank_and_insufficient_tokens():
    assert review._rating("") == ""
    assert review._rating("insufficient_evidence") == "insufficient_evidence"
    assert [review._rating(str(level)) for level in range(1, 6)] == list("12345")
    for invalid in ("0", "6", "3.0", "legacy_score"):
        with pytest.raises(ValueError, match="overall_rating"):
            review._rating(invalid)


def test_submission_keeps_explicit_outcomes_keyed_to_the_team(frozen):
    packet, manifest = frozen
    rows = _csv_rows(packet)
    columns = {name: rows[0].index(name) for name in review.ENTRY}
    for row, result in zip(rows[1:3], ("3", "insufficient_evidence"), strict=True):
        for field, value in {"overall_rating": result, "reason": "fixture",
                             "confidence": "low", "reviewed_on": "2026-12-14",
                             "mechanical_interactions": "fixture", "evidence_refs": "fixture",
                             "uncertainties": "fixture"}.items():
            row[columns[field]] = value
    summary, outcomes = review.read_submission(_encode(rows), manifest, "A")
    assert outcomes == {rows[1][1]: 3, rows[2][1]: "insufficient_evidence"}
    assert summary["numeric"] == summary["insufficient_evidence"] == 1
    assert summary["pending"] == 28


def test_blank_cannot_be_archived_and_archive_paths_do_not_replace_each_other(frozen, tmp_path, monkeypatch):
    packet, _ = frozen
    source = tmp_path / "template.csv"
    source.write_bytes(review.template_bytes(packet, "A"))
    archive = tmp_path / "archive"
    monkeypatch.setattr("sys.argv", ["prepare_review_668", "archive", "--reviewer", "A", "--input", str(source),
                                    "--archive-dir", str(archive)])
    with pytest.raises(SystemExit) as error:
        review.main()
    assert error.value.code == 1 and not archive.exists()

    first = review._archive(archive, "A", b"test bytes A")
    second = review._archive(archive, "B", b"test bytes B")
    with pytest.raises(FileExistsError):
        review._archive(archive, "B", b"replacement bytes")
    assert first.read_bytes() == b"test bytes A" and second.read_bytes() == b"test bytes B"


def test_materials_match_committed_exports_and_frozen_source_bytes(frozen, tmp_path):
    packet, manifest = frozen
    output = tmp_path / "review"
    review.write_materials(output, packet, manifest)
    for file in output.iterdir():
        assert file.read_bytes() == (review.ROOT / review.OUTPUT / file.name).read_bytes()
    for name, expected in (("reviewer_cards.json", review.CARD_SHA), ("manifest.json", review.MANIFEST_SHA)):
        assert hashlib.sha256((review.ROOT / review.SOURCE / name).read_bytes()).hexdigest() == expected
    with pytest.raises(FileExistsError, match="Frozen №668 output"):
        review.write_materials(output, packet, manifest)
