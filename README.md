# DGST n8n & Hermes AI SRE / 보안 자동화 워크플로우

본 저장소에는 DGST 인프라 및 서비스를 모니터링하고 AI 에이전트(Hermes / agy)가 실시간 및 정기 진단 보고서를 텔레그램으로 발송하는 n8n 워크플로우들이 포함되어 있습니다.

---

## 📅 1. 아침 08:00 정기 종합 시스템 & SRE 모닝 브리핑

[`daily-dgst-error-anomaly-analysis.json`](daily-dgst-error-anomaly-analysis.json)은 **매일 아침 08:00 KST**에 실행되어 전체 시스템 상태를 종합 점검하고 Hermes (agy) 심층 진단 보고서를 발송합니다.

### 🔍 주요 점검 항목
1. 🛡️ **Falco 런타임 보안 이벤트 & Fail2ban 공격 차단**:
   - Falco 24시간 보안 경고 통계 (Critical/Warning/Notice 및 룰별 집계, 컨테이너 내 비인가 바이너리 실행 등)
   - Fail2ban 24시간 신규 차단(`Ban`) 건수, 누적/복원(`Restore Ban`) 건수, 공격 차단 Jail별(예: `npm-proxy-attack`, `sshd`) 및 국가별 Top 순위
2. 🖥️ **OS 시스템 & 커널 에러 로그**:
   - Journald 24시간 에러 로그 (`journalctl -p 3`)
   - Kernel Dmesg 에러 및 실패한 Systemd 서비스 (`systemctl --failed`)
3. 💾 **백업 상태 점검**:
   - PostgreSQL 일일 백업 (`/mnt/dgst/backup/postgres/`) 생성 일시, 파일 크기, 정상 완료 여부
   - MinIO 백업 (`/mnt/dgst/backup/minio/`) 동기화 성공 여부 및 로그
4. 🔄 **서버 OS 업데이트 & 재기동 상태**:
   - APT 자동 유지보수 결과 (`apt-maintenance.log`)
   - 재부팅 필요 여부 (`/run/reboot-required` 및 요구 패키지)
   - Uptime 및 최근 재기동 일시, 대기 중인 업그레이드 패키지 수
5. 📦 **DGST 소스 보안 및 패키지 갱신 (npm audit)**:
   - `/mnt/dgst/src/dgstv2` 대상 `npm audit` 실행
   - 취약점 통계(Critical, High, Moderate, Low) 및 업그레이드 권고 패키지
6. 🐳 **Docker 컨테이너 현황**:
   - 전체 컨테이너 및 실행 중 컨테이너 수, 비정상(Unhealthy, Exited) 컨테이너 식별
7. ⚡ **고부하 / 자원 과점유 프로세스 분석 (Hermes agy 활용)**:
   - CPU / 메모리 상위 점유 프로세스 (dockerd, agy, cadvisor, prometheus 등) 원인 진단 및 agy 튜닝 가이드
8. 🚨 **직전 24시간 전체 인프라/서비스 Loki 에러 로그 분석**:
   - Nginx Proxy Manager, DGST, n8n, 시스템 varlogs 등 전체 에러 패턴 요약

### ⚙️ 시스템 구성 및 스케줄
- **07:58 KST (Cron)**: [`collect_daily_status.py`](collect_daily_status.py)가 실행되어 시스템 상태 및 보안 메트릭을 `/mnt/dgst/volume/xfs_data/n8n/local_files/daily_system_status.json`에 저장
- **08:00 KST (n8n)**: `daily-dgst-error-anomaly-analysis.json` 워크플로우가 트리거되어 Loki 전체 로그와 시스템 상태를 결합 후 Hermes AI 분석으로 브리핑 초안 작성
- **발송 전 Hermes 검토**: 초안을 근거 데이터와 대조해 수치 오류·근거 없는 주장을 바로잡은 최종본을 Telegram 전송 (메시지 하단에 `🔎 Hermes 검토: 승인/수정 N건` 표시). 검토 실패 시 원본 초안을 `⚠️ Hermes 검토 실패` 표시와 함께 발송

---

## 💼 2. 13:05 개발·AI 채용 알림 (제주 / 재택)

[`dev-ai-job-alert.json`](dev-ai-job-alert.json)은 **매일 13:05 KST**에 잡코리아·사람인 공개 검색 결과를 조회해, 개발/AI 직무 중 **제주 근무** 또는 **재택·원격** 공고를 골라 Telegram `hire` 토픽(thread 1979)으로 보냅니다.
- 검색어: `개발자 제주`, `AI 제주`, `개발자 재택`, `AI 재택`, `원격근무 개발자` (사이트별 1페이지)
- 이미 보낸 공고는 workflow static data에 60일 보관해 다시 보내지 않음, 두 사이트 중복 공고는 하나로 합침
- 새 공고가 없으면 발송 안 함, 사이트 결과가 0건이면(구조 변경·차단) 경고 발송
- 수동 실행: `POST /webhook/dev-ai-job-alert`
- 고용24(워크넷)는 OpenAPI 인증키 발급 후 추가 예정

---

## 📂 파일 구성

- [`daily-dgst-error-anomaly-analysis.json`](daily-dgst-error-anomaly-analysis.json): 아침 08:00 종합 시스템 점검 & SRE 모닝 브리핑 n8n 워크플로우
- [`collect_daily_status.py`](collect_daily_status.py): 일일 백업, OS 업데이트, 시스템 에러, Falco/Fail2ban 보안, npm audit, Docker, 리소스 점유 프로세스를 수집하는 스크립트
- [`dev-ai-job-alert.json`](dev-ai-job-alert.json): 13:05 개발·AI 채용 알림 (제주/재택) n8n 워크플로우
- [`dgst-error-analysis.json`](dgst-error-analysis.json): 실시간 Grafana Webhook 연동 에러 분석 n8n 워크플로우
- [`test-dgst-alert.sh`](test-dgst-alert.sh): Grafana Webhook 시뮬레이션 테스트 스크립트
