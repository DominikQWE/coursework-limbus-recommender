from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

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
    }


@app.get("/archetypes")
def archetypes() -> dict:
    return {"archetypes": STATUS_TYPES}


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
