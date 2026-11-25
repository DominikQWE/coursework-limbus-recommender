"""
Build external tier validation dataset (fan-resource weak proxy vs rule-based baseline).

Run: python scripts/build_external_tier_validation_dataset.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEAMS_CSV = PROJECT_ROOT / "data" / "interim" / "source_based_recommended_teams.csv"
HUMAN_TEAMS_CSV = PROJECT_ROOT / "data" / "interim" / "human_annotated_teams.csv"
IDENTITY_REF = PROJECT_ROOT / "data" / "interim" / "source_based_identity_external_reference.csv"
OUT_CSV = PROJECT_ROOT / "data" / "interim" / "external_tier_validation_dataset.csv"
TABLES = PROJECT_ROOT / "defense_artifacts" / "tables"
FIGURES = PROJECT_ROOT / "defense_artifacts" / "figures"
REPORT_INPUTS = PROJECT_ROOT / "defense_artifacts" / "report_inputs"

TIER_MAP = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}

# Rule-based profile proxy from offline evaluation (0–100) -> weak 1–5 scale for comparison
PROFILE_PROXY_100 = {
    "bleed": 86.29,
    "burn": 78.87,
    "charge": 76.51,
    "poise": 74.24,
    "rupture": 85.22,
    "sinking": 69.76,
    "tremor": 87.58,
    "mixed": 79.78,
}


def proxy_100_to_1_5(score: float) -> float:
    return round(score / 20.0, 2)


def tier_letter_to_numeric(val: str) -> float | None:
    v = str(val).strip().upper()
    if v in TIER_MAP:
        return float(TIER_MAP[v])
    return None


def spearman_rho(x: pd.Series, y: pd.Series) -> tuple[float | None, float | None, int]:
    try:
        from scipy.stats import spearmanr

        mask = x.notna() & y.notna()
        if mask.sum() < 3:
            return None, None, int(mask.sum())
        rho, p = spearmanr(x[mask], y[mask])
        if rho != rho:
            return None, None, int(mask.sum())
        return float(rho), float(p), int(mask.sum())
    except Exception:
        return None, None, int((x.notna() & y.notna()).sum())


def to_md_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    TABLES.mkdir(parents=True, exist_ok=True)
    REPORT_INPUTS.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []

    if IDENTITY_REF.is_file():
        idf = pd.read_csv(IDENTITY_REF, dtype=str).fillna("")
        for _, r in idf.iterrows():
            rarity = pd.to_numeric(r.get("rarity_stars", ""), errors="coerce")
            ext_score = pd.to_numeric(r.get("community_rating_score", ""), errors="coerce")
            if pd.isna(ext_score) and not pd.isna(rarity):
                ext_score = float(rarity) + 1.5
                notes = "weak prior derived from fan-resource metadata (rarity stars)"
            else:
                notes = "weak prior from fan-resource metadata" if not pd.isna(ext_score) else ""
            rows.append(
                {
                    "item_id": r.get("external_slug", ""),
                    "item_type": "identity",
                    "source_name": r.get("source_name", "LimbusDeck"),
                    "source_type": r.get("source_type", "fan_resource_external"),
                    "source_score_raw": r.get("rarity_stars", "") or r.get("community_rating_score", ""),
                    "source_score_numeric": ext_score if not pd.isna(ext_score) else "",
                    "aggregated_external_tier_score": ext_score if not pd.isna(ext_score) else "",
                    "heuristic_proxy_score": "",
                    "notes": notes,
                }
            )

    team_heuristic: list[float] = []
    team_external: list[float] = []
    team_human_h: list[float] = []
    team_human_v: list[float] = []

    teams_path = HUMAN_TEAMS_CSV if HUMAN_TEAMS_CSV.is_file() else TEAMS_CSV
    if teams_path.is_file():
        teams = pd.read_csv(teams_path, dtype=str).fillna("")
        for _, r in teams.iterrows():
            profile = str(r.get("profile", "mixed")).lower()
            ext = pd.to_numeric(r.get("aggregated_external_tier_score", ""), errors="coerce")
            human = pd.to_numeric(r.get("human_score", r.get("expert_rating_1_5", "")), errors="coerce")
            h100 = PROFILE_PROXY_100.get(profile, PROFILE_PROXY_100["mixed"])
            h_proxy = proxy_100_to_1_5(h100)
            if not pd.isna(ext):
                team_external.append(float(ext))
                team_heuristic.append(h_proxy)
            if not pd.isna(human):
                team_human_v.append(float(human))
                team_human_h.append(h_proxy)
            note = (
                "heuristic_proxy_score = profile-level rule-based proxy (1–5); "
                "aggregated_external_tier_score = fan-resource weak prior when available"
            )
            if pd.isna(ext):
                note += "; weak prior missing — use human labels for ML target"
            rows.append(
                {
                    "item_id": r.get("team_id", ""),
                    "item_type": "team",
                    "source_name": r.get("source_name", "LimbusDeck"),
                    "source_type": r.get("source_type", "fan_resource_external"),
                    "source_score_raw": r.get("aggregated_external_tier_score", ""),
                    "source_score_numeric": ext if not pd.isna(ext) else "",
                    "aggregated_external_tier_score": ext if not pd.isna(ext) else "",
                    "heuristic_proxy_score": h_proxy,
                    "human_score": human if not pd.isna(human) else "",
                    "notes": note,
                }
            )

    out_df = pd.DataFrame(rows)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    rho_ext, p_ext, n_ext = None, None, 0
    if team_heuristic and team_external:
        rho_ext, p_ext, n_ext = spearman_rho(pd.Series(team_heuristic), pd.Series(team_external))

    rho_human, p_human, n_human = None, None, 0
    if team_human_h and team_human_v:
        rho_human, p_human, n_human = spearman_rho(
            pd.Series(team_human_h), pd.Series(team_human_v)
        )

    interp = (
        "Ця перевірка не є доведенням реальної ефективності команд. "
        "Слабкий або від'ємний ρ між rule-based heuristic і fan-resource/human сигналом "
        "підкреслює потребу в human labels та few-shot ML, а не підтверджує якість евристики."
    )

    summary = (
        "# External tier validation summary\n\n"
        f"- Items: **{len(out_df)}** (teams + identities)\n"
        f"- Teams with heuristic vs external tier: **{n_ext}**\n"
    )
    if rho_ext is not None:
        summary += (
            f"- Spearman ρ (heuristic_proxy vs aggregated_external_tier): **{rho_ext:.4f}** "
            f"(p={p_ext:.4f}, n={n_ext})\n"
        )
    else:
        summary += "- Spearman ρ (heuristic vs external tier): **not available** (missing weak prior values)\n"
    if rho_human is not None:
        summary += (
            f"- Spearman ρ (heuristic_proxy vs human_score): **{rho_human:.4f}** "
            f"(p={p_human:.4f}, n={n_human})\n"
        )
    summary += f"\n{interp}\n"

    try:
        import matplotlib.pyplot as plt

        if n_human >= 3:
            FIGURES.mkdir(parents=True, exist_ok=True)
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.scatter(team_human_h, team_human_v, alpha=0.7)
            ax.set_xlabel("heuristic_proxy_score (profile baseline, 1-5)")
            ax.set_ylabel("human_score (expert_rating_1_5)")
            ax.set_title("Heuristic baseline vs human labels")
            fig.tight_layout()
            fig.savefig(FIGURES / "external_tier_validation_scatter.png", dpi=150)
            plt.close(fig)
    except Exception as exc:
        summary += f"\n\nFigure warning: {exc}\n"

    (TABLES / "external_tier_validation_summary.md").write_text(summary, encoding="utf-8")
    (REPORT_INPUTS / "external_tier_validation_text.md").write_text(
        "# External tier validation\n\n"
        + summary
        + "\n\nLimbusDeck tier/score — **weak external proxy, not official ground truth**.\n",
        encoding="utf-8",
    )

    print(f"Wrote {OUT_CSV} ({len(out_df)} items)")
    if rho_human is not None:
        print(f"Spearman human vs heuristic: rho={rho_human:.4f}, n={n_human}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
