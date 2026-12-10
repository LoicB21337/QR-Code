#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=db_user="$DA_DB_USER" \
  --set=db_password="$DA_DB_PASSWORD" \
  --set=db_name="$POSTGRES_DB" <<'SQL'
CREATE TABLE IF NOT EXISTS codes (
    id UUID PRIMARY KEY,
    code_type VARCHAR(20) NOT NULL,
    code_value TEXT NOT NULL,
    unique_key VARCHAR(2030) NOT NULL,
    read_count INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_codes_unique_key UNIQUE (unique_key)
);

CREATE INDEX IF NOT EXISTS idx_codes_updated_at ON codes(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_codes_code_type ON codes(code_type);
CREATE INDEX IF NOT EXISTS idx_codes_code_value ON codes(code_value);

CREATE ROLE :"db_user" LOGIN PASSWORD :'db_password';

GRANT CONNECT ON DATABASE :"db_name" TO :"db_user";
GRANT USAGE ON SCHEMA public TO :"db_user";
GRANT SELECT, INSERT, UPDATE ON TABLE codes TO :"db_user";
SQL
