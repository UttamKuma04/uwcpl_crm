#!/bin/bash
# Issue a Let's Encrypt certificate and put the stack behind HTTPS.
#
# A bare EC2 instance has no domain, so there is nothing for a certificate
# authority to validate. nip.io solves that: <ip>.nip.io resolves to <ip>, so
# Let's Encrypt can verify control of the address over HTTP-01 without anyone
# buying a domain.
#
# Run on the instance:  sudo bash deploy/aws/enable-tls.sh
set -euo pipefail

APP_DIR=/opt/uwcpl-crm
CERT_VOLUME=uwcpl-letsencrypt
WEBROOT_VOLUME=uwcpl-certbot-www
COMPOSE="docker compose -f docker-compose.prod.yml --env-file .env.prod"
COMPOSE_TLS="docker compose -f docker-compose.prod.yml -f docker-compose.tls.yml --env-file .env.prod"

cd "$APP_DIR"

TOKEN=$(curl -sX PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
PUBLIC_IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/public-ipv4)
HOST="${PUBLIC_IP}.nip.io"
echo "==> issuing a certificate for ${HOST}"

docker volume create "$CERT_VOLUME" >/dev/null
docker volume create "$WEBROOT_VOLUME" >/dev/null

# Standalone rather than webroot: it needs port 80, which means stopping nginx
# for a few seconds, but it avoids the chicken-and-egg of nginx refusing to
# start with an ssl_certificate path that does not exist yet.
echo "==> stopping web briefly to free port 80"
$COMPOSE stop web || true

CERTBOT_EMAIL="${CERTBOT_EMAIL:-}"
if [ -n "$CERTBOT_EMAIL" ]; then
  EMAIL_ARGS="--email ${CERTBOT_EMAIL}"
else
  # No address is collected unless one is supplied; the trade-off is no expiry
  # warnings, which the renewal timer below makes moot.
  EMAIL_ARGS="--register-unsafely-without-email"
fi

docker run --rm \
  -p 80:80 \
  -v "${CERT_VOLUME}:/etc/letsencrypt" \
  -v "${WEBROOT_VOLUME}:/var/www/certbot" \
  certbot/certbot certonly --standalone \
    -d "$HOST" \
    --agree-tos --non-interactive $EMAIL_ARGS \
    --keep-until-expiring

echo "==> rendering the nginx TLS config for ${HOST}"
mkdir -p deploy/generated
sed "s/SERVER_NAME/${HOST}/g" frontend/deploy/nginx-tls.conf > deploy/generated/nginx-tls.conf

echo "==> switching the app to HTTPS"
sed -i "s|^DJANGO_HTTPS=.*|DJANGO_HTTPS=True|" .env.prod
sed -i "s|^CORS_ALLOWED_ORIGINS=.*|CORS_ALLOWED_ORIGINS=https://${HOST}|" .env.prod

$COMPOSE_TLS up -d

echo "==> installing the renewal timer"
cat > /etc/systemd/system/uwcpl-certbot-renew.service <<UNIT
[Unit]
Description=Renew the UWCPL CRM certificate

[Service]
Type=oneshot
WorkingDirectory=${APP_DIR}
# webroot for renewal: nginx stays up and serves the challenge from the shared
# volume, so there is no downtime after the first issuance.
ExecStart=/usr/bin/docker run --rm \\
  -v ${CERT_VOLUME}:/etc/letsencrypt \\
  -v ${WEBROOT_VOLUME}:/var/www/certbot \\
  certbot/certbot renew --webroot --webroot-path /var/www/certbot --quiet
ExecStartPost=/usr/bin/docker compose -f ${APP_DIR}/docker-compose.prod.yml -f ${APP_DIR}/docker-compose.tls.yml --env-file ${APP_DIR}/.env.prod exec -T web nginx -s reload
UNIT

cat > /etc/systemd/system/uwcpl-certbot-renew.timer <<'UNIT'
[Unit]
Description=Twice-daily certificate renewal check

[Timer]
OnCalendar=*-*-* 03,15:00:00
RandomizedDelaySec=1h
Persistent=true

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now uwcpl-certbot-renew.timer

echo
echo "TLS ENABLED: https://${HOST}"
