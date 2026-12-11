from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorDetails(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    error: ErrorDetails
    request_id: UUID | None = None


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, request_id: UUID | None = None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id


def error_response(error: ApiError) -> JSONResponse:
    body = {"error": {"code": error.code, "message": error.message}}
    if error.request_id is not None:
        body["request_id"] = str(error.request_id)
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
    return JSONResponse(body, status_code=error.status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, error: ApiError) -> JSONResponse:
        return error_response(error)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return error_response(ApiError(422, "VALIDATION_ERROR", "요청 형식 또는 입력값을 확인해 주세요."))

    @app.exception_handler(Exception)
    async def handle_internal(_request: Request, _error: Exception) -> JSONResponse:
        return error_response(ApiError(500, "INTERNAL_ERROR", "요청 처리 중 오류가 발생했습니다."))
