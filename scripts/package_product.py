"""Assemble the KT-8.1 product and verify its separately supplied mechanics data."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
INTERIM = Path("data/interim")
RUN = INTERIM / "mechanic_effects_staging/run_catalog_8398cd776ce195a1"
LOCK = Path("requirements-predefense.txt")
MANIFEST = Path("evidence_manifest.json")
REFERENCE = Path("defense_artifacts/tables/kt5_comparison_2026-12-14.json")
INPUTS = (
    "identities_seed.csv", "ego_seed.csv", "ego_seed_auto.csv", "identity_playability_audit_v2.csv",
    "limbusdeck_identity_mapping_registry.csv", "limbusdeck_unmatched_identity_review.csv",
    "identity_dataset_final_report.csv", "identity_passive_tag_proposals.csv", "support_requirements_merged.csv",
    "limbusdeck_ego_catalog_current.csv", "identity_target_evidence/pilot_660.json",
    "ego_threadspin_evidence/pilot_658.json", "ego_mechanic_evidence/run_20261125_builder/review.json",
    "builder_demo/run_20261125_predefense/field_review.json",
    "build_examples/run_d3067f6bf86791b6/dataset.json",
)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path):
    return json.loads(path.read_bytes())


def write_json(path: Path, value) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def checked_path(root: Path, relative: str | Path) -> Path:
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes its root: {relative}")
    return path


def prepare_wheels(output: Path) -> None:
    """Recover the exact installed, compatible wheels from pip's downloaded artifacts."""
    from packaging.tags import sys_tags

    packages = dict(line.split("==") for line in (ROOT / LOCK).read_text(encoding="utf-8").splitlines()
                    if line and not line.startswith("#"))
    expected = {}
    for name, version in packages.items():
        dist = importlib.metadata.distribution(name)
        if dist.version != version:
            raise ValueError(f"Reference environment has {name} {dist.version}, expected {version}")
        expected[dist.read_text("METADATA")] = (name, dist.read_text("WHEEL"))
    cache = Path(subprocess.check_output([sys.executable, "-m", "pip", "cache", "dir"], text=True).strip())
    tags = [str(tag) for tag in sys_tags()]
    recovered = {}
    for path in sorted(cache.rglob("*.body")):
        try:
            with ZipFile(path) as wheel:
                for member in wheel.namelist():
                    if not member.endswith(".dist-info/METADATA"):
                        continue
                    stem = member.removesuffix(".dist-info/METADATA")
                    key = wheel.read(member).decode("utf-8").replace("\r\n", "\n")
                    if key not in expected:
                        continue
                    name, installed = expected[key]
                    current = wheel.read(stem + ".dist-info/WHEEL").decode("utf-8").replace("\r\n", "\n")
                    if current != installed:
                        continue
                    wheel_tags = {line.removeprefix("Tag: ") for line in current.splitlines() if line.startswith("Tag: ")}
                    tag = next(value for value in tags if value in wheel_tags)
                    recovered[name] = (path, f"{stem}-{tag}.whl")
        except BadZipFile:
            continue
    if missing := packages.keys() - recovered.keys():
        raise ValueError(f"Exact cached wheels unavailable: {', '.join(sorted(missing))}")
    output.mkdir(parents=True, exist_ok=False)
    for path, filename in recovered.values():
        shutil.copyfile(path, output / filename)


def evidence_files() -> list[Path]:
    audit = read_json(ROOT / RUN / "audit.json")
    files = {INTERIM / name for name in INPUTS}
    files.add(Path("data/external/limbusdeck/limbusdeck_identities_raw.csv"))
    files.add(Path("data/raw/identities_sample.csv"))
    files.update(RUN / name for name in ("audit.json", "catalog_components.json", "mechanic_effects.jsonl"))
    for name in audit["input_sha256"]:
        if name.startswith(("data/interim/limbusdeck_batch/", "data/interim/limbusdeck_ego_staging/",
                            "data/interim/limbusdeck_control_evidence/")):
            files.add(Path(name))
    for pattern in ("limbusdeck_batch/*.json", "limbusdeck_ego_staging/run_20261121T111321468698Z_n117/json/*.json",
                    "limbusdeck_ego_staging/run_20261121T111321468698Z_n117/html/*.html",
                    "identity_target_evidence/poise*.json"):
        files.update(path.relative_to(ROOT) for path in ROOT.glob(f"{INTERIM.as_posix()}/{pattern}"))
    for path in tuple(files):
        if path.parent == INTERIM / "limbusdeck_batch":
            if html := (read_json(ROOT / path).get("source_snapshot") or {}).get("html_file"):
                files.add(Path(html))
    for name in ("run_20261124_catalog_integration", "run_20261125_mechanical_demo"):
        control = INTERIM / "limbusdeck_control_evidence" / name
        files.update(path.relative_to(ROOT) for path in (ROOT / control).glob("*.json"))
        files.update(path.relative_to(ROOT) for path in (ROOT / control / "html").glob("*.gz"))
    return sorted(files)


def reference_scenarios() -> list[dict]:
    kt5 = read_json(ROOT / REFERENCE)
    scenarios = []
    for run in kt5["runs"]:
        comparison = run["comparison"]
        for policy in ("baseline", "mechanical"):
            choice = comparison["comparisons"][comparison[f"{policy}_index"]]
            scenarios.append({
                "request": {**run["request"], "selection_policy": policy},
                "profile": run["profile"], "fixed_control": run["published_control"],
                "active": [row["id_code"] for row in run[policy]["roster"]["active"]],
                "support": [row["id_code"] for row in run[policy]["roster"]["support"]],
                "ego": choice["ego"],
                "component_manifest_sha256": comparison["manifest_sha256"],
                "context_sha256": comparison["context_sha256"],
                "indices": {key: comparison[key] for key in ("baseline_index", "mechanical_index")},
            })
    return scenarios


def assemble(output: Path, wheelhouse: Path | None) -> None:
    evidence = [{"path": path.as_posix(), "sha256": sha256(checked_path(ROOT, path)),
                 "bytes": (ROOT / path).stat().st_size} for path in evidence_files()]
    output.mkdir(parents=True, exist_ok=False)
    files = [LOCK, Path("scripts/package_product.py"), Path("scripts/demo_optimize_build.py"),
             Path("scripts/verify_product.py"), Path("tests/browser/builder_smoke.js"),
             Path("tests/browser/builder_smoke.ps1"), Path("docs/submission.md")]
    for folder, pattern in (("api", "*.py"), ("src", "*.py"), ("web", "builder.*")):
        files.extend(path.relative_to(ROOT) for path in (ROOT / folder).rglob(pattern)
                     if "__pycache__" not in path.parts and path.is_file())
    for relative in sorted(set(files)):
        destination = checked_path(output, relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    shutil.copyfile(ROOT / "docs/submission.md", output / "README.md")
    if wheelhouse:
        (output / "wheelhouse").mkdir()
        for wheel in sorted(wheelhouse.glob("*.whl")):
            shutil.copyfile(wheel, output / "wheelhouse" / wheel.name)
    write_json(output / MANIFEST, evidence)
    write_json(output / "control_scenarios.json", {
        "reference": REFERENCE.as_posix(), "reference_sha256": sha256(ROOT / REFERENCE), "scenarios": reference_scenarios(),
    })
    payload = sorted(path for path in output.rglob("*") if path.is_file())
    write_json(output / "release_manifest.json", {
        "release": "KT8.1", "reference_environment": "CPython 3.14.3 / Windows x64",
        "component_run": RUN.as_posix(), "component_audit_sha256": sha256(ROOT / RUN / "audit.json"),
        "files": [{"path": path.relative_to(output).as_posix(), "sha256": sha256(path)} for path in payload],
    })


def restore_evidence(target: Path, source: Path) -> None:
    files = []
    for row in read_json(target / MANIFEST):
        relative = PurePosixPath(row["path"])
        if relative.parts[0] != "data":
            raise ValueError(f"Expected a data path: {relative}")
        original = checked_path(source, relative.as_posix())
        destination = checked_path(target, relative.as_posix())
        if not original.is_file() or sha256(original) != row["sha256"]:
            raise ValueError(f"Approved source missing or differs from the recorded bytes: {relative}")
        if destination.exists():
            if sha256(destination) != row["sha256"]:
                raise ValueError(f"Local data differs from the manifest: {relative}")
        else:
            files.append((original, destination))
    for original, destination in files:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with original.open("rb") as reader, destination.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
    print(f"Verified the source manifest and restored {len(files)} files.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    wheels = modes.add_parser("wheels")
    wheels.add_argument("output", type=Path)
    build = modes.add_parser("assemble")
    build.add_argument("output", type=Path)
    build.add_argument("--wheelhouse", type=Path)
    evidence = modes.add_parser("restore-evidence")
    evidence.add_argument("--from-directory", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "wheels":
            prepare_wheels(args.output)
        elif args.command == "assemble":
            assemble(args.output, args.wheelhouse)
        else:
            restore_evidence(ROOT, args.from_directory)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
