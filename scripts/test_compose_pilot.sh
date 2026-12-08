#!/usr/bin/env bash
# Disposable, local-only smoke test. Never targets an existing Compose project.
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
work=$(mktemp -d)
project="event-pilot-test-$(basename "$work" | tr '[:upper:].' '[:lower:]-')"
image="$project:local"
compose() { docker compose --project-name "$project" -f "$work/compose.yaml" "$@"; }
cleanup() {
  compose down --volumes >/dev/null 2>&1 || true
  rm -f -- "$work/compose.yaml"
  rmdir -- "$work"
}
trap cleanup EXIT

docker build -t "$image" "$repo"
sed -e "s|ghcr.io/kc-sspw/appka-eventowa:REPLACE_WITH_RELEASE|$image|" \
  -e 's/127\.0\.0\.1:8000:8000/127.0.0.1::8000/' \
  -e 's/REPLACE_WITH_RANDOM_DATABASE_PASSWORD/pilot-smoke-db-only/' \
  -e 's/REPLACE_WITH_RANDOM_DJANGO_SECRET_AT_LEAST_32_CHARACTERS/pilot-smoke-secret-not-for-deployments-12345/' \
  -e 's/REPLACE_WITH_FERNET_KEY/cGlsb3Qtc21va2UtdGVzdC1rZXktb25seS0xMjM0NTY=/' \
  -e 's/REPLACE_WITH_GOOGLE_OAUTH_CLIENT_ID/smoke-test-client/' \
  -e 's/REPLACE_WITH_GOOGLE_OAUTH_CLIENT_SECRET/smoke-test-secret/' \
  "$repo/compose.pilot.yaml" > "$work/compose.yaml"
cd "$work"
compose config --quiet
compose up -d --wait --wait-timeout 240
compose exec -T worker python manage.py storage_worker --once
compose exec -T web python manage.py shell -c "from datetime import timedelta; from django.utils import timezone; from events.models import Event; now=timezone.now(); Event.objects.create(slug='pilot-a',name='Synthetic pilot',starts_at=now,ends_at=now+timedelta(days=1))"
compose exec -T worker sh -c 'printf smoke > /app/.private/smoke-volume'
compose up -d --force-recreate --wait --wait-timeout 240
address=$(compose port web 8000)
code() { curl --silent --show-error --output /dev/null --write-out '%{http_code}' "http://$address/$1" -H "Host: $2" "${@:3}"; }
[[ $(code health/ready platform.example.org -H 'X-Forwarded-Proto: https') == 200 ]]
[[ $(code eventy/pilot-a/auth/login platform.example.org -H 'X-Forwarded-Proto: https') == 200 ]]
[[ $(code eventy/pilot-a platform.example.org -H 'X-Forwarded-Proto: https') == 302 ]]
[[ $(code eventy/_static/siw/SourceSans3.woff2 platform.example.org -H 'X-Forwarded-Proto: https') == 200 ]]
[[ $(code eventy/unknown/auth/login platform.example.org -H 'X-Forwarded-Proto: https') == 404 ]]
[[ $(code eventy/pilot-a/auth/login platform.example.org) == 301 ]]
compose exec -T web sh -c 'test "$(cat /app/.private/smoke-volume)" = smoke'
compose exec -T worker python manage.py storage_worker --once
