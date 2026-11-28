#!/bin/bash
# EC2 first-boot bootstrap. Runs as root via cloud-init; output lands in
# /var/log/cloud-init-output.log.
#
# The instance deploys itself from the public repository — there is no build
# artifact to copy up and no SSH key to manage. Secrets are generated here, on
# the box, so they exist nowhere else.
set -euxo pipefail

COMPOSE_VERSION=v2.32.4
REPO=https://github.com/UttamKuma04/uwcpl_crm.git
APP_DIR=/opt/uwcpl-crm

dnf update -y
dnf install -y docker git

# Compose v2 is not in the AL2023 repositories; install it as a CLI plugin.
mkdir -p /usr/libexec/docker/cli-plugins
curl -fsSL \
  "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-linux-x86_64" \
  -o /usr/libexec/docker/cli-plugins/docker-compose
chmod +x /usr/libexec/docker/cli-plugins/docker-compose

systemctl enable --now docker

# The Vite production build is the memory spike on this box. Swap keeps it off
# the OOM killer on a small instance.
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

rm -rf "$APP_DIR"
git clone --depth 1 "$REPO" "$APP_DIR"
cd "$APP_DIR"

# IMDSv2: fetch the public address this box is reachable on, so ALLOWED_HOSTS
# and CORS can be written without knowing it in advance.
TOKEN=$(curl -sX PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
PUBLIC_IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/public-ipv4)
# nip.io resolves <anything>.<ip>.nip.io to that IP, which gives a real
# hostname for Let's Encrypt without owning a domain.
PUBLIC_HOST="${PUBLIC_IP}.nip.io"

DJANGO_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(64))')
DB_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')

cat > "$APP_DIR/.env.prod" <<ENVFILE
DJANGO_SECRET_KEY=${DJANGO_SECRET}
DJANGO_ALLOWED_HOSTS=${PUBLIC_HOST},${PUBLIC_IP},localhost,127.0.0.1
# Starts HTTP-only because a bare instance has no certificate yet.
# deploy/aws/enable-tls.sh issues one and flips this to True.
DJANGO_HTTPS=False
CORS_ALLOWED_ORIGINS=http://${PUBLIC_HOST},https://${PUBLIC_HOST}
POSTGRES_DB=uwcpl
POSTGRES_USER=uwcpl
POSTGRES_PASSWORD=${DB_PASSWORD}
HTTP_PORT=80
WEB_CONCURRENCY=3
ESCALATION_MINUTES=30
# This is a review host: the demo accounts are the point of it.
AUTO_SEED=True
SEED_DEFAULT_PASSWORD=uwcpl@2026
ENVFILE
chmod 600 "$APP_DIR/.env.prod"

docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build

# Survive a reboot without needing cloud-init to run again.
cat > /etc/systemd/system/uwcpl-crm.service <<'UNIT'
[Unit]
Description=UWCPL CRM
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/uwcpl-crm
ExecStart=/usr/bin/docker compose -f docker-compose.prod.yml --env-file .env.prod up -d
ExecStop=/usr/bin/docker compose -f docker-compose.prod.yml --env-file .env.prod down

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable uwcpl-crm.service

echo "BOOTSTRAP COMPLETE: http://${PUBLIC_HOST}"
