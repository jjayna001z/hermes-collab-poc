# Backend image (F-03): runs migration, seed and tests in Linux, and the API server from F-04.
# Build context is the repo root (see deploy/docker-compose.yml, service api-tools).
FROM python:3.12-slim

# no .pyc files in the mounted repo; print output straight away
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ssh-keygen is needed by the init_tenants.py tests
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-client \
    && rm -rf /var/lib/apt/lists/*

# install libraries first, so editing code does not trigger a reinstall
COPY requirements-dev.txt /tmp/req/requirements-dev.txt
COPY apps/api/requirements.txt /tmp/req/apps/api/requirements.txt
RUN pip install --no-cache-dir -r /tmp/req/requirements-dev.txt

WORKDIR /repo
