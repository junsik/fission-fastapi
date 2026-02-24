"""Fission FastAPI 환경 서버

Fission 공식 Flask server.py를 FastAPI/uvicorn 기반으로 재구현.

프로토콜:
- GET  /healthz          → 200 "OK"
- POST /specialize       → v1 specialization (레거시)
- POST /v2/specialize    → v2 specialization (entrypoint JSON)
- ANY  /*                → 로드된 사용자 함수(FastAPI 앱)로 프록시
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import signal
import sys
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("fission.server")

STATE_FILE = Path("/userfunc/state.json")

# 로드된 사용자 앱 (FastAPI ASGI callable 또는 일반 callable)
_user_app: Any = None

server = FastAPI(title="Fission FastAPI Runtime", docs_url=None, redoc_url=None)


# ---------------------------------------------------------------------------
# 헬스체크
# ---------------------------------------------------------------------------

@server.get("/healthz")
async def healthz() -> PlainTextResponse:
    return PlainTextResponse("OK")


# ---------------------------------------------------------------------------
# Specialization
# ---------------------------------------------------------------------------

def _load(filepath: str, handler: str) -> Any:
    """filepath 모듈에서 handler(module.function 또는 module) 를 로드."""
    src = Path(filepath)
    if src.is_dir():
        # 디렉토리 패키지 → sys.path에 추가 후 모듈 임포트
        sys.path.insert(0, str(src))
        parts = handler.split(".")
        module_name = ".".join(parts[:-1]) if len(parts) > 1 else parts[0]
        attr = parts[-1] if len(parts) > 1 else None
    else:
        sys.path.insert(0, str(src.parent))
        module_name = src.stem
        parts = handler.split(".")
        attr = parts[-1] if len(parts) > 1 else None

    logger.info("모듈 로드: %s (attr=%s)", module_name, attr)
    mod = importlib.import_module(module_name)
    return getattr(mod, attr) if attr else mod


@server.post("/specialize")
async def specialize_v1() -> PlainTextResponse:
    """v1 specialization: /userfunc/user 에서 함수 로드."""
    global _user_app
    sys.path.insert(0, "/userfunc/user")
    import user  # noqa: PLC0415
    _user_app = getattr(user, "main", user)
    logger.info("v1 specialization 완료")
    return PlainTextResponse("OK")


@server.post("/v2/specialize")
async def specialize_v2(request: Request) -> PlainTextResponse:
    """v2 specialization: JSON { filepath, functionName } 으로 함수 로드."""
    global _user_app
    body = await request.json()
    filepath = body.get("filepath", "/userfunc/user")
    handler = body.get("functionName", "main")
    logger.info("v2 specialization: filepath=%s handler=%s", filepath, handler)
    _user_app = _load(filepath, handler)

    # 상태 저장 (재시작 복구용)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"filepath": filepath, "functionName": handler}))

    logger.info("v2 specialization 완료")
    return PlainTextResponse("OK")


# ---------------------------------------------------------------------------
# 사용자 함수 프록시
# ---------------------------------------------------------------------------

@server.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
)
async def proxy(request: Request, path: str) -> Response:  # noqa: ARG001
    if _user_app is None:
        return JSONResponse({"error": "함수가 아직 로드되지 않았습니다"}, status_code=500)

    # 사용자 앱이 FastAPI/Starlette ASGI 앱이면 직접 호출
    if callable(getattr(_user_app, "__call__", None)) and hasattr(_user_app, "routes"):
        # ASGI 앱 — scope/receive/send 방식으로 위임
        scope = request.scope
        receive = request.receive
        response_holder: dict[str, Any] = {}
        body_parts: list[bytes] = []

        async def send(message: dict) -> None:
            if message["type"] == "http.response.start":
                response_holder["status"] = message["status"]
                response_holder["headers"] = message.get("headers", [])
            elif message["type"] == "http.response.body":
                body_parts.append(message.get("body", b""))

        await _user_app(scope, receive, send)
        raw_body = b"".join(body_parts)
        headers = {
            k.decode(): v.decode()
            for k, v in response_holder.get("headers", [])
        }
        return Response(
            content=raw_body,
            status_code=response_holder.get("status", 200),
            headers=headers,
        )

    # 일반 callable — 직접 호출 (레거시 호환)
    result = _user_app()
    if isinstance(result, Response):
        return result
    return JSONResponse(result)


# ---------------------------------------------------------------------------
# 시작 시 상태 복구
# ---------------------------------------------------------------------------

def _restore_state() -> None:
    global _user_app
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text())
            _user_app = _load(state["filepath"], state["functionName"])
            logger.info("이전 specialization 상태 복구 완료")
        except Exception as exc:
            logger.warning("상태 복구 실패: %s", exc)


def _cleanup(signum: int, frame: Any) -> None:  # noqa: ARG001
    if STATE_FILE.exists():
        STATE_FILE.unlink(missing_ok=True)
    sys.exit(0)


signal.signal(signal.SIGINT, _cleanup)
signal.signal(signal.SIGTERM, _cleanup)

if __name__ == "__main__":
    _restore_state()
    port = int(os.getenv("FISSION_RUNTIME_PORT", "8888"))
    logger.info("Fission FastAPI 런타임 시작 (port=%d)", port)
    uvicorn.run(server, host="0.0.0.0", port=port, log_level="warning")  # noqa: S104
