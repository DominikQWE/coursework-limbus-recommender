from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from api.team_builder import router as team_builder_router
from src.data_loader import load_identities
from src.feature_engineering import STATUS_TYPES


def _load_legacy_recommender_module():
    project_root = Path(__file__).resolve().parent.parent
    module_path = project_root / "src" / "recommender.py"
    spec = importlib.util.spec_from_file_location("legacy_recommender_module", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load legacy recommender module: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


app = FastAPI(title="Limbus Recommender MVP")
app.include_router(team_builder_router)
SCORE_FIELDS = {"final_score", "syn", "aff", "clh", "sta", "spd"}
LEGACY_RECOMMENDER = _load_legacy_recommender_module()


def _to_python_scalar(value):
    if hasattr(value, "item"):
        return value.item()
    return value


def _format_recommendations(recommendations: list[dict]) -> list[dict]:
    formatted = []
    for row in recommendations:
        clean_row = {}
        for key, value in row.items():
            py_value = _to_python_scalar(value)
            if key in SCORE_FIELDS and isinstance(py_value, (int, float)):
                py_value = round(float(py_value), 4)
            clean_row[key] = py_value
        formatted.append(clean_row)
    return formatted


@app.get("/")
def root() -> dict:
    return {
        "service": "coursework_limbus_recommender",
        "status": "ok",
        "description": "MVP API for hybrid team recommendation using pseudo-score.",
        "demo_url": "/demo",
    }


@app.get("/archetypes")
def archetypes() -> dict:
    return {"archetypes": STATUS_TYPES}


@app.get("/demo", response_class=HTMLResponse)
def demo_page() -> HTMLResponse:
    html = """<!doctype html>
<html lang="uk">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>MVP рекомендаційної системи</title>
  <style>
    body {
      margin: 0;
      padding: 24px;
      font-family: Arial, sans-serif;
      background: #f6f8fb;
      color: #1f2937;
    }
    .container {
      max-width: 1200px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 10px;
      padding: 20px;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04);
    }
    h1 {
      margin-top: 0;
      margin-bottom: 8px;
      font-size: 28px;
    }
    p {
      margin-top: 0;
      color: #4b5563;
    }
    .controls {
      display: flex;
      gap: 12px;
      align-items: end;
      flex-wrap: wrap;
      margin: 16px 0 20px;
    }
    label {
      display: block;
      font-size: 14px;
      margin-bottom: 6px;
      color: #374151;
    }
    select, input, button {
      padding: 8px 10px;
      border: 1px solid #d1d5db;
      border-radius: 8px;
      font-size: 14px;
      background: #fff;
    }
    button {
      background: #2563eb;
      color: #fff;
      border: none;
      cursor: pointer;
      font-weight: 600;
    }
    button:hover {
      background: #1d4ed8;
    }
    #status {
      margin: 8px 0 12px;
      font-size: 14px;
      color: #374151;
    }
    .error {
      color: #b91c1c;
      font-weight: 600;
    }
    .hint {
      margin: 0 0 14px;
      color: #4b5563;
      font-size: 14px;
    }
    .cards {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 14px;
    }
    .card {
      border: 1px solid #e5e7eb;
      border-radius: 10px;
      padding: 14px;
      background: #fafafa;
    }
    .card-head {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 10px;
      margin-bottom: 8px;
    }
    .card-title {
      font-weight: 700;
      font-size: 15px;
      color: #111827;
    }
    .card-rank {
      font-size: 13px;
      color: #6b7280;
    }
    .meta {
      margin: 4px 0;
      font-size: 14px;
      color: #374151;
    }
    .score-final {
      font-weight: 700;
    }
    .members-title,
    .subs-title,
    .expl-title {
      margin-top: 10px;
      margin-bottom: 6px;
      font-weight: 700;
      font-size: 13px;
      color: #374151;
    }
    .members-list {
      margin: 0;
      padding-left: 18px;
      line-height: 1.5;
      word-break: normal;
      overflow-wrap: normal;
    }
    .members-list li {
      margin-bottom: 4px;
    }
    .subs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .sub-pill {
      border: 1px solid #d1d5db;
      border-radius: 999px;
      padding: 4px 8px;
      font-size: 12px;
      background: #ffffff;
      color: #374151;
    }
    .explanation {
      font-size: 14px;
      color: #1f2937;
      line-height: 1.45;
    }
    .tech-ids {
      margin-top: 10px;
      font-size: 11px;
      color: #6b7280;
      border-top: 1px dashed #d1d5db;
      padding-top: 6px;
    }
  </style>
</head>
<body>
  <div class="container">
    <h1>MVP рекомендаційної системи</h1>
    <p>Це демонстраційна сторінка для перевірки рекомендацій команд за pseudo-score.</p>

    <div class="controls">
      <div>
        <label for="archetype">Архетип команди</label>
        <select id="archetype">
          <option value="">без фільтра</option>
          <option value="burn">burn</option>
          <option value="bleed">bleed</option>
          <option value="rupture">rupture</option>
          <option value="sinking">sinking</option>
          <option value="poise">poise</option>
          <option value="tremor">tremor</option>
          <option value="charge">charge</option>
        </select>
      </div>
      <div>
        <label for="topk">Кількість рекомендацій</label>
        <input id="topk" type="number" min="1" max="20" value="5" />
      </div>
      <div>
        <button id="loadBtn" type="button">Отримати рекомендації</button>
      </div>
    </div>
    <p class="hint">Оберіть архетип або залиште без фільтра, щоб отримати найкращі команди за поточною rule-based MVP-моделлю.</p>

    <div id="status"></div>
    <div id="results"></div>
  </div>

  <script>
    const statusEl = document.getElementById("status");
    const resultsEl = document.getElementById("results");
    const btn = document.getElementById("loadBtn");
    const archetypeEl = document.getElementById("archetype");
    const topkEl = document.getElementById("topk");

    function escapeHtml(value) {
      return String(value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }

    function toNameList(row) {
      const raw = row.member_names;
      if (Array.isArray(raw)) {
        return raw.map((x) => String(x).trim()).filter((x) => x.length > 0);
      }
      if (typeof raw === "string") {
        return raw.split(",").map((x) => x.trim()).filter((x) => x.length > 0);
      }
      const fallback = row.members;
      if (Array.isArray(fallback)) {
        return fallback.map((x) => String(x).trim()).filter((x) => x.length > 0);
      }
      if (typeof fallback === "string") {
        return fallback.split(",").map((x) => x.trim()).filter((x) => x.length > 0);
      }
      return [];
    }

    function toIdText(row) {
      if (Array.isArray(row.members)) {
        return row.members.join(", ");
      }
      if (typeof row.members === "string") {
        return row.members;
      }
      return "";
    }

    function renderCards(rows) {
      if (!rows || rows.length === 0) {
        resultsEl.innerHTML = "<p>Рекомендації не знайдено для заданого фільтра.</p>";
        return;
      }

      let html = '<div class="cards">';

      rows.forEach((row, idx) => {
        const names = toNameList(row)
          .map((name) => `<li>${escapeHtml(name)}</li>`)
          .join("");
        const idText = escapeHtml(toIdText(row));

        html += '<section class="card">';
        html += '<div class="card-head">';
        html += `<div class="card-title">${escapeHtml(row.team_id ?? "")}</div>`;
        html += `<div class="card-rank">#${idx + 1}</div>`;
        html += "</div>";
        html += `<div class="meta"><strong>Архетип:</strong> ${escapeHtml(row.dominant_status ?? "")}</div>`;
        html += `<div class="meta"><strong>Оцінка:</strong> <span class="score-final">${escapeHtml(row.final_score ?? "")}</span></div>`;

        html += '<div class="members-title">Склад команди</div>';
        html += `<ul class="members-list">${names}</ul>`;

        html += '<div class="subs-title">Субметрики</div>';
        html += '<div class="subs">';
        html += `<span class="sub-pill">syn: ${escapeHtml(row.syn ?? "")}</span>`;
        html += `<span class="sub-pill">aff: ${escapeHtml(row.aff ?? "")}</span>`;
        html += `<span class="sub-pill">clh: ${escapeHtml(row.clh ?? "")}</span>`;
        html += `<span class="sub-pill">sta: ${escapeHtml(row.sta ?? "")}</span>`;
        html += `<span class="sub-pill">spd: ${escapeHtml(row.spd ?? "")}</span>`;
        html += "</div>";

        html += '<div class="expl-title">Пояснення</div>';
        html += `<div class="explanation">${escapeHtml(row.explanation ?? "")}</div>`;

        html += `<div class="tech-ids">IDs: ${idText}</div>`;
        html += "</section>";
      });

      html += "</div>";
      resultsEl.innerHTML = html;
    }

    async function loadRecommendations() {
      const rawTopK = Number(topkEl.value || 5);
      const topK = Math.max(1, Math.min(20, rawTopK));
      topkEl.value = topK;

      const archetype = archetypeEl.value;
      let url = `/recommend?top_k=${topK}`;
      if (archetype) {
        url += `&archetype=${encodeURIComponent(archetype)}`;
      }

      statusEl.classList.remove("error");
      statusEl.textContent = "Завантаження...";
      resultsEl.innerHTML = "";

      try {
        const response = await fetch(url);
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Помилка запиту до API");
        }
        statusEl.textContent = `Знайдено рекомендацій: ${data.recommendations.length}`;
        renderCards(data.recommendations);
      } catch (error) {
        statusEl.classList.add("error");
        statusEl.textContent = `Помилка: ${error.message}`;
      }
    }

    btn.addEventListener("click", loadRecommendations);
    loadRecommendations();
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)


@app.get("/recommend")
def recommend(
    top_k: int = Query(5, ge=1, le=100),
    archetype: Optional[str] = Query(None),
) -> dict:
    project_root = Path(__file__).resolve().parent.parent
    dataset_path = project_root / "data" / "raw" / "identities_sample.csv"

    if archetype is not None and archetype not in STATUS_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported archetype '{archetype}'. Allowed: {STATUS_TYPES}",
        )

    df = load_identities(str(dataset_path))
    recs_df = LEGACY_RECOMMENDER.recommend_top_teams(
        df,
        n_teams=1000,
        top_k=top_k,
        random_state=42,
        archetype=archetype,
    )

    recommendations = recs_df.to_dict(orient="records")
    recommendations = _format_recommendations(recommendations)

    return {
        "top_k": top_k,
        "archetype_filter": archetype,
        "dataset_rows": int(len(df)),
        "recommendations": recommendations,
    }



@app.get("/optimize")
def optimize_team(
    profile_id: str = Query("bleed"),
    team_size: int = Query(7, ge=1, le=7),
    top_teams: int = Query(1, ge=1, le=5),
    include_ego: bool = Query(False),
    fixed_identity_ids: list[str] | None = Query(None),
) -> dict:
    """Build optimized teams with optional fixed identities."""

    from src.recommender.combinatorial_optimizer import (
        optimize_build,
    )

    fixed_ids = fixed_identity_ids or []

    try:
        teams = optimize_build(
            profile_id=profile_id,
            team_size=team_size,
            top_teams=top_teams,
            include_ego=include_ego,
            fixed_identity_ids=fixed_ids,
        )
    except (ValueError, KeyError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    recommendations = []

    for team in teams:
        members = [
            {
                "sinner": member.sinner,
                "identity": member.display_name,
            }
            for member in team.member_details
        ]

        recommendations.append(
            {
                "rank": team.team_rank,
                "score": team.team_score,
                "members": members,
                "explanation": team.explanation_uk,
                "score_components": team.score_components,
            }
        )

    return {
        "profile_id": profile_id,
        "team_size": team_size,
        "fixed_identity_ids": fixed_ids,
        "teams_found": len(recommendations),
        "recommendations": recommendations,
    }

@app.get("/identities")
def list_identities(
    sinner: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    include_event_only: bool = Query(False),
) -> dict:
    """Return available identities for the team builder."""

    from src.recommender.quality_aware_recommender import (
        QualityAwareRecommender,
    )

   
    from src.recommender.playability_filter import (
        load_playability_audit,
        get_event_only_ids,
        validate_playability_coverage,
    )

    engine = QualityAwareRecommender()
    df = engine.identities.copy()

    audit = load_playability_audit()
    validate_playability_coverage(df, audit)

    event_only_ids = get_event_only_ids(audit)

    if not include_event_only:
        df = df[
            ~df["id_code"].astype(str).isin(event_only_ids)
        ].copy()

    if sinner:
        df = df[
            df["sinner"].str.casefold() == sinner.casefold()
        ]

    if search:
        df = df[
            df["display_name"].str.contains(
                search,
                case=False,
                regex=False,
                na=False,
            )
        ]

    df = df.sort_values(
        by=["sinner", "display_name"]
    )

    identities = []

    for _, row in df.iterrows():
        verified_value = row.get("is_verified", False)

        identities.append(
            {
                "id_code": str(row["id_code"]),
                "display_name": str(row["display_name"]),
                "sinner": str(row["sinner"]),
                "archetype": str(row.get("archetype", "")),
                "is_verified": str(verified_value).strip().lower()
                in ("true", "1", "yes"),
            }
        )

    return {
        "total": len(identities),
        "identities": identities,
    }

@app.get("/builder", response_class=HTMLResponse)
def team_builder_page() -> HTMLResponse:
    project_root = Path(__file__).resolve().parent.parent
    html_path = project_root / "web" / "builder.html"

    if not html_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Builder HTML file not found",
        )

    html = html_path.read_text(encoding="utf-8")
    return HTMLResponse(content=html)
