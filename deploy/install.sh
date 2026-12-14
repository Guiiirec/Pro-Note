#!/usr/bin/env bash
# Installation sur un VPS Debian/Ubuntu (à lancer en root depuis le dossier du projet cloné).
set -euo pipefail
APP=/opt/pronote-plus

apt-get update
apt-get install -y python3 python3-venv nginx certbot python3-certbot-nginx
timedatectl set-timezone Europe/Paris || true

id pronote >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin pronote
mkdir -p "$APP"
cp -r app wsgi.py requirements.txt "$APP"/
mkdir -p "$APP/instance"
python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install --upgrade pip
"$APP/.venv/bin/pip" install -r "$APP/requirements.txt"

if [ ! -f "$APP/.env" ]; then
  cp .env.example "$APP/.env"
  SK=$("$APP/.venv/bin/python" -c "import secrets;print(secrets.token_hex(32))")
  EK=$("$APP/.venv/bin/python" -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())")
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$SK|; s|^ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$EK|" "$APP/.env"
  echo ">> $APP/.env créé : renseigne INVITE_CODE et, en secours, GEMINI_API_KEY."
fi
chown -R pronote:pronote "$APP"
chmod 600 "$APP/.env"

cp deploy/pronote-plus.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now pronote-plus

cp deploy/nginx.conf /etc/nginx/sites-available/pronote-plus
ln -sf /etc/nginx/sites-available/pronote-plus /etc/nginx/sites-enabled/pronote-plus
# Modèle IA local pré-installé (désactiver avec SKIP_MODEL=1)
if [ "${SKIP_MODEL:-0}" != "1" ]; then
  APP_ENV="$APP/.env" bash deploy/setup-model.sh || echo "!! Modèle local non installé : Gemini sera utilisé si GEMINI_API_KEY est renseignée."
fi

echo ">> Modifie server_name dans /etc/nginx/sites-available/pronote-plus, puis :"
echo "   nginx -t && systemctl reload nginx && certbot --nginx -d ton-domaine"
