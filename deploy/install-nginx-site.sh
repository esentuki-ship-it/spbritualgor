#!/usr/bin/env bash
# Ставит сайт так, чтобы nginx сам отдавал скрипты и стили кабинета.
# Запуск от root на сервере, после выкладки:
#   sudo bash /opt/ritual-crm-actions/live/current/deploy/install-nginx-site.sh
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Нужен root: sudo bash deploy/install-nginx-site.sh" >&2
  exit 1
fi

source_dir="$(cd "$(dirname "$0")" && pwd)"
conf="$source_dir/ritual-crm.site.conf"
available=/etc/nginx/sites-available/crm.spbritualgor.ru.conf
enabled=/etc/nginx/sites-enabled/crm.spbritualgor.ru.conf

install -d -m 755 /etc/nginx/snippets
if [[ -f "$source_dir/cloudflare-real-ip.conf" ]]; then
  install -m 644 "$source_dir/cloudflare-real-ip.conf" /etc/nginx/snippets/cloudflare-real-ip.conf
fi
install -m 644 "$conf" "$available"

shopt -s nullglob
removed=()
for file in /etc/nginx/sites-enabled/*; do
  if [[ "$file" -ef "$available" || "$file" == "$enabled" ]]; then
    continue
  fi
  if grep -q 'server_name crm.spbritualgor.ru' "$file"; then
    mv "$file" "$file.bak-ritual"
    removed+=("$file")
  fi
done

ln -sfn "$available" "$enabled"
if ! nginx -t; then
  rm -f "$enabled"
  for file in "${removed[@]}"; do
    mv "$file.bak-ritual" "$file"
  done
  echo "Конфигурация nginx не прошла проверку, прежние сайты возвращены." >&2
  exit 1
fi
for file in "${removed[@]}"; do
  rm -f "$file.bak-ritual"
done
systemctl reload nginx
echo "Nginx отдаёт скрипты кабинета напрямую."
