#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v psql > /dev/null; then
  sudo apt-get update
  sudo apt-get install -y postgresql postgresql-contrib
fi
sudo service postgresql start

PASS="${DB_PASSWORD:-$(openssl rand -hex 12)}"

(cd /tmp && sudo -u postgres psql -v ON_ERROR_STOP=1 -v pass="$PASS" <<'SQL'
SELECT 'CREATE ROLE taskqueue LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'taskqueue') \gexec
ALTER ROLE taskqueue PASSWORD :'pass';
SELECT 'CREATE DATABASE taskqueue OWNER taskqueue' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'taskqueue') \gexec
SELECT 'CREATE DATABASE taskqueue_test OWNER taskqueue' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'taskqueue_test') \gexec
SQL
)

umask 077
cat > .env <<EOF
DATABASE_URL=postgresql://taskqueue:${PASS}@localhost:5432/taskqueue
TEST_DATABASE_URL=postgresql://taskqueue:${PASS}@localhost:5432/taskqueue_test
EOF

echo "Готово: роль taskqueue, базы taskqueue и taskqueue_test созданы, параметры записаны в .env"
