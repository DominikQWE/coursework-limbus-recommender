from datetime import date
import hashlib
import json

from scripts import inventory_battle_videos as inventory


def write_video(root, relative, contents):
    path = root / inventory.VIDEO_ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    return path


def unknown_probe(_path):
    return dict.fromkeys(inventory.METADATA_FIELDS), None


def scan(root, probe=unknown_probe):
    return inventory.scan(root, probe, {"tool": "fixture"})


def test_deduplication_and_repeat_preserve_paths_categories_and_originals(tmp_path):
    paths = [
        write_video(tmp_path, "bleed/team.MP4", b"original"),
        write_video(tmp_path, "bleed/nested/alias.mp4", b"original"),
        write_video(tmp_path, "combinations/poise_bleed/team.MP4", b"original"),
        write_video(tmp_path, "poise/team.MP4", b"different"),
    ]
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size) for path in paths}
    first_scan = scan(tmp_path)
    first, created = inventory.publish(tmp_path, first_scan, date(2026, 12, 2))
    assert created
    first_bytes = first.read_bytes()
    second_scan = scan(tmp_path)
    second, created = inventory.publish(tmp_path, second_scan, date(2026, 12, 3))
    assert not created and second == first
    assert first.read_bytes() == first_bytes
    assert list(first.parent.parent.iterdir()) == [first.parent]

    result = json.loads(first_bytes)
    assert result["inventoried_on"] == "2026-12-02"
    assert result["summary"]["files"] == 4
    assert result["summary"]["unique_videos"] == 2
    assert result["summary"]["duplicate_copies"] == 2
    copies = {row["sha256"]: row for row in result["videos"]}
    original = copies[hashlib.sha256(b"original").hexdigest()]
    assert original["video_id"] == f"sha256:{original['sha256']}"
    assert original["youtube_id"] is None and original["source_urls"] == []
    assert original["damage_tags"] == []
    assert {row["path"] for row in original["physical_paths"]} == {
        path.relative_to(tmp_path).as_posix() for path in paths[:3]
    }
    assert all(row["size_bytes"] == len(b"original") for row in original["physical_paths"])
    assert all(row["availability_status"] == "available" for row in original["physical_paths"])
    by_category = {row["category_key"]: row for row in result["video_categories"]}
    assert len(by_category["bleed"]["physical_paths"]) == 2
    assert by_category["bleed"]["combination_key"] is None
    assert by_category["bleed_poise"]["combination_key"] == "bleed_poise"
    assert by_category["bleed_poise"]["status_tags"] == ["bleed", "poise"]
    assert by_category["bleed_poise"]["category_source"] == "manual_folder"
    assert by_category["bleed_poise"]["verification_status"] == "unverified"
    assert by_category["poise"]["video_id"] != original["video_id"]
    assert before == {path: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size) for path in paths}
    assert {path for path in (tmp_path / inventory.VIDEO_ROOT).rglob("*") if path.is_file()} == set(paths)


def test_empty_folders_and_invalid_combinations(tmp_path):
    (tmp_path / inventory.VIDEO_ROOT / "burn").mkdir(parents=True)
    write_video(tmp_path, "combinations/poise_burn_bleed/valid.mp4", b"valid")
    write_video(tmp_path, "combinations/burn_burn/repeated.mp4", b"repeated")
    write_video(tmp_path, "combinations/poise_slash/damage.mp4", b"damage")
    write_video(tmp_path, "direct.mp4", b"uncategorized")
    result = scan(tmp_path)
    rows = {row["folder"]: row for row in result["summary"]["category_folders"]}
    assert rows["burn"]["directory_present"] and rows["burn"]["file_count"] == 0
    assert not rows["charge"]["directory_present"] and rows["charge"]["file_count"] == 0
    assert rows["combinations/poise_burn_bleed"]["category_key"] == "bleed_burn_poise"
    assert rows["combinations/burn_burn"]["category_key"] is None
    assert rows["combinations/poise_slash"]["category_key"] is None
    assert result["summary"]["uncategorized_files"] == 3
    assert len(result["video_categories"]) == 1


def test_read_errors_and_missing_metadata_are_retained(tmp_path, monkeypatch):
    readable = write_video(tmp_path, "tremor/probe-failure.mp4", b"bytes")
    unreadable = write_video(tmp_path, "tremor/read-failure.mp4", b"bytes")
    original_open = type(unreadable).open

    def open_file(path, *args, **kwargs):
        if path == unreadable:
            raise PermissionError("fixture denied")
        return original_open(path, *args, **kwargs)

    def metadata_failure(path):
        assert path == readable
        return dict.fromkeys(inventory.METADATA_FIELDS), "fixture metadata error"

    monkeypatch.setattr(type(unreadable), "open", open_file)
    result = scan(tmp_path, metadata_failure)
    [video] = result["videos"]
    [copy] = video["physical_paths"]
    [unhashed] = result["unhashed_files"]
    assert copy["availability_status"] == "available"
    assert copy["errors"] == [{"stage": "metadata", "message": "fixture metadata error"}]
    assert unhashed["sha256"] is None and unhashed["availability_status"] == "unreadable"
    assert unhashed["errors"] == [{"stage": "read", "message": "fixture denied"}]
    assert result["summary"]["missing_metadata_by_field"] == dict.fromkeys(inventory.METADATA_FIELDS, 2)
    assert result["summary"]["duplicate_copies"] == 0


def test_reviewed_youtube_url_does_not_merge_different_hashes(tmp_path):
    url = "https://www.youtube.com/watch?v=abcdefghijk"
    first = write_video(tmp_path, "poise/section-a.mp4", b"section a")
    second = write_video(tmp_path, "poise/section-b.mp4", b"section b")
    write_video(tmp_path, "poise/unreviewed.mp4", b"same name is not evidence")
    review_path = tmp_path / inventory.POISE_REVIEW
    review_path.parent.mkdir(parents=True)
    review_path.write_text(json.dumps({"videos": [
        {"video_id": "section-a", "sha256": hashlib.sha256(first.read_bytes()).hexdigest(), "original_url": url},
        {"video_id": "section-b", "sha256": hashlib.sha256(second.read_bytes()).hexdigest(), "original_url": None},
    ]}), encoding="utf-8")
    (tmp_path / inventory.POISE_CANDIDATES).write_text(json.dumps({"candidates": [
        {"video_id": "abcdefghijk", "original_url": url, "video_title": "Archived publication",
         "review_status": "reviewed_local", "duplicate_check": "matched_local_reference",
         "local_duplicate": {"video_id": "section-b", "match_basis": "fixture"}},
        {"video_id": "ZZZZZZZZZZZ", "original_url": "https://www.youtube.com/watch?v=ZZZZZZZZZZZ",
         "review_status": "pending_review",
         "local_duplicate": {"video_id": "section-b", "match_basis": "fixture"}},
    ]}), encoding="utf-8")
    result = scan(tmp_path)
    with_source = [row for row in result["videos"] if row["source_urls"] == [url]]
    assert len(with_source) == 2
    assert len({row["video_id"] for row in with_source}) == 2
    assert {row["youtube_id"] for row in with_source} == {"abcdefghijk"}
    [matched] = [row for row in with_source if row["title"] == "Archived publication"]
    assert matched["source_evidence"][0]["candidate_review"]["match_basis"] == "fixture"
    assert result["summary"]["videos_with_youtube_id"] == 2
