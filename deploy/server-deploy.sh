#!/usr/bin/env bash
# EC2 서버에서 실행하는 배포 스크립트: sudo /opt/jupjup/server-deploy.sh release-01
# 비밀값을 Parameter Store에서 받고, ECR 이미지를 내려받아 지정한 버전으로 교체한다.
# 새 버전이 정상으로 켜지지 않으면 이전 버전으로 자동으로 되돌린다.
set -euo pipefail
tag="${1:?배포할 버전을 적어 주세요. 예: release-01}"
[[ "$tag" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$ ]] || { echo "버전 이름이 올바르지 않습니다." >&2; exit 1; }
cd /opt/jupjup
mkdir -p -m 700 state
# 자동 복구(watchdog.py)나 다른 배포와 동시에 실행되지 않게 한다.
exec 9>.lock
flock -w 300 9 || { echo "다른 배포나 복구가 진행 중입니다." >&2; exit 1; }
region=ap-northeast-2
export AWS_DEFAULT_REGION="$region"
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$region.amazonaws.com"

# 사이트 주소는 서버의 site-domain 파일에서 읽는다. 도메인을 바꾸려면 이 파일만 고치고 다시 배포한다.
domain="$(cat site-domain)"
[[ "$domain" =~ ^[a-z0-9.-]+$ ]] || { echo "site-domain 파일의 주소가 올바르지 않습니다." >&2; exit 1; }

umask 077
# snap으로 설치한 aws는 파일로 바로 출력하면 빈 파일이 되므로 cat을 거친다.
aws ssm get-parameter --name /jupjup/api-env --with-decryption --query Parameter.Value --output text | cat > .env.new
grep -q '^DATABASE_URL=.' .env.new || { echo "비밀값을 받지 못했습니다." >&2; rm -f .env.new; exit 1; }
chown 1000:1000 .env.new

aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null 2>&1
printf 'IMAGE_REGISTRY=%s\nIMAGE_TAG=%s\nSITE_DOMAIN=%s\n' "$registry" "$tag" "$domain" > .env.deploy.new
# 새 이미지를 모두 받은 뒤에만 실행 중인 서비스를 바꾼다.
docker compose --env-file .env.deploy.new -f compose.yaml pull --quiet

start() {
  # --force-recreate: 버전이 같아도 바뀐 비밀값을 반영한다.
  docker compose --env-file .env.deploy -f compose.yaml up -d --force-recreate --wait --wait-timeout 180 api web &&
    docker compose --env-file .env.deploy -f compose.yaml up -d --wait --wait-timeout 60 &&
    docker compose --env-file .env.deploy -f compose.yaml exec -T caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1
}

if [[ -f .env && -f .env.deploy ]]; then
  cp -p .env .env.prev
  cp -p .env.deploy .env.deploy.prev
fi
mv .env.new .env
mv .env.deploy.new .env.deploy

if ! start; then
  echo "$tag 버전이 정상으로 켜지지 않았습니다." >&2
  docker compose --env-file .env.deploy -f compose.yaml logs --tail 30 api web >&2 || true
  if [[ -f .env.deploy.prev ]]; then
    cp -p .env.prev .env
    cp -p .env.deploy.prev .env.deploy
    echo "이전 버전으로 되돌립니다." >&2
    start && echo "되돌리기 완료: $(grep '^IMAGE_TAG=' .env.deploy)" >&2
  fi
  exit 1
fi

# 정상으로 켜진 버전을 기억한다. 자동 복구가 되돌릴 때 쓴다.
current="$(cat state/current-good 2>/dev/null || true)"
if [[ -n "$current" && "$current" != "$tag" ]]; then
  echo "$current" > state/previous-good
fi
echo "$tag" > state/current-good
docker compose --env-file .env.deploy -f compose.yaml ps
