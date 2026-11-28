#!/bin/bash
# Pull the latest main and redeploy.
#
#   sudo bash deploy/aws/redeploy.sh
#
# The one thing that makes this a script rather than a one-liner: the
# production images COPY the source in at build time — there is no bind mount,
# which is correct for a deployment but means `docker compose up -d` happily
# restarts the *old* image and reports success. Code changes need --build.
# Getting that wrong looks exactly like the change not working.
set -euo pipefail

APP_DIR=/opt/uwcpl-crm
cd "$APP_DIR"

echo "==> fetching"
git fetch --depth 1 origin main
git reset --hard origin/main

TOKEN=$(curl -sX PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
PUBLIC_IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/public-ipv4)
HOST="${PUBLIC_IP}.nip.io"

COMPOSE_FILES="-f docker-compose.prod.yml"
if [ -d /var/lib/docker/volumes/uwcpl-letsencrypt ]; then
  echo "==> TLS is enabled; rendering nginx config for ${HOST}"
  mkdir -p deploy/generated
  sed "s/SERVER_NAME/${HOST}/g" frontend/deploy/nginx-tls.conf > deploy/generated/nginx-tls.conf
  COMPOSE_FILES="$COMPOSE_FILES -f docker-compose.tls.yml"
fi

echo "==> rebuilding and restarting"
# shellcheck disable=SC2086
docker compose $COMPOSE_FILES --env-file .env.prod up -d --build

echo "==> waiting for readiness"
for _ in $(seq 1 30); do
  if curl -fsS -o /dev/null http://localhost/healthz 2>/dev/null \
     || curl -fsSk -o /dev/null https://localhost/healthz 2>/dev/null; then
    echo "    ready"
    break
  fi
  sleep 5
done

docker image prune -f >/dev/null 2>&1 || true
echo
echo "REDEPLOYED: https://${HOST}"
