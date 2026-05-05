from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from src.data_loader import load_identities
from src.feature_engineering import STATUS_TYPES
from src.recommender import recommend_top_teams


app = FastAPI(title="Limbus Recommender MVP")
SCORE_FIELDS = {"final_score", "syn", "aff", "clh", "sta", "spd"}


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
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
      table-layout: fixed;
    }
    th, td {
      border: 1px solid #e5e7eb;
      padding: 8px;
      text-align: left;
      vertical-align: top;
      word-wrap: break-word;
    }
    th {
      background: #f3f4f6;
      font-weight: 700;
    }
    td.score-final {
      font-weight: 700;
    }
    th.expl, td.expl {
      width: 280px;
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

    function renderTable(rows) {
      if (!rows || rows.length === 0) {
        resultsEl.innerHTML = "<p>Рекомендації не знайдено для заданого фільтра.</p>";
        return;
      }

      const headers = ["#", "ID команди", "Склад команди", "Архетип", "Оцінка", "Синергія", "Ресурси", "Clash", "Стійкість", "Швидкість", "Пояснення"];
      let html = "<table><thead><tr>";
      html += headers.map((h) => `<th class="${h === "explanation" ? "expl" : ""}">${h}</th>`).join("");
      html += "</tr></thead><tbody>";

      rows.forEach((row, idx) => {
        html += "<tr>";
        html += `<td>${idx + 1}</td>`;
        html += `<td>${escapeHtml(row.team_id ?? "")}</td>`;
        html += `<td>${escapeHtml(row.members ?? "")}</td>`;
        html += `<td>${escapeHtml(row.dominant_status ?? "")}</td>`;
        html += `<td class="score-final">${escapeHtml(row.final_score ?? "")}</td>`;
        html += `<td>${escapeHtml(row.syn ?? "")}</td>`;
        html += `<td>${escapeHtml(row.aff ?? "")}</td>`;
        html += `<td>${escapeHtml(row.clh ?? "")}</td>`;
        html += `<td>${escapeHtml(row.sta ?? "")}</td>`;
        html += `<td>${escapeHtml(row.spd ?? "")}</td>`;
        html += `<td class="expl">${escapeHtml(row.explanation ?? "")}</td>`;
        html += "</tr>";
      });

      html += "</tbody></table>";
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
        renderTable(data.recommendations);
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
    recs_df = recommend_top_teams(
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
