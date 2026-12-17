from scripts import link_limbusdeck_build_videos as linking


VIDEO_A = "abcdefghijk"
VIDEO_B = "zyxwvutsrqp"


def party(slug, title, youtube_id=None, korean=None):
    return {"id": slug, "nameEn": title, "nameKo": korean, "targetKeywords": ["bleed", "poise"],
            "youtubeUrl": f"https://www.youtube.com/watch?v={youtube_id}&t=60" if youtube_id else None}


def video(digest, *names, youtube_id=None):
    return {"video_id": f"sha256:{digest}", "sha256": digest, "youtube_id": youtube_id,
            "physical_paths": [{"path": f"video/{name}", "original_filename": name} for name in names]}


def associate(videos, parties):
    parties = {entry["id"]: entry for entry in parties}
    matches, by_youtube = linking.candidate_matches(videos, parties)
    details = {slug: {"provenance": {}, "related_urls": []} for slug in parties}
    return linking.video_associations(videos, parties, details, matches, by_youtube, {})


def test_shared_related_video_produces_multiple_links_per_digest():
    digest = "f" * 64
    movies = [video(digest, "Blade Lineage Poise–Bleed (1080p).mp4", "Blade Lineage Poise-Bleed [1080p].mp4")]
    parties = [
        party("one", "Blade Lineage Poise–Bleed (1080p)", VIDEO_A),
        party("two", "A separate published roster", VIDEO_A),
    ]
    links, review = associate(movies, parties)
    assert not review
    assert [(item["build_id"], item["video_id"]) for item in links] == [
        ("limbusdeck:one", f"sha256:{digest}"), ("limbusdeck:two", f"sha256:{digest}"),
    ]
    assert all(item["association_status"] == "inferred_from_manual_filename" for item in links)
    assert all(item["segment_start"] is None and item["segment_end"] is None for item in links)
    assert links[1]["provenance"]["filename_anchor_builds"] == ["one"]
    assert links[1]["related_video_url"].endswith("&t=60")


def test_unicode_punctuation_and_korean_title():
    assert linking.normalized_title("Ryōshū — N. Corp. E.G.O & Poise") == "ryoshu n corp ego and poise"
    assert linking.normalized_title("뉴 검계덱 [1080p]") == linking.normalized_title("뉴 검계덱")
    assert linking.normalized_title("Blade Lineage (7 Members)") != linking.normalized_title("Blade Lineage")
    links, review = associate(
        [video("a", "뉴 검계덱.mp4", youtube_id=VIDEO_A)],
        [party("new-blade-lineage", "New Blade Lineage Deck", VIDEO_A, "뉴 검계덱")],
    )
    assert not review
    assert links[0]["association_status"] == "youtube_id_matched"
    assert links[0]["provenance"]["exact_filename_matches"] == ["뉴 검계덱.mp4"]


def test_conflicting_aliases_and_missing_youtube_remain_in_review():
    movies = [
        video("a", "Seven Rupture Build.mp4", "Tremor Team.mp4"),
        video("b", "Classic Burn.mp4"),
        video("c", "Seven Rupture Build Draft.mp4"),
        video("d", "Seven Rupture Build.mp4", youtube_id=VIDEO_B),
    ]
    parties = [
        party("seven", "Seven Rupture Build", VIDEO_A),
        party("tremor", "Tremor Team", VIDEO_B),
        party("burn", "Classic Burn"),
    ]
    links, review = associate(movies, parties)
    assert [item["build_id"] for item in links] == ["limbusdeck:tremor"]
    assert [item["reasons"] for item in review] == [
        ["exact_filenames_point_to_different_youtube_ids"],
        ["exact_title_with_missing_related_video"],
        ["only_close_titles"],
        ["filename_and_known_youtube_conflict"],
    ]


def test_distinct_hashes_with_same_inferred_youtube_are_not_merged():
    parties = [party("one", "Build One", VIDEO_A)]
    links, review = associate(
        [video("a", "Build One.mp4"), video("b", "Build One.mp4")], parties,
    )
    assert not links
    assert [item["reasons"] for item in review] == [
        ["shared_youtube_id_for_distinct_local_hashes"],
        ["shared_youtube_id_for_distinct_local_hashes"],
    ]
    links, _ = associate(
        [video("a", "Build One.mp4", youtube_id=VIDEO_A), video("b", "Build One.mp4", youtube_id=VIDEO_A)],
        parties,
    )
    assert {item["video_id"] for item in links} == {"sha256:a", "sha256:b"}


def test_shared_youtube_keeps_exact_distinct_titles_without_cross_linking_hashes():
    parties = [party("one", "Build One", VIDEO_A), party("two", "Build Two", VIDEO_A),
               party("unclear", "Build without a local title", VIDEO_A)]
    links, review = associate([video("a", "Build One.mp4"), video("b", "Build Two.mp4")], parties)
    assert [(link["build_id"], link["video_id"]) for link in links] == [
        ("limbusdeck:one", "sha256:a"), ("limbusdeck:two", "sha256:b"),
    ]
    assert len(review) == 2
    assert all(link["shared_youtube_id_for_distinct_inferred_hashes"] for link in links)

def test_source_roster_preserves_partial_and_unmapped_members():
    raw = b"""
    <h1>Published Slash Build</h1><p>A Normal Mirror Dungeon team.</p>
    <h2>Deck Members</h2><a href="/en/database/identities/example-faust">Faust</a>
    <h2>Support Members</h2><a href="/en/database/identities/example-outis">Outis</a>
    <h2>E.G.O</h2><a href="/en/database/egos/example-ego-faust">EGO Faust</a>
    <h2>Related Video</h2><a href="https://www.youtube.com/@VideoChannel">Channel</a>
    <iframe src="https://www.youtube-nocookie.com/embed/abcdefghijk"></iframe>
    <h2>Related Decks</h2><a href="https://www.youtube.com/watch?v=zyxwvutsrqp">Other video</a>
    """
    detail = linking.detail_record(raw)
    detail["provenance"] = {"snapshot": "detail.html.gz", "sha256": "test"}
    assert linking.detail_youtube_ids(detail) == {VIDEO_A}
    build = linking.build_record(party("sample", "Published Slash Build", VIDEO_A), detail)
    assert build["build_id"] == "limbusdeck:sample"
    assert build["damage_tags"] == ["slash"] and build["combination_key"] == "bleed_poise"
    assert build["primary_mechanics"] is None and build["target_mechanics"] == ["bleed", "poise"]
    assert build["author"] is None and build["game_mode"] == "mirror_dungeon_normal"

    class Catalog:
        def resolve(self, slug):
            if slug == "example-faust":
                return {}, {"id_code": "example_faust", "sinner": "Faust"}
            raise linking._IdentityUnavailable("unresolved_mapping", slug)

    members, review = linking.build_members(
        build["build_id"], detail, Catalog(), {"example_ego_faust": [{"sinner": "Faust"}]},
    )
    assert len(members) == 2
    assert [(item["role"], item["slot_order"], item["identity_id"]) for item in members] == [
        ("unknown", None, "example_faust"), ("support", None, None),
    ]
    assert members[0]["ego_ids"] == ["example_ego_faust"]
    assert members[0]["level"] is None and members[0]["uptie"] is None
    assert review[0]["reason"] == "unresolved_mapping"


def test_snapshot_is_reused_without_duplicates(tmp_path):
    document = {"builds": [{"build_id": "limbusdeck:sample"}], "build_members": []}
    first, created = linking.publish_dataset(tmp_path, document)
    assert created
    first_bytes = (first / "dataset.json").read_bytes()
    second, created = linking.publish_dataset(tmp_path, document)
    assert not created and second == first
    assert list((tmp_path / linking.OUTPUT).iterdir()) == [first]
    assert (second / "dataset.json").read_bytes() == first_bytes
