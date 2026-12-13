#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "Создаю виртуальное окружение .venv ..."
  python3 -m venv .venv
fi
source .venv/bin/activate
echo "Устанавливаю зависимости ..."
pip install -r requirements.txt > /dev/null

if [ -f .env ]; then
  set -a; source .env; set +a
fi
if [ -z "${TEST_DATABASE_URL:-}" ]; then
  echo "Не задан TEST_DATABASE_URL. Сначала выполните: bash scripts/setup_db.sh" >&2
  exit 2
fi

mkdir -p reports
pytest \
  --cov=app \
  --cov-report=term-missing \
  --cov-report=html:reports/coverage \
  --html=reports/tests.html --self-contained-html

echo
echo "HTML-отчёт по тестам:   reports/tests.html"
echo "HTML-отчёт по покрытию: reports/coverage/index.html"
