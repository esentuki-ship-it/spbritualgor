#!/usr/bin/env bash
set -euo pipefail

root=/opt/ritual-crm-actions
service=ritual-crm-actions.service
if [[ ! "${SSH_ORIGINAL_COMMAND:-}" =~ ^deploy\ ([0-9a-f]{40})$ ]]; then
  echo "Expected a deployment command with a Git commit SHA." >&2
  exit 1
fi
commit="${BASH_REMATCH[1]}"
release="$root/releases/$commit"
current="$root/live/current"

exec 9>"$root/live/deploy.lock"
flock -n 9 || { echo "A deployment is already running." >&2; exit 1; }
previous="$(readlink "$current" || true)"
if [[ ! -r "$root/shared/.env" || ! -d "$root/shared/media" ]]; then
  echo "Server configuration is missing. Run deploy/bootstrap-actions.sh first." >&2
  exit 1
fi

restart() {
  sudo -n /usr/bin/systemctl restart "$service"
}

check_health() {
  local attempt
  for attempt in {1..15}; do
    if curl --fail --silent --max-time 2 http://127.0.0.1:43124/api/health/ >/dev/null; then
      return 0
    fi
    sleep 2
  done
  return 1
}

archive="$(mktemp)"
trap 'rm -f -- "$archive"' EXIT
cat > "$archive"
install_phone_nginx() {
  # sudoers разрешает только установщик из live/current, не путь внутри releases/.
  local installer="$root/live/current/deploy/install-nginx-site.sh"
  if [[ -f "$installer" ]]; then
    if sudo -n /usr/bin/bash "$installer"; then
      echo "Nginx serves cabinet files directly."
    else
      echo "Nginx was not reloaded. Run the site installer as root so phones do not load scripts through the application."
    fi
  fi
}

if [[ "$previous" == "$release" ]]; then
  if ! check_health; then
    restart
    check_health
  fi
  install_phone_nginx
  echo "Commit $commit is already active."
  exit 0
fi
if [[ ! -f "$release/.ready" ]]; then
  if [[ -e "$release" ]]; then
    rm -rf -- "$release"
  fi
  mkdir -- "$release"
  tar --extract --gzip --file "$archive" --directory "$release" \
    --no-same-owner --no-same-permissions
  test -f "$release/frontend/dist/index.html"
  ln -s "$root/shared/.env" "$release/.env"
  ln -s "$root/shared/media" "$release/backend/media"
  python3 -m venv "$release/.venv"
  "$release/.venv/bin/python" -m pip install -r "$release/backend/requirements.txt"
  "$release/.venv/bin/python" "$release/backend/manage.py" check
  "$release/.venv/bin/python" "$release/backend/manage.py" collectstatic --noinput
  touch "$release/.ready"
fi
"$release/.venv/bin/python" "$release/backend/manage.py" migrate --noinput

activate() {
  ln -sfn -- "$1" "$root/live/next"
  mv -Tf -- "$root/live/next" "$current"
}
activate "$release"
install_phone_nginx
if restart && check_health; then
  echo "Deployed and verified $commit."
  exit 0
fi

echo "Health check failed for $commit." >&2
if [[ -n "$previous" ]]; then
  activate "$previous"
  restart && check_health || echo "Previous release is also unhealthy." >&2
  echo "Restored the previous code. Database migrations remain applied." >&2
else
  rm -f -- "$current"
  echo "No previous release was available." >&2
fi
exit 1
