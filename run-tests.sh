#!/bin/sh
set -eu

export POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-test-postgres}"
export DA_DB_PASSWORD="${DA_DB_PASSWORD:-test-app}"

python3 -m pytest -q tests/test_data_process.py
docker build -f tests/Dockerfile -t qr-data-access-tests .
docker run --rm qr-data-access-tests true

docker compose -f docker-compose.yml config >/dev/null
./test-api.sh
