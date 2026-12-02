#!/usr/bin/env bash
# Готовит распакованный каталог к запуску: окружение, сборка, миграции.
# Службу и nginx ставит только с флагами и только от root.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

SERVICE=0
NGINX=0
DEMO=0
ADMIN_USER=""
HOST_NAME="_"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --service) SERVICE=1 ;;
    --nginx) NGINX=1 ;;
    --demo) DEMO=1 ;;
    --admin)
      ADMIN_USER="${2:-}"
      shift
      ;;
    --host)
      HOST_NAME="${2:-_}"
      shift
      ;;
    *)
      echo "Неизвестный аргумент: $1"
      echo "Использование: deploy/install.sh [--service] [--nginx] [--host имя] [--demo] [--admin логин]"
      exit 1
      ;;
  esac
  shift
done

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Создан .env из примера. Заполните DATABASE_URL и SECRET_KEY, затем запустите скрипт снова."
  exit 1
fi

if ! command -v python3 >/dev/null; then
  echo "Нужен Python 3.12."
  exit 1
fi
if ! command -v npm >/dev/null; then
  echo "Нужен Node.js, чтобы собрать кабинет."
  exit 1
fi

python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt

(
  cd frontend
  if [[ -f package-lock.json ]]; then
    npm ci
  else
    npm install
  fi
  npm run build
)

python backend/manage.py migrate --noinput
python backend/manage.py collectstatic --noinput

if [[ "$DEMO" -eq 1 ]]; then
  python backend/manage.py seed_demo
fi

if [[ -n "$ADMIN_USER" ]]; then
  export ADMIN_USER
  EXISTS="$(python backend/manage.py shell -c 'import os; from django.contrib.auth import get_user_model; print(int(get_user_model().objects.filter(username=os.environ["ADMIN_USER"]).exists()))')"
  if [[ "$EXISTS" == "0" ]]; then
    PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(18))')"
    DJANGO_SUPERUSER_PASSWORD="$PASSWORD" python backend/manage.py createsuperuser --noinput --username "$ADMIN_USER" --email "${ADMIN_USER}@localhost"
    echo "Сотрудник ${ADMIN_USER} создан. Пароль (больше не покажется): ${PASSWORD}"
  else
    echo "Сотрудник ${ADMIN_USER} уже есть, пароль не менял."
  fi
fi

if [[ "$SERVICE" -eq 1 || "$NGINX" -eq 1 ]]; then
  if [[ "$(id -u)" -ne 0 ]]; then
    echo "Службу и nginx ставит root: sudo bash deploy/install.sh --service --nginx --host имя"
    exit 1
  fi
fi

if [[ "$SERVICE" -eq 1 ]]; then
  sed "s|__ROOT__|${ROOT}|g" deploy/ritual-crm.service > /etc/systemd/system/ritual-crm.service
  systemctl daemon-reload
  systemctl enable --now ritual-crm.service
  systemctl --no-pager --full status ritual-crm.service || true
fi

if [[ "$NGINX" -eq 1 ]]; then
  sed -e "s|__ROOT__|${ROOT}|g" -e "s|__HOST__|${HOST_NAME}|g" deploy/nginx.conf > /etc/nginx/sites-available/ritual-crm
  ln -sfn /etc/nginx/sites-available/ritual-crm /etc/nginx/sites-enabled/ritual-crm
  nginx -t
  systemctl reload nginx
fi

echo "Готово. Проверка: curl -sS http://127.0.0.1:43124/api/health/"
echo "Кабинет: соберите nginx с deploy/nginx.conf или откройте порт службы, если в .env стоит SERVE_FRONTEND=1."
