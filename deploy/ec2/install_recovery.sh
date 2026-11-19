#!/usr/bin/env bash
# Explicit deployment step. Never run automatically during local development.
set -euo pipefail
test "$(id -u)" -eq 0 || { echo 'Run as root'; exit 1; }
root=/opt/vn-it-job-market
test -f /etc/vn-it-job-market.env
test -x "$root/.venv/bin/python"
install -d -o vnjob -g vnjob -m 0770 "$root/data/control/operations"
install -m 0644 "$root/deploy/ec2/operations.service" /etc/systemd/system/vnjob-operations.service
install -m 0644 "$root/deploy/ec2/operations.timer" /etc/systemd/system/vnjob-operations.timer
install -m 0644 "$root/deploy/ec2/pipeline.timer" /etc/systemd/system/vnjob-pipeline.timer
systemctl daemon-reload
systemctl enable --now vnjob-operations.timer
systemctl restart vnjob-pipeline.timer
echo 'Recovery worker installed. Enable auth.operations_enabled only after testing a request.'
