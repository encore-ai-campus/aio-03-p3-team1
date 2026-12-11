from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class Readiness(BaseModel):
    status: Literal["ready", "not_ready"]


router = APIRouter(tags=["상태 확인"])


@router.get("/health/ready", response_model=Readiness, responses={503: {"model": Readiness}})
def readiness(request: Request):
    if request.app.state.database.ready():
        return Readiness(status="ready")
    return JSONResponse({"status": "not_ready"}, status_code=503)
