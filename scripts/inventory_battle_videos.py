"""Inventory local battle videos without decoding frames or editing originals."""

import argparse
from collections import defaultdict
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit


VIDEO_ROOT = Path("data/external/battle_videos")
EVIDENCE_ROOT = Path("data/interim/battle_video_evidence")
POISE_REVIEW = EVIDENCE_ROOT / "poise_video_review.json"
POISE_CANDIDATES = EVIDENCE_ROOT / "poise_video_candidates_2026-12-01.json"
STATUSES = frozenset("bleed burn charge poise rupture sinking tremor".split())
COMBINATIONS = (
    "bleed_charge", "burn_bleed", "burn_bleed_poise", "burn_tremor",
    "charge_rupture", "charge_sinking", "charge_tremor", "poise_bleed",
    "poise_sinking", "rupture_tremor", "sinking_tremor",
)
EXPECTED_FOLDERS = STATUSES | {f"combinations/{key}" for key in COMBINATIONS}
VIDEO_EXTENSIONS = frozenset(
    ".mp4 .m4v .mov .mkv .webm .avi .wmv .flv .mpeg .mpg .ts .m2ts .3gp .ogv".split()
)
METADATA_FIELDS = ("duration_seconds", "width", "height", "fps")


def folder_category(parts):
    if len(parts) >= 2 and parts[0] == "combinations":
        folder = "/".join(parts[:2])
        statuses = parts[1].split("_")
        if len(statuses) > 1 and len(set(statuses)) == len(statuses) and set(statuses) <= STATUSES:
            return folder, "_".join(sorted(statuses))
        return folder, None
    folder = parts[0] if parts else None
    return folder, folder if folder in STATUSES else None


def opencv_probe():
    import cv2

    def probe(path):
        capture = cv2.VideoCapture()
        metadata = dict.fromkeys(METADATA_FIELDS)
        try:
            if not capture.open(str(path), cv2.CAP_FFMPEG):
                return metadata, "OpenCV could not open the video container"
            for field, prop in (
                ("width", cv2.CAP_PROP_FRAME_WIDTH),
                ("height", cv2.CAP_PROP_FRAME_HEIGHT),
                ("fps", cv2.CAP_PROP_FPS),
            ):
                value = capture.get(prop)
                if math.isfinite(value) and value > 0:
                    metadata[field] = value if field == "fps" else int(value)
            frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
            if math.isfinite(frames) and frames > 0 and metadata["fps"]:
                metadata["duration_seconds"] = round(frames / metadata["fps"], 6)
            return metadata, None
        except cv2.error as exc:
            return metadata, str(exc)
        finally:
            capture.release()

    return probe, {
        "tool": "OpenCV",
        "version": cv2.__version__,
        "backend": "FFmpeg",
        "duration_method": "reported_frame_count / reported_fps",
    }


def youtube_id(url):
    if not url:
        return None
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        return None
    if parsed.hostname in {"www.youtube.com", "youtube.com", "m.youtube.com"} and parsed.path == "/watch":
        candidates = parse_qs(parsed.query).get("v", [])
    elif parsed.hostname == "youtu.be":
        candidates = [parsed.path.strip("/")]
    else:
        return None
    if len(candidates) == 1 and re.fullmatch(r"[A-Za-z0-9_-]{11}", candidates[0]):
        return candidates[0]
    return None


def reviewed_video_sources(root):
    def records(path, key):
        try:
            return json.loads((root / path).read_bytes())[key]
        except FileNotFoundError:
            return []

    candidates = defaultdict(list)
    for row in records(POISE_CANDIDATES, "candidates"):
        if row.get("review_status") == "reviewed_local" and row.get("duplicate_check") == "matched_local_reference":
            candidates[row["local_duplicate"]["video_id"]].append(row)

    sources = defaultdict(list)
    for reviewed in records(POISE_REVIEW, "videos"):
        evidence = {"registry": POISE_REVIEW.as_posix(), "record_id": reviewed["video_id"]}
        url = reviewed.get("original_url")
        if yt_id := youtube_id(url):
            sources[reviewed["sha256"]].append({
                "url": url, "youtube_id": yt_id, "title": None, "local_review": evidence,
            })
        for candidate in candidates[reviewed["video_id"]]:
            url = candidate.get("original_url")
            if (yt_id := youtube_id(url)) and yt_id == candidate["video_id"]:
                sources[reviewed["sha256"]].append({
                    "url": url, "youtube_id": yt_id, "title": candidate.get("video_title"),
                    "local_review": evidence,
                    "candidate_review": {
                        "registry": POISE_CANDIDATES.as_posix(), "record_id": yt_id,
                        "match_basis": candidate["local_duplicate"]["match_basis"],
                    },
                })
    return sources


def file_signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inventory_file(root, path, probe):
    folder, category = folder_category(path.relative_to(root / VIDEO_ROOT).parts[:-1])
    record = {
        "path": path.relative_to(root).as_posix(), "original_filename": path.name,
        "size_bytes": None, "sha256": None, "category_folder": folder, "category_key": category,
        "availability_status": "unreadable", "metadata": dict.fromkeys(METADATA_FIELDS), "errors": [],
    }
    stage = "stat"
    try:
        info = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("Path is not a regular file")
        record["size_bytes"] = info.st_size
        stage = "read"
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        record["metadata"], error = probe(path)
        if error:
            record["errors"].append({"stage": "metadata", "message": error})
        stage = "integrity"
        if file_signature(info) != file_signature(path.stat(follow_symlinks=False)):
            record["availability_status"] = "changed_during_inventory"
            record["size_bytes"] = None
            record["metadata"] = dict.fromkeys(METADATA_FIELDS)
            raise OSError("File changed between discovery and the end of metadata extraction")
        record["sha256"] = digest
        record["availability_status"] = "available"
    except OSError as exc:
        # Keep paths relative even when the OS attaches an absolute filename.
        record["errors"].append({"stage": stage, "message": exc.strerror or str(exc)})
    return record


def scan(root, probe, probe_info):
    video_root = root / VIDEO_ROOT
    if not video_root.is_dir():
        raise FileNotFoundError(f"Video directory unavailable: {VIDEO_ROOT.as_posix()}")

    folders = {}
    files = []
    scan_errors = []

    def walk_error(exc):
        scan_errors.append({
            "path": Path(exc.filename).relative_to(root).as_posix(), "message": exc.strerror,
        })

    for directory, dirs, names in video_root.walk(on_error=walk_error):
        dirs[:] = sorted(name for name in dirs if not (directory / name).is_junction())
        folders[directory.relative_to(video_root).as_posix()] = True
        files.extend(directory / name for name in sorted(names) if Path(name).suffix.lower() in VIDEO_EXTENSIONS)

    sources = reviewed_video_sources(root)
    by_hash = defaultdict(list)
    by_folder = defaultdict(list)
    unhashed_files = []
    for path in sorted(files, key=Path.as_posix):
        record = inventory_file(root, path, probe)
        by_folder[record["category_folder"]].append(record)
        if record["sha256"]:
            by_hash[record["sha256"]].append(record)
        else:
            unhashed_files.append(record)

    videos = []
    categories = []
    for digest, copies in sorted(by_hash.items()):
        video_id = f"sha256:{digest}"
        references = sources.get(digest, [])
        ids = {ref["youtube_id"] for ref in references}
        titles = {ref["title"] for ref in references if ref["title"]}
        best_metadata = max(copies, key=lambda row: sum(value is not None for value in row["metadata"].values()))
        videos.append({
            "video_id": video_id, "sha256": digest,
            "youtube_id": next(iter(ids)) if len(ids) == 1 else None,
            "title": next(iter(titles)) if len(ids) == len(titles) == 1 else Path(copies[0]["original_filename"]).stem,
            "title_source": "reviewed_source" if len(ids) == len(titles) == 1 else "local_filename",
            "metadata": best_metadata["metadata"], "metadata_path": best_metadata["path"],
            "physical_paths": copies, "source_urls": sorted({ref["url"] for ref in references}),
            "source_evidence": references, "damage_tags": [],
        })
        paths_by_category = defaultdict(list)
        for copy in copies:
            if copy["category_key"]:
                paths_by_category[copy["category_key"]].append(copy["path"])
        for key, paths in sorted(paths_by_category.items()):
            statuses = key.split("_")
            categories.append({
                "video_id": video_id, "category_key": key,
                "combination_key": key if len(statuses) > 1 else None, "status_tags": statuses,
                "category_source": "manual_folder", "verification_status": "unverified",
                "physical_paths": paths,
            })

    category_folders = []
    for folder in sorted(EXPECTED_FOLDERS | {key for key in folders if folder_category(key.split("/"))[0] == key}):
        _, category = folder_category(folder.split("/"))
        if category is None and folder not in by_folder:
            continue
        rows = by_folder[folder]
        category_folders.append({
            "folder": folder, "category_key": category, "directory_present": folder in folders,
            "file_count": len(rows), "unique_videos": len({row["sha256"] for row in rows if row["sha256"]}),
        })

    all_copies = [row for copies in by_hash.values() for row in copies] + unhashed_files
    return {
        "schema_version": 1, "video_root": VIDEO_ROOT.as_posix(), "metadata_probe": probe_info,
        "videos": videos, "video_categories": categories,
        "unhashed_files": unhashed_files, "scan_errors": sorted(scan_errors, key=lambda row: row["path"]),
        "summary": {
            "files": len(files), "unique_videos": len(videos),
            "duplicate_copies": len(files) - len(unhashed_files) - len(videos),
            "unhashed_files": len(unhashed_files),
            "metadata_read_errors": sum(any(error["stage"] == "metadata" for error in row["errors"]) for row in all_copies),
            "missing_metadata_by_field": {
                key: sum(row["metadata"][key] is None for row in all_copies) for key in METADATA_FIELDS
            },
            "videos_with_youtube_id": sum(video["youtube_id"] is not None for video in videos),
            "uncategorized_files": sum(row["category_key"] is None for row in all_copies),
            "category_folders": category_folders,
        },
    }


def publish(root, inventory, inventoried_on):
    payload = json.dumps(inventory, ensure_ascii=False, sort_keys=True, allow_nan=False)
    fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    output = root / EVIDENCE_ROOT / "inventory_runs"
    output.mkdir(parents=True, exist_ok=True)
    run = output / f"run_{fingerprint[:16]}"
    target = run / "inventory.json"
    if not run.exists():
        document = {"inventoried_on": inventoried_on.isoformat(), **inventory}
        with TemporaryDirectory(prefix=".inventory_", dir=output) as temporary:
            staging = Path(temporary)
            (staging / target.name).write_text(
                json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
            )
            try:
                staging.rename(run)
                return target, True
            except OSError:
                if not target.is_file():
                    raise

    existing = json.loads(target.read_bytes())
    existing.pop("inventoried_on")
    if existing != inventory:
        raise ValueError(f"Existing inventory differs: {target.relative_to(root).as_posix()}")
    return target, False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=date.today(), type=date.fromisoformat, help="Inventory date (YYYY-MM-DD)")
    args = parser.parse_args()
    try:
        probe, probe_info = opencv_probe()
    except ImportError:
        parser.exit(1, "Run with a Python interpreter that already has OpenCV (cv2).\n")
    root = Path(__file__).resolve().parents[1]
    inventory = scan(root, probe, probe_info)
    path, created = publish(root, inventory, args.date)
    print(f"{'Created' if created else 'Reused'} {path.relative_to(root).as_posix()}")
    print(json.dumps(inventory["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
