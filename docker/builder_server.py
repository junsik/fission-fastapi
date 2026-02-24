"""Fission 빌더 서버

Fission이 함수 패키지를 빌드할 때 POST /build 를 호출한다.
SRC_PKG에 압축 해제된 소스를 pip install 후 DEPLOY_PKG로 복사.

공식 fission python-builder와 동일한 HTTP API를 제공한다.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("fission.builder")

app = FastAPI(title="Fission FastAPI Builder", docs_url=None, redoc_url=None)


@app.get("/healthz")
async def healthz() -> PlainTextResponse:
    return PlainTextResponse("OK")


@app.post("/build")
async def build(request: Request) -> JSONResponse:
    """함수 패키지 빌드.

    Fission은 다음 JSON을 전송한다:
    { "srcPkg": "/userfunc/src", "deployPkg": "/userfunc/deploy", "buildCmd": "./build.sh" }
    """
    body = await request.json()
    src_pkg = body.get("srcPkg", os.getenv("SRC_PKG", "/userfunc/src"))
    deploy_pkg = body.get("deployPkg", os.getenv("DEPLOY_PKG", "/userfunc/deploy"))
    build_cmd = body.get("buildCmd", "./build.sh")

    logger.info("빌드 시작: src=%s deploy=%s cmd=%s", src_pkg, deploy_pkg, build_cmd)

    try:
        result = subprocess.run(
            build_cmd,
            shell=True,
            cwd=src_pkg,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "SRC_PKG": src_pkg,
                "DEPLOY_PKG": deploy_pkg,
            },
        )
        if result.returncode != 0:
            logger.error("빌드 실패:\n%s\n%s", result.stdout, result.stderr)
            return JSONResponse(
                {"error": "빌드 실패", "stdout": result.stdout, "stderr": result.stderr},
                status_code=500,
            )

        logger.info("빌드 완료")
        return JSONResponse({"status": "ok", "stdout": result.stdout})

    except Exception as exc:
        logger.exception("빌드 예외")
        return JSONResponse({"error": str(exc)}, status_code=500)


if __name__ == "__main__":
    port = int(os.getenv("FISSION_BUILDER_PORT", "8888"))
    logger.info("Fission FastAPI 빌더 시작 (port=%d)", port)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")  # noqa: S104
