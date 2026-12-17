#!/usr/bin/env bash
# 로그·바깥 점검·경보·대시보드를 만든다. 다시 실행해도 같은 자원을 갱신한다.
# 사용: AWS_PROFILE=team-p3 deploy/aws/setup.sh
set -euo pipefail
cd "$(dirname "$0")"
export AWS_PAGER="" AWS_DEFAULT_REGION=ap-northeast-2 AWS_CLI_FILE_ENCODING=UTF-8
account="$(aws sts get-caller-identity --query Account --output text)"
instance=i-02ffdd19507750b5f
site=https://jupjup-ai.duckdns.org
logs="arn:aws:logs:$AWS_DEFAULT_REGION:$account:log-group"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT

for group in /jupjup/containers /jupjup/operations /aws/lambda/jupjup-observer; do
  aws logs create-log-group --log-group-name "$group" 2>/dev/null || true
  aws logs put-retention-policy --log-group-name "$group" --retention-in-days 7
done
aws logs create-log-stream --log-group-name /jupjup/operations --log-stream-name server 2>/dev/null || true
topic="$(aws sns create-topic --name jupjup-alerts --query TopicArn --output text)"

# 서버: 로그 기록과 알림 발행만 추가로 허용
aws iam put-role-policy --role-name jupjup-server --policy-name logs-and-alerts --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogStream\",\"logs:PutLogEvents\"],\"Resource\":[\"$logs:/jupjup/containers:log-stream:*\",\"$logs:/jupjup/operations:log-stream:*\"]},
  {\"Effect\":\"Allow\",\"Action\":\"sns:Publish\",\"Resource\":\"$topic\"}]}"

role() { # 이름, 사용할 서비스, 권한
  aws iam create-role --role-name "$1" --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"$2\"},\"Action\":\"sts:AssumeRole\"}]}" >/dev/null 2>&1 && created=yes || true
  aws iam put-role-policy --role-name "$1" --policy-name main --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[$3]}"
}
created=no
# GitHub: 배포 결과를 알릴 수 있게 한다. (이미지 올리기와 배포 권한은 각 역할의 push-and-deploy에 있다)
for service in api web; do
  aws iam put-role-policy --role-name "jupjup-github-$service" --policy-name alerts \
    --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"sns:Publish\",\"Resource\":\"$topic\"}]}"
done
function="arn:aws:lambda:$AWS_DEFAULT_REGION:$account:function:jupjup-observer"
role jupjup-observer lambda.amazonaws.com "{\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogStream\",\"logs:PutLogEvents\"],\"Resource\":\"$logs:/aws/lambda/jupjup-observer:log-stream:*\"}"
role jupjup-observer-schedule scheduler.amazonaws.com "{\"Effect\":\"Allow\",\"Action\":\"lambda:InvokeFunction\",\"Resource\":\"$function\"}"
[[ "$created" == no ]] || sleep 12

python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1],'w').write('observer.py')" "$work/observer.zip"
if aws lambda get-function --function-name jupjup-observer >/dev/null 2>&1; then
  aws lambda update-function-code --function-name jupjup-observer --zip-file "fileb://$work/observer.zip" >/dev/null
  aws lambda wait function-updated-v2 --function-name jupjup-observer
  aws lambda update-function-configuration --function-name jupjup-observer --environment "Variables={BASE_URL=$site}" >/dev/null
else
  aws lambda create-function --function-name jupjup-observer --runtime python3.12 --handler observer.lambda_handler \
    --role "arn:aws:iam::$account:role/jupjup-observer" --timeout 30 --memory-size 128 \
    --environment "Variables={BASE_URL=$site}" --zip-file "fileb://$work/observer.zip" >/dev/null
fi
aws lambda wait function-active-v2 --function-name jupjup-observer

target="{\"Arn\":\"$function\",\"RoleArn\":\"arn:aws:iam::$account:role/jupjup-observer-schedule\",\"RetryPolicy\":{\"MaximumRetryAttempts\":0}}"
aws scheduler create-schedule --name jupjup-observer --schedule-expression "rate(1 minute)" --flexible-time-window Mode=OFF --target "$target" >/dev/null 2>&1 ||
  aws scheduler update-schedule --name jupjup-observer --schedule-expression "rate(1 minute)" --flexible-time-window Mode=OFF --target "$target" >/dev/null

aws logs put-metric-filter --log-group-name /aws/lambda/jupjup-observer --filter-name unhealthy \
  --filter-pattern '{ $.overall_status = "unhealthy" }' \
  --metric-transformations metricName=UnhealthyChecks,metricNamespace=Jupjup,metricValue=1,defaultValue=0,unit=Count
# 서버 안의 자동 복구가 먼저 고칠 시간을 주고, 3분 연속 실패하면 알린다.
aws cloudwatch put-metric-alarm --alarm-name jupjup-unhealthy --alarm-description "사이트가 3분 연속 비정상" \
  --namespace Jupjup --metric-name UnhealthyChecks --statistic Sum --period 60 --evaluation-periods 3 --datapoints-to-alarm 3 \
  --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data missing \
  --alarm-actions "$topic" --ok-actions "$topic"
sed -e "s/ACCOUNT_ID/$account/; s/INSTANCE_ID/$instance/" dashboard.json > "$work/dashboard.json"
aws cloudwatch put-dashboard --dashboard-name jupjup --dashboard-body "file://$work/dashboard.json" --query DashboardValidationMessages --output text
echo "완료. 알림 주제: $topic"
