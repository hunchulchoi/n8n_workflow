#!/bin/bash
set -euo pipefail

# DGST Error Alert Webhook 테스트 스크립트
# Grafana Alert 발생 시뮬레이션

N8N_URL="${N8N_URL:-http://127.0.0.1:5678/webhook/dgst-error-alert}"

echo "==============================================="
echo "🚨 Grafana -> n8n DGST 에러 급증 Alert 시뮬레이션 전송"
echo "Target Webhook: ${N8N_URL}"
echo "==============================================="

PAYLOAD='{
  "receiver": "n8n-dgst-alert",
  "status": "firing",
  "alerts": [
    {
      "status": "firing",
      "labels": {
        "alertname": "DGST error 로그 급증",
        "service": "dgst",
        "severity": "critical",
        "job": "dgst-docker-logs"
      },
      "annotations": {
        "summary": "DGST error 레벨 로그가 급증했습니다 (5분간 임계치 초과)",
        "description": "DGST 서비스에서 최근 5분간 다수의 에러 응답 및 예외 로그가 발생했습니다. DB 커넥션 및 런타임 설정 확인이 필요합니다."
      },
      "startsAt": "'$(date -u +"%Y-%m-%dT%H:%M:%SZ")'",
      "endsAt": "0001-01-01T00:00:00Z",
      "generatorURL": "http://100.74.208.69:3001/alerting/grafana/dgst-error-log-spike/view"
    }
  ],
  "commonLabels": {
    "alertname": "DGST error 로그 급증",
    "service": "dgst",
    "severity": "critical"
  },
  "commonAnnotations": {
    "summary": "DGST error 레벨 로그가 급증했습니다",
    "description": "DGST 서비스에서 최근 5분간 다수의 에러 응답 및 예외 로그가 발생했습니다."
  },
  "externalURL": "http://100.74.208.69:3001"
}'

RESPONSE=$(curl -s -w "\nHTTP_STATUS:%{http_code}" -X POST \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD" \
  "$N8N_URL" || true)

echo "응답 결과:"
echo "$RESPONSE"
echo "==============================================="
