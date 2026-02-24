# Fission FastAPI 환경 이미지

Flask 기반 공식 Fission Python 환경을 FastAPI/uvicorn ASGI 기반으로 대체한 커스텀 이미지.

## 파일 구성

| 파일 | 역할 |
|------|------|
| `Dockerfile.env` | 런타임 환경 이미지 (`fission-fastapi-env`) |
| `Dockerfile.builder` | 빌더 이미지 (`fission-fastapi-builder`) |
| `server.py` | Fission 런타임 서버 (FastAPI) |
| `builder_server.py` | Fission 빌더 서버 (FastAPI) |

## 빌드 & 푸시

```bash
docker build -f docker/Dockerfile.env     -t ghcr.io/junsik/fission-fastapi-env:3.13     .
docker build -f docker/Dockerfile.builder -t ghcr.io/junsik/fission-fastapi-builder:3.13 .

docker push ghcr.io/junsik/fission-fastapi-env:3.13
docker push ghcr.io/junsik/fission-fastapi-builder:3.13
```

## server.py 동작 방식

Fission이 함수를 배포하면 다음 순서로 동작한다:

1. **빌드**: `fission-fastapi-builder`가 `build.sh`를 실행 → `pip install` + 소스 복사
2. **Specialize**: Fission이 `POST /v2/specialize`를 호출, `entrypoint`로 지정된 객체를 로드
3. **요청 프록시**: 이후 들어오는 모든 요청을 로드된 FastAPI ASGI 앱으로 위임

### 엔드포인트

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `GET` | `/healthz` | 헬스체크 |
| `POST` | `/specialize` | v1 specialization (레거시) |
| `POST` | `/v2/specialize` | v2 specialization (현재 사용) |
| `ANY` | `/*` | 사용자 FastAPI 앱으로 프록시 |

## 함수 entrypoint

`functions/parse.py`의 FastAPI `app` 객체를 entrypoint로 지정:

```bash
--entrypoint "functions.parse.app"
```

공식 Flask 환경의 `functions.parse.main`(callable) 방식과 달리,
ASGI 앱 객체를 직접 전달하여 uvicorn이 실행한다.

## 공식 이미지와의 차이점

| 항목 | 공식 fission/python-env | 이 이미지 |
|------|------------------------|-----------|
| Python | 3.11 | 3.13 |
| 웹 프레임워크 | Flask + bjoern/gevent (WSGI) | FastAPI + uvicorn (ASGI) |
| entrypoint | callable (`main`) | ASGI 앱 (`app`) |
| Swagger UI | 없음 | `/docs` (사용자 앱이 FastAPI인 경우) |
| 포트 | 8888 | 8888 |
