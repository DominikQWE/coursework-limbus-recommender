"""
MVP 0.6.7 — Safe reviewed merge: copy selected auto-import rows into the manual verified seed.

Never merges automatically; only explicit id_code(s) on the CLI.

Run from project root:

    python scripts/merge_reviewed_identities.py --list-candidates
    python scripts/merge_reviewed_identities.py --id some_id_code --dry-run
    python scripts/merge_reviewed_identities.py --id some_id_code
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MANUAL_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_auto.csv"
TEMPLATE_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_template.csv"
BACKUPS_DIR = PROJECT_ROOT / "data" / "interim" / "backups"
LOG_PATH = PROJECT_ROOT / "data" / "interim" / "merge_review_log.csv"

MERGE_TOOL_VERSION = "0.6.7"

PREVIEW_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "faction",
    "archetype",
    "hp",
    "def",
    "speed_min",
    "speed_max",
    "skill_1_name",
    "skill_2_name",
    "skill_3_name",
    "defense_skill_name",
    "status_tags",
    "passive_tags",
    "source_url",
    "is_verified",
]

LOG_FIELDS = [
    "timestamp",
    "action",
    "id_code",
    "display_name",
    "source_url",
    "was_existing",
    "updated_existing",
    "marked_verified",
    "dry_run",
    "backup_path",
    "result",
    "notes",
]


def utc_timestamp_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def utc_timestamp_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_template_columns() -> list[str]:
    return list(pd.read_csv(TEMPLATE_PATH, nrows=0, encoding="utf-8").columns)


def validate_frame_columns(df: pd.DataFrame, template_cols: list[str], name: str) -> None:
    got = list(df.columns)
    if got != template_cols:
        print(f"ERROR: {name} columns do not match template.", file=sys.stderr)
        print(f"  expected ({len(template_cols)} cols)", file=sys.stderr)
        print(f"  got ({len(got)} cols)", file=sys.stderr)
        sys.exit(1)


def normalize_id_list(raw: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in raw:
        ic = x.strip()
        if not ic:
            continue
        if ic not in seen:
            seen.add(ic)
            out.append(ic)
    return out


def append_merge_log(rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_header = not LOG_PATH.is_file()
    with LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if write_header:
            w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in LOG_FIELDS})


def candidates_not_in_manual(manual_df: pd.DataFrame, auto_df: pd.DataFrame) -> pd.DataFrame:
    manual_ids = set(manual_df["id_code"].astype(str))
    sub = auto_df[~auto_df["id_code"].astype(str).isin(manual_ids)].copy()
    cols = ["id_code", "display_name", "sinner", "archetype", "source_url"]
    for c in cols:
        if c not in sub.columns:
            print(f"ERROR: auto seed missing column {c!r}", file=sys.stderr)
            sys.exit(1)
    sub = sub[cols]
    sub["_sinner_sort"] = sub["sinner"].fillna("").astype(str).str.casefold()
    sub["_name_sort"] = sub["display_name"].fillna("").astype(str).str.casefold()
    sub = sub.sort_values(by=["_sinner_sort", "_name_sort"]).drop(columns=["_sinner_sort", "_name_sort"])
    return sub.reset_index(drop=True)


def prepare_merged_row(
    auto_row: pd.Series,
    template_cols: list[str],
    *,
    mark_verified: bool,
    merge_ts: str,
) -> dict[str, object]:
    row = {c: auto_row.get(c, "") for c in template_cols}
    note = str(row.get("source_note") or "").strip()
    merge_meta = (
        "merged_from_auto_seed: true"
        f" | merge_tool_version: {MERGE_TOOL_VERSION}"
        f" | merge_timestamp: {merge_ts}"
    )
    if mark_verified:
        merge_meta += " | manually_marked_verified_during_merge: true"
    row["source_note"] = f"{note} | {merge_meta}" if note else merge_meta

    row["is_verified"] = True if mark_verified else False

    return row


def preview_row_series(row: pd.Series) -> None:
    parts: list[str] = []
    for c in PREVIEW_COLUMNS:
        v = row.get(c, "")
        if pd.isna(v):
            v = ""
        parts.append(f"{c}={v}")
    print("  " + " | ".join(parts))


def diff_manual_vs_auto(manual_row: pd.Series, auto_row: pd.Series, cols: list[str]) -> list[tuple[str, object, object]]:
    diffs: list[tuple[str, object, object]] = []
    for c in cols:
        mv = manual_row.get(c, "")
        av = auto_row.get(c, "")
        ms = "" if pd.isna(mv) else str(mv)
        ass = "" if pd.isna(av) else str(av)
        if ms != ass:
            diffs.append((c, mv, av))
    return diffs


def run_list_candidates(manual_df: pd.DataFrame, auto_df: pd.DataFrame) -> int:
    cands = candidates_not_in_manual(manual_df, auto_df)
    n = len(cands)
    print(f"Auto identities not in manual seed: {n}")
    if n:
        print(cands.to_string(index=False))
    return n


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Merge selected auto-imported identities into the manual seed (explicit ids only)."
    )
    parser.add_argument("--id", help="Single id_code to merge or preview.")
    parser.add_argument("--ids", help="Comma-separated id_codes to merge or preview.")
    parser.add_argument("--dry-run", action="store_true", help="Preview only; do not write identities_seed.csv.")
    parser.add_argument("--mark-verified", action="store_true", help="Set is_verified=True on merged rows (default False).")
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="Allow replacing an existing manual row from auto (default: skip existing).",
    )
    parser.add_argument("--list-candidates", action="store_true", help="List auto rows whose id_code is not in manual.")
    args = parser.parse_args(argv)

    template_cols = load_template_columns()

    manual_df = pd.read_csv(MANUAL_PATH, dtype=object, encoding="utf-8")
    auto_df = pd.read_csv(AUTO_PATH, dtype=object, encoding="utf-8")
    validate_frame_columns(manual_df, template_cols, "manual seed")
    validate_frame_columns(auto_df, template_cols, "auto seed")

    if args.list_candidates:
        run_list_candidates(manual_df, auto_df)
        return

    id_codes: list[str] = []
    if args.ids:
        id_codes.extend(normalize_id_list(args.ids.split(",")))
    if args.id:
        id_codes.extend(normalize_id_list([args.id]))
    id_codes = normalize_id_list(id_codes)

    if not id_codes:
        parser.error("Provide --id, --ids, or --list-candidates.")

    merge_ts = utc_timestamp_iso()
    auto_by_id = auto_df.set_index("id_code", drop=False)
    manual_ids = set(manual_df["id_code"].astype(str))

    missing = [ic for ic in id_codes if ic not in auto_by_id.index]
    if missing:
        print(f"ERROR: id_code not found in auto seed: {missing}", file=sys.stderr)
        sys.exit(1)

    n_before = len(manual_df)
    log_entries: list[dict[str, object]] = []
    actions_summary: list[str] = []

    print(f"Manual seed rows before: {n_before}")
    print(f"Dry-run: {args.dry_run}")
    print(f"Mark verified: {args.mark_verified}")
    print(f"Update existing: {args.update_existing}")

    would_append = 0
    would_update = 0
    skipped_existing = 0

    working = manual_df.copy()

    for ic in id_codes:
        auto_row = auto_by_id.loc[ic]
        if isinstance(auto_row, pd.DataFrame):
            auto_row = auto_row.iloc[0]

        was_existing = ic in manual_ids
        display_name = str(auto_row.get("display_name", "") or "")
        source_url = str(auto_row.get("source_url", "") or "")

        base_log = {
            "timestamp": merge_ts,
            "id_code": ic,
            "display_name": display_name,
            "source_url": source_url,
            "was_existing": was_existing,
            "marked_verified": args.mark_verified,
            "dry_run": args.dry_run,
            "backup_path": "",
            "notes": "",
        }

        if was_existing and not args.update_existing:
            print(f"\n[{ic}] SKIP (already in manual seed). Use --update-existing to replace.")
            skipped_existing += 1
            actions_summary.append(f"skip_existing:{ic}")
            log_entries.append(
                {
                    **base_log,
                    "action": "skip_existing",
                    "updated_existing": False,
                    "result": "skipped_existing",
                    "notes": "existing manual row preserved",
                }
            )
            continue

        if was_existing and args.update_existing:
            manual_row = manual_df[manual_df["id_code"].astype(str) == ic].iloc[0]
            if args.dry_run:
                diffs = diff_manual_vs_auto(manual_row, auto_row, template_cols)
                print(f"\n[{ic}] DRY-RUN UPDATE - fields differing ({len(diffs)}):")
                for col, mv, av in diffs[:40]:
                    print(f"  - {col}: manual={mv!r} | auto={av!r}")
                if len(diffs) > 40:
                    print(f"  ... ({len(diffs) - 40} more)")
                merged_preview = prepare_merged_row(
                    auto_row, template_cols, mark_verified=args.mark_verified, merge_ts=merge_ts
                )
                print(f"[{ic}] Preview merged row (after merge metadata / flags):")
                preview_row_series(pd.Series(merged_preview))
                would_update += 1
                actions_summary.append(f"would_update:{ic}")
                log_entries.append(
                    {
                        **base_log,
                        "action": "dry_run_update",
                        "updated_existing": True,
                        "result": "dry_run_ok",
                        "notes": f"field_diffs={len(diffs)}",
                    }
                )
                continue

            merged = prepare_merged_row(
                auto_row, template_cols, mark_verified=args.mark_verified, merge_ts=merge_ts
            )
            idx_positions = working.index[working["id_code"].astype(str) == ic].tolist()
            if not idx_positions:
                print(f"\n[{ic}] ERROR: manual row disappeared from working frame.", file=sys.stderr)
                log_entries.append(
                    {
                        **base_log,
                        "action": "update",
                        "updated_existing": True,
                        "result": "error",
                        "notes": "manual_row_missing_in_working",
                    }
                )
                append_merge_log(log_entries)
                sys.exit(1)

            pos = idx_positions[0]
            for col in template_cols:
                working.at[pos, col] = merged[col]
            print(f"\n[{ic}] UPDATED existing manual row from auto.")
            preview_row_series(working.loc[pos])
            actions_summary.append(f"updated:{ic}")
            log_entries.append(
                {
                    **base_log,
                    "action": "update",
                    "updated_existing": True,
                    "result": "updated",
                }
            )
            continue

        merged = prepare_merged_row(auto_row, template_cols, mark_verified=args.mark_verified, merge_ts=merge_ts)
        preview_series = pd.Series(merged)

        if args.dry_run:
            print(f"\n[{ic}] DRY-RUN APPEND - would add new row:")
            preview_row_series(preview_series)
            would_append += 1
            actions_summary.append(f"would_append:{ic}")
            log_entries.append(
                {
                    **base_log,
                    "action": "dry_run_append",
                    "updated_existing": False,
                    "result": "dry_run_ok",
                }
            )
            continue

        working = pd.concat(
            [working, pd.DataFrame([merged], columns=template_cols)],
            ignore_index=True,
        )
        manual_ids.add(ic)
        print(f"\n[{ic}] APPENDED new row from auto.")
        preview_row_series(working.iloc[-1])
        actions_summary.append(f"appended:{ic}")
        log_entries.append(
            {
                **base_log,
                "action": "append",
                "updated_existing": False,
                "result": "appended",
            }
        )

    if args.dry_run:
        n_after = n_before + would_append
        print(f"\nRow count summary (dry-run):")
        print(f"  before: {n_before}")
        print(f"  after (if applied): {n_after}")
        print(f"  would_append: {would_append} | would_update: {would_update} | skipped_existing: {skipped_existing}")
        print("\nActions:", "; ".join(actions_summary) if actions_summary else "(none)")
        append_merge_log(log_entries)
        print(f"\nMerge log appended: {LOG_PATH}")
        print("identities_seed.csv was NOT modified (dry-run).")
        return

    writes_done = any(
        str(e.get("result")) in {"appended", "updated"}
        for e in log_entries
    )

    print(f"\nRow count summary:")
    print(f"  before: {n_before}")
    print(f"  after: {len(working)}")
    print("\nActions:", "; ".join(actions_summary) if actions_summary else "(none)")

    if not writes_done:
        append_merge_log(log_entries)
        print(f"\nMerge log appended: {LOG_PATH}")
        print("identities_seed.csv was NOT modified (no append/update operations).")
        return

    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    backup_full = BACKUPS_DIR / f"identities_seed_before_merge_{utc_timestamp_compact()}.csv"
    shutil.copy2(MANUAL_PATH, backup_full)
    backup_path_str = str(backup_full)
    print(f"\nBackup written: {backup_path_str}")

    for ent in log_entries:
        if str(ent.get("result")) in {"appended", "updated"}:
            ent["backup_path"] = backup_path_str

    validate_frame_columns(working, template_cols, "working merged frame")
    if working["id_code"].astype(str).duplicated().any():
        print("ERROR: duplicate id_code in merged frame", file=sys.stderr)
        sys.exit(1)

    working.to_csv(MANUAL_PATH, index=False, encoding="utf-8")

    manual_reload = pd.read_csv(MANUAL_PATH, dtype=object, encoding="utf-8")
    validate_frame_columns(manual_reload, template_cols, "manual seed after write")
    if manual_reload["id_code"].astype(str).duplicated().any():
        print("ERROR: duplicate id_code after reload", file=sys.stderr)
        sys.exit(1)

    merged_ids = [str(e["id_code"]) for e in log_entries if str(e.get("result")) in {"appended", "updated"}]

    append_merge_log(log_entries)

    print("\nPost-merge validation OK.")
    print(f"  Row count: {len(manual_reload)}")
    print(f"  Merged id_code list (this run): {merged_ids}")
    print(f"  Backup: {backup_path_str}")
    print(f"  Log: {LOG_PATH}")


if __name__ == "__main__":
    main(sys.argv[1:])
