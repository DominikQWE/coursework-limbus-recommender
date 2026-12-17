import base64
import csv
import hashlib

from fastapi.testclient import TestClient

from api import builder_details
from api.main import app
from src.recommender import team_mechanical_analysis as analysis


client = TestClient(app)
MENTOR = "blade_lineage_mentor_meursault"


def test_builder_delivers_local_styles_and_identity_dialog():
    page = client.get("/builder")
    assert page.status_code == 200
    assert 'id="identity-dialog"' in page.text
    assert 'href="/builder/builder.css"' in page.text
    css = client.get("/builder/builder.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")


def test_roster_presentation_uses_the_same_seven_plus_five_identities():
    response = client.post("/builder/build", json={"example": True, "fixed_identity_ids": [MENTOR]})
    assert response.status_code == 200, response.text
    team = response.json()
    active, support = team["roster"]["active"], team["roster"]["support"]
    assert (len(active), len(support)) == (7, 5)
    assert {row["source_slug"] for row in active + support} == team["identity_cards"].keys()
    assert active[0]["fixed"]
    summary = team["identity_cards"][active[0]["source_slug"]]
    assert "Poise" in summary["status_tags"]
    assert [skill["slot"] for skill in summary["skills"]] == [1, 2, 3]


def test_identity_details_expose_skills_passives_ego_and_field_evidence():
    response = client.get(f"/builder/identities/{MENTOR}")
    assert response.status_code == 200, response.text
    identity = response.json()
    assert identity["identity"]["name"] == "Blade Lineage Mentor Meursault"
    assert identity["stats"]["hp"] == {"value": 259, "status": "verified"}
    first = identity["skills"][0]
    assert first["slot"] == 1 and first["name"] == "Draw of the Sword"
    assert first["fields"]["base_power"] == {"value": 3, "status": "verified"}
    assert first["effects_text"]
    assert any(skill["kind"] == "defense_or_alternate" for skill in identity["skills"])
    assert {passive["type"] for passive in identity["passives"]} == {"combat", "support"}
    assert any(ego["sin_cost"] and ego["components"]["awakening"]["description_raw"] for ego in identity["ego"])
    assert all(ego["portrait_url"] is None or ego["portrait_url"].startswith("/builder/ego-portraits/") for ego in identity["ego"])


def test_missing_snapshot_and_unapproved_visuals_use_explicit_unknowns(monkeypatch):
    def no_snapshot(root, roster, registry):
        slug, = roster
        return {slug: {}}, {slug: {"fields": {}, "status": "candidate", "source_issue": "local_identity_snapshot_missing"}}

    monkeypatch.setattr(analysis, "_identity_inputs", no_snapshot)
    monkeypatch.setattr(builder_details, "DEMO_RUN", analysis.INTERIM / "unused_builder_demo_registry")
    response = client.get(f"/builder/identities/{MENTOR}")
    assert response.status_code == 200, response.text
    details = response.json()
    assert details["skills"] == [] and details["passives"] == []
    assert details["stats"]["hp"] == {"value": None, "status": "unknown"}
    assert details["source_issue"] == "local_identity_snapshot_missing"
    assert details["portrait_url"] is None
    assert client.get(f"/builder/portraits/{MENTOR}").status_code == 404
    assert client.get("/builder/identities/does-not-exist").status_code == 404


def test_ego_portrait_requires_matching_catalog_rights_and_file_hash(monkeypatch, tmp_path):
    slug = "sample-[影]-faust"
    url = builder_details.EGO_SOURCE_PREFIX + slug
    image = tmp_path / "portrait.png"
    image.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jSK0AAAAASUVORK5CYII="
    ))
    catalog = tmp_path / "catalog.csv"
    catalog.write_text(f"source_slug,source_url\n{slug},{url}\n", encoding="utf-8")
    registry = tmp_path / "registry.csv"
    row = {
        "entity_type": "ego", "entity_key": slug, "asset_role_candidate": "ego_portrait",
        "usage_rights_status": "not_reviewed", "review_status": "approved", "local_path": image.name,
        "sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "source_page_url": url,
    }
    monkeypatch.setattr(analysis, "ROOT", tmp_path)
    monkeypatch.setattr(analysis, "EGO_CATALOG", catalog)
    monkeypatch.setattr(builder_details, "ASSET_REGISTRY", registry)

    def write_registry():
        with registry.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)

    sources = {slug: {"source_url": url}}
    write_registry()
    assert builder_details.ego_portrait_urls(sources, tmp_path) == {}
    assert client.get(f"/builder/ego-portraits/{slug}").status_code == 404

    row["usage_rights_status"] = "permitted"
    write_registry()
    path = builder_details.ego_portrait_urls(sources, tmp_path)[slug]
    assert "%5B" in path and "%E5%BD%B1" in path
    response = client.get(path)
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    assert response.content == image.read_bytes()

    row["source_page_url"] += "-mismatch"
    write_registry()
    assert client.get(path).status_code == 404
    row["source_page_url"] = url
    write_registry()
    image.write_bytes(b"changed")
    assert client.get(path).status_code == 404


def test_demo_icon_is_served_only_from_the_hashed_local_registry(monkeypatch, tmp_path):
    run = tmp_path / "demo"
    png = run / "cache/assets/icon/sin-pride.png"
    png.parent.mkdir(parents=True)
    png.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jSK0AAAAASUVORK5CYII="
    ))
    manifest = run / "assets.csv"
    manifest.write_text(
        "entity_type,entity_id,source_url,source_page_url,local_path,sha256,source_name,usage_status,availability\n"
        f"icon,sin-pride,https://example.test/pride.png,https://example.test,"
        f"{png.relative_to(tmp_path).as_posix()},{hashlib.sha256(png.read_bytes()).hexdigest()},"
        "Fixture,local_predefense_only,downloaded\n", encoding="utf-8",
    )
    monkeypatch.setattr(analysis, "ROOT", tmp_path)
    monkeypatch.setattr(builder_details, "DEMO_RUN", run)
    assert client.get("/builder/icons").json() == {"sin-pride": "/builder/icons/sin-pride"}
    response = client.get("/builder/icons/sin-pride")
    assert response.status_code == 200 and response.content == png.read_bytes()
    png.write_bytes(b"corrupted")
    assert client.get("/builder/icons").json() == {}
    assert client.get("/builder/icons/sin-pride").status_code == 404


def test_demo_crosscheck_exposes_matching_fields_and_recovered_candidate_text():
    response = client.get("/builder/identities/lcb_sinner_ry_sh")
    assert response.status_code == 200, response.text
    info = response.json()
    splatter = info["skills"][1]
    assert splatter["name"] == "Splatter"
    assert splatter["effects_status"] == "candidate"
    assert "+30% damage" in splatter["effects_text"]
    assert splatter["fields"]["coin_power"] == {"value": 5, "status": "verified"}
    assert "wiki.gg/wiki/LCB_Sinner_" in info["independent_source_url"]

    response = client.get("/builder/identities/the_princess_of_la_manchaland_rodion")
    assert response.status_code == 200, response.text
    assert response.json()["skills"][0]["fields"]["base_power"]["status"] == "confirmed"


def test_demo_ego_keeps_conflicting_effects_and_confirmed_numbers_separate():
    response = client.post("/builder/build", json={"example": True})
    assert response.status_code == 200, response.text
    fields = response.json()["ego"]["field_reviews"]
    rodion = fields["4th-match-flame-rodion"]["fields"]
    assert rodion["awakening.base_power"]["status"] == "confirmed"
    assert rodion["awakening.description_raw"]["status"] == "conflict"
    faust = fields["representation-emitter-faust"]["fields"]
    assert faust["resource_cost"]["status"] == "confirmed"
    assert faust["corrosion.present"]["primary"] is False
