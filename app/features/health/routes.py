from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class Readiness(BaseModel):
    status: Literal["ready", "not_ready"]


class Version(BaseModel):
    app_version: str


router = APIRouter(tags=["상태 확인"])


@router.get("/api/version", response_model=Version)
async def version(request: Request):
    """DB와 상관없이 서버가 살아 있는지와 실행 중인 버전을 알려 준다."""
    return Version(app_version=request.app.state.settings.app_version)


@router.get("/health/ready", response_model=Readiness, responses={503: {"model": Readiness}})
def readiness(request: Request):
    if request.app.state.database.ready():
        return Readiness(status="ready")
    return JSONResponse({"status": "not_ready"}, status_code=503)
