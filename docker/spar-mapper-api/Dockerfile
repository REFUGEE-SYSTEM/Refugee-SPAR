FROM python:3.12.11-alpine3.22@sha256:efcdfa6a6b2fd2afb9c7dfa9a5b288a6f68338b5cfdebe6b637d986067d85757

ARG FASTAPI_COMMON_COMMIT=9cf451311e0df2e4efed93531788120a5eeec60d

RUN apk add --no-cache curl git postgresql16-client

WORKDIR /app

RUN pip install --upgrade pip setuptools && \
    pip install --no-cache-dir \
        "greenlet==3.5.6" \
        "jinja2==3.1.6" \
        "packaging==26.4" \
        "asyncpg==0.32.0" \
        "psycopg2-binary==2.9.13" \
        "psycopg[binary]==3.3.9" \
        "celery==5.7.0" \
        "gunicorn==22.0.0" \
        "git+https://github.com/openg2p/openg2p-fastapi-common@${FASTAPI_COMMON_COMMIT}#subdirectory=openg2p-fastapi-common" \
        "git+https://github.com/openg2p/openg2p-fastapi-common@${FASTAPI_COMMON_COMMIT}#subdirectory=openg2p-fastapi-auth" \
        "git+https://github.com/openg2p/openg2p-fastapi-common@${FASTAPI_COMMON_COMMIT}#subdirectory=openg2p-fastapi-auth-models" \
        "git+https://github.com/openg2p/openg2p-fastapi-common@${FASTAPI_COMMON_COMMIT}#subdirectory=openg2p-fastapi-partner-auth"

COPY vendor/spar/models /src/models
COPY vendor/spar/mapper-core /src/mapper-core
COPY vendor/spar/mapper-partner-api /src/mapper-partner-api

RUN pip install --no-cache-dir --no-deps \
        /src/models \
        /src/mapper-core \
        /src/mapper-partner-api

ENV PYTHONUNBUFFERED=1
WORKDIR /src/mapper-partner-api

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
