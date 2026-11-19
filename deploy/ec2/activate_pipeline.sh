#!/usr/bin/env bash
# Run after baseline is seeded and offline processing/publication destination verified.
set -euo pipefail
cd /opt/vn-it-job-market
systemctl is-active --quiet vnjob-dashboard
test -s data/current/itviec/current_jobs.json
systemctl start vnjob-pipeline
# start returns nonzero on failed pipeline: timer is NEVER enabled in that case.
sudo -u vnjob env AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1 PYTHONDONTWRITEBYTECODE=1 .venv/bin/python dashboard/verify_deployment.py
systemctl enable --now vnjob-pipeline.timer
systemctl list-timers vnjob-pipeline.timer --no-pager
echo DAILY_PIPELINE_ACTIVATED_AFTER_FIRST_SUCCESS
