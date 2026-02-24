# Fission FastAPI 빌더 이미지 (fission-fastapi-builder)
#
# 함수 패키지(zip)를 받아 pip install 후 배포 패키지를 생성.
# 공식 fission/python-builder 역할과 동일.
#
# 빌드:
#   docker build -f docker/Dockerfile.builder -t ghcr.io/junsik/fission-fastapi-builder:3.13 .
# 푸시:
#   docker push ghcr.io/junsik/fission-fastapi-builder:3.13

FROM python:3.13-slim

WORKDIR /app

# 빌드 도구
RUN pip install --no-cache-dir uv

# Fission 빌더 서버 (공식 이미지와 동일한 HTTP API 제공)
RUN pip install --no-cache-dir \
    fastapi==0.115.* \
    uvicorn[standard]==0.34.*

COPY docker/builder_server.py /app/builder_server.py

ENV PYTHONUNBUFFERED=1

EXPOSE 8888

CMD ["python", "builder_server.py"]
