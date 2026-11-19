#!/usr/bin/env bash
set -euo pipefail
# cloud-init retains its historical error after a manual successful repair.
cloud-init status --wait || { systemctl is-active --quiet vnjob-dashboard; echo BOOTSTRAP_REPAIRED_AFTER_MIRROR_ERROR; }
systemctl is-active vnjob-dashboard
nginx -t
systemd-analyze verify /etc/systemd/system/vnjob-dashboard.service /etc/systemd/system/vnjob-pipeline.service /etc/systemd/system/vnjob-pipeline.timer
systemd-analyze calendar '*-*-* 19:00:00 UTC'
curl --fail --silent http://127.0.0.1:8501/_stcore/health
printf '\n'
test "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/)" = 403
cd /opt/vn-it-job-market
sudo -u vnjob env AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1 PYTHONDONTWRITEBYTECODE=1 .venv/bin/python dashboard/verify_deployment.py
free -m
echo EC2_PRIVATE_DASHBOARD_VERIFIED
