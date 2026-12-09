#!/usr/bin/env bash
# Run as root on the deployment server with the Actions public SSH key.
set -euo pipefail

[[ "$(id -u)" -eq 0 && "$#" -eq 1 ]] || { echo "Usage: sudo bash $0 PUBLIC_KEY_FILE" >&2; exit 1; }
root=/opt/ritual-crm-actions
account=ritualcrm_deploy
service=ritual-crm-actions.service
source_dir="$(cd "$(dirname "$0")" && pwd)"
read -r key_type key_body _ < "$1"
[[ "$key_type" == ssh-ed25519 && "$key_body" =~ ^[A-Za-z0-9+/=]+$ ]]
ssh-keygen -l -f "$1" >/dev/null
command -v curl openssl runuser visudo
python3 -m venv --help >/dev/null
if [[ ! -f "$root/shared/.env" ]] && ss -H -ltn 'sport = :43124' | grep -q .; then
  echo "Port 43124 is already in use. Check the existing service before bootstrapping." >&2
  exit 1
fi
if ! id "$account" >/dev/null 2>&1; then
  adduser --disabled-password --gecos '' "$account"
fi

install -d -o root -g root -m 755 "$root"
install -d -o "$account" -g "$account" -m 755 "$root/releases" "$root/live" "$root/shared/media"
install -d -o root -g "$account" -m 750 "$root/shared"
install -d -o root -g root -m 755 /usr/local/lib/ritual-crm
install -o root -g root -m 755 "$source_dir/receive-release.sh" /usr/local/lib/ritual-crm/receive-release

if [[ ! -f "$root/shared/.env" ]]; then
  runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 <<'SQL'
SELECT 'CREATE ROLE ritualcrm_deploy LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ritualcrm_deploy') \gexec
SELECT 'CREATE DATABASE ritualcrm_deploy OWNER ritualcrm_deploy'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'ritualcrm_deploy') \gexec
SQL
  runuser -u "$account" -- psql -X -v ON_ERROR_STOP=1 -d "$account" -c 'SELECT 1' >/dev/null
  (
    umask 027
    printf '%s\n' \
      "DATABASE_URL=postgresql://$account@/$account" \
      "SECRET_KEY=$(openssl rand -hex 48)" \
      'DEBUG=0' 'DEMO_LOGIN=0' 'ALLOWED_HOSTS=127.0.0.1,localhost' 'SERVE_FRONTEND=1' \
      > "$root/shared/.env"
  )
fi
chown root:"$account" "$root/shared/.env"
chmod 640 "$root/shared/.env"

key_dir="/home/$account/.ssh"
install -d -o "$account" -g "$account" -m 700 "$key_dir"
printf 'restrict,command="/usr/local/lib/ritual-crm/receive-release" %s %s\n' "$key_type" "$key_body" > "$key_dir/authorized_keys"
chown "$account:$account" "$key_dir/authorized_keys"
chmod 600 "$key_dir/authorized_keys"

sudo_rule="$(mktemp)"
trap 'rm -f -- "$sudo_rule"' EXIT
printf '%s ALL=(root) NOPASSWD: /usr/bin/systemctl restart %s, /usr/bin/bash /opt/ritual-crm-actions/live/current/deploy/install-nginx-site.sh\n' "$account" "$service" > "$sudo_rule"
visudo -cf "$sudo_rule" >/dev/null
install -o root -g root -m 440 "$sudo_rule" /etc/sudoers.d/ritual-crm-actions

sed -e "s|__ROOT__|$root/live/current|g" \
  -e "/^\[Service\]/a User=$account\nGroup=$account" \
  "$source_dir/ritual-crm.service" > "/etc/systemd/system/$service"
systemctl daemon-reload
systemctl enable "$service"
echo "Server ready for the first GitHub Actions deployment."
