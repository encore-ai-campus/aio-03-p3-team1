#!/usr/bin/env bash
# EC2 서버에서 실행하는 배포 스크립트: sudo /opt/jupjup/server-deploy.sh api release-02
# 첫 번째 값은 api(백엔드) 또는 web(화면), 두 번째 값은 ECR에 올린 이미지 버전이다.
# 새 버전을 옆에서 먼저 켜 보고 정상일 때만 교체한다. 교체한 뒤 문제가 생기면 이전 버전으로 되돌린다.
set -euo pipefail
service="${1:-}"
tag="${2:-}"
[[ "$service" == api || "$service" == web ]] || { echo "api 또는 web을 적어 주세요." >&2; exit 1; }
[[ "$tag" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$ ]] || { echo "버전 이름이 올바르지 않습니다." >&2; exit 1; }
export PATH="$PATH:/snap/bin"
cd /opt/jupjup
mkdir -p -m 700 state
# 자동 복구(watchdog.py)나 다른 배포와 동시에 실행되지 않게 한다.
exec 9>.lock
flock -w 600 9 || { echo "다른 배포나 복구가 진행 중입니다." >&2; exit 1; }

region=ap-northeast-2
export AWS_DEFAULT_REGION="$region"
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$region.amazonaws.com"
image="$registry/jupjup-$service:$tag"

# 사이트 주소는 서버의 site-domain 파일에서 읽는다. 도메인을 바꾸려면 이 파일만 고치고 다시 배포한다.
domain="$(cat site-domain)"
[[ "$domain" =~ ^[a-z0-9.-]+$ ]] || { echo "site-domain 파일의 주소가 올바르지 않습니다." >&2; exit 1; }

umask 077
trap 'docker rm -f jupjup-preflight >/dev/null 2>&1 || true; rm -f .env.new .env.deploy.new' EXIT

# snap으로 설치한 aws는 파일로 바로 출력하면 빈 파일이 되므로 cat을 거친다.
aws ssm get-parameter --name /jupjup/api-env --with-decryption --query Parameter.Value --output text | cat > .env.new
grep -q '^DATABASE_URL=.' .env.new || { echo "비밀값을 받지 못했습니다." >&2; exit 1; }
chown 1000:1000 .env.new

current() { sed -n "s/^$1=//p" .env.deploy 2>/dev/null || true; }
api_tag="$(current API_TAG)"
web_tag="$(current WEB_TAG)"
if [[ "$service" == api ]]; then api_tag="$tag"; else web_tag="$tag"; fi
# 서버를 처음 만들 때는 다른 쪽 버전이 없으므로 같은 이름을 쓴다.
printf 'IMAGE_REGISTRY=%s\nAPI_TAG=%s\nWEB_TAG=%s\nSITE_DOMAIN=%s\n' \
  "$registry" "${api_tag:-$tag}" "${web_tag:-$tag}" "$domain" > .env.deploy.new

aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null 2>&1
docker pull --quiet "$image"

echo "새 버전을 먼저 켜 봅니다: $image"
docker rm -f jupjup-preflight >/dev/null 2>&1 || true
if [[ "$service" == api ]]; then
  docker run -d --name jupjup-preflight -v /opt/jupjup/.env.new:/app/.env:ro "$image" >/dev/null
  check=(python -c "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/health/ready', timeout=8)")
else
  docker run -d --name jupjup-preflight "$image" >/dev/null
  check=(wget -q -O /dev/null http://127.0.0.1:8080/)
fi
ready=no
for _ in $(seq 1 30); do
  if docker exec jupjup-preflight "${check[@]}" >/dev/null 2>&1; then ready=yes; break; fi
  sleep 2
done
if [[ "$ready" != yes ]]; then
  echo "$tag 버전이 정상으로 켜지지 않아 교체하지 않았습니다. 사이트는 이전 버전 그대로입니다." >&2
  docker logs --tail 30 jupjup-preflight >&2 || true
  exit 1
fi
docker rm -f jupjup-preflight >/dev/null

compose() { docker compose --env-file .env.deploy -f compose.yaml "$@"; }
start() {
  # --force-recreate: 버전이 같아도 바뀐 비밀값을 반영한다.
  compose up -d --force-recreate --no-deps --wait --wait-timeout 120 "$service" &&
    compose up -d --wait --wait-timeout 120 &&
    compose exec -T caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1
}

if [[ -f .env && -f .env.deploy ]]; then
  cp -p .env .env.prev
  cp -p .env.deploy .env.deploy.prev
fi
mv .env.new .env
mv .env.deploy.new .env.deploy

if ! start; then
  echo "$tag 버전으로 교체한 뒤 문제가 생겼습니다." >&2
  compose logs --tail 30 "$service" >&2 || true
  if [[ -f .env.deploy.prev ]]; then
    cp -p .env.prev .env
    cp -p .env.deploy.prev .env.deploy
    echo "이전 버전으로 되돌립니다." >&2
    start && echo "되돌리기 완료" >&2
  fi
  exit 1
fi

# 정상으로 켜진 버전을 기억한다. 자동 복구가 되돌릴 때 쓴다.
good="$(cat "state/$service-current" 2>/dev/null || true)"
if [[ -n "$good" && "$good" != "$tag" ]]; then
  echo "$good" > "state/$service-previous"
fi
echo "$tag" > "state/$service-current"

# 디스크가 차지 않게 지금 버전과 바로 전 버전만 남긴다.
keep="$(cat "state/$service-current" "state/$service-previous" 2>/dev/null || true)"
docker image ls --format '{{.Tag}}' "$registry/jupjup-$service" | while read -r old; do
  grep -qxF -- "$old" <<< "$keep" || docker image rm "$registry/jupjup-$service:$old" >/dev/null 2>&1 || true
done
echo "배포 완료: $service $tag"
compose ps --format 'table {{.Service}}\t{{.Status}}'
