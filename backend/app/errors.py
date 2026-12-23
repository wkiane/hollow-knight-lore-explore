"""Formato de erro do contrato: {"error": {"code": "...", "message": "..."}}."""

import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

INTERNAL_MESSAGE = "erro interno"


class ApiError(HTTPException):
    """Erro com código próprio. A mensagem chega ao cliente até em 5xx: nada interno nela."""

    def __init__(
        self, status: int, code: str, message: str, headers: Mapping[str, str] | None = None
    ) -> None:
        super().__init__(status, message, headers)
        self.code = code


def error_response(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers)


def _code_for(status: int) -> str:
    """404 vira NOT_FOUND; 500 vira INTERNAL_ERROR."""
    return "INTERNAL_ERROR" if status == 500 else HTTPStatus(status).name


async def _http_error(request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc, ApiError):
        return error_response(exc.status_code, exc.code, exc.detail, exc.headers)
    message = exc.detail
    if exc.status_code >= 500:
        logger.error("%s %s: %s", request.method, request.url.path, exc.detail)
        message = INTERNAL_MESSAGE
    return error_response(exc.status_code, _code_for(exc.status_code), message, exc.headers)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0]
    if first["type"] == "json_invalid":
        return error_response(400, "BAD_REQUEST", "JSON inválido")
    # loc é ("body", "campo", ...) ou ("query", "campo").
    field = ".".join(str(part) for part in first["loc"][1:]) or str(first["loc"][0])
    return error_response(422, "VALIDATION_ERROR", f"campo inválido: {field}")


class CatchErrorsMiddleware:
    """Transforma exceção não tratada em 500 no formato do contrato.

    Fica por dentro do CORS. Um exception_handler(Exception) do FastAPI roda por
    fora dele, e o navegador bloquearia a resposta sem os headers de CORS.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def track_start(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track_start)
        except Exception:
            if started:  # tarde demais para trocar a resposta
                raise
            logger.exception("%s %s", scope["method"], scope["path"])
            await error_response(500, "INTERNAL_ERROR", INTERNAL_MESSAGE)(scope, receive, send)


def register_error_handling(app: FastAPI) -> None:
    app.exception_handler(HTTPException)(_http_error)
    app.exception_handler(RequestValidationError)(_validation_error)
    app.add_middleware(CatchErrorsMiddleware)
