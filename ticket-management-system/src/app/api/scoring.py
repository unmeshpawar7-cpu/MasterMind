"""Real-time scoring endpoint (Module 19): POST /api/v1/tickets/score, for logged-in users."""
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.security import require_role
from app.ml.serve import THRESHOLD, load_model, model_name, score_frame

router = APIRouter(tags=["model"])


class ScoreIn(BaseModel):
    """What we know at the moment of prediction (Module 17's features)."""
    estimate_hours: float = Field(ge=0)
    attachments: int = Field(ge=1)
    is_urgent: int = Field(ge=0, le=1)
    customer_past_breaches: int = Field(ge=0)
    queue_size: int = Field(ge=0)
    channel: Literal["email", "phone"]


class ScoreOut(BaseModel):
    score: float = Field(description="0 to 1: how likely breached_sla is, as ranked by the model")
    flag: bool = Field(description=f"score >= {THRESHOLD}")
    model: str
    threshold: float


@router.post("/api/v1/tickets/score", response_model=ScoreOut, dependencies=[Depends(require_role("viewer"))])
def score(body: ScoreIn) -> dict:
    """Score one record with the deployed model."""
    try:
        model = load_model()
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="No model deployed: run app.ml.train and app.ml.evaluate") from None
    # TODO 6: row = pd.DataFrame([body.model_dump()])
    #   result = score_frame(model, row).iloc[0]
    #   return {"score": float(result["score"]), "flag": bool(result["flag"]),
    #           "model": model_name(), "threshold": THRESHOLD}
    row = pd.DataFrame([body.model_dump()])
    result = score_frame(model, row).iloc[0]
    return {"score": float(result["score"]), "flag": bool(result["flag"]),
            "model": model_name(), "threshold": THRESHOLD}
