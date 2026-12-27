from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


async def http_error_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "error": {
                "message": (
                    exc.detail
                    if isinstance(exc.detail, str)
                    else "Request failed"
                ),
                "type": "http_error",
                "code": exc.status_code,
                "request_id": getattr(
                    request.state, "request_id", None
                ),
            }
        },
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "message": "Invalid request parameters",
                "type": "validation_error",
                "code": 422,
                "request_id": getattr(
                    request.state, "request_id", None
                ),
                "fields": [
                    {
                        "location": list(error["loc"]),
                        "type": error["type"],
                    }
                    for error in exc.errors()
                ],
            }
        },
    )


async def internal_error_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "message": "Internal server error",
                "type": "server_error",
                "code": 500,
                "request_id": getattr(
                    request.state, "request_id", None
                ),
            }
        },
    )