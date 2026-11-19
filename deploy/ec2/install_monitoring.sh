#!/usr/bin/env bash
set -euo pipefail
curl --fail --location --silent --show-error https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb -o /tmp/vnjob-cloudwatch-agent.deb
dpkg -i /tmp/vnjob-cloudwatch-agent.deb
install -d -m 0750 /var/log/vnjob
cat >/etc/systemd/system/vnjob-log-export.service <<'UNIT'
[Unit]
Description=Export application journal to a rotating CloudWatch input file
After=systemd-journald.service
[Service]
ExecStart=/usr/bin/journalctl --follow --unit=vnjob-dashboard.service --unit=vnjob-pipeline.service --unit=vnjob-projection.service --output=short-iso --since=-2min
Restart=on-failure
RestartSec=5
LogsDirectory=vnjob
StandardOutput=append:/var/log/vnjob/services.log
StandardError=journal
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/logrotate.d/vnjob <<'ROTATE'
/var/log/vnjob/services.log {
    daily
    maxsize 10M
    rotate 5
    missingok
    notifempty
    compress
    copytruncate
}
ROTATE
cat >/opt/aws/amazon-cloudwatch-agent/etc/vnjob.json <<'JSON'
{
  "agent": {"region": "ap-southeast-1", "run_as_user": "root"},
  "logs": {"logs_collected": {"files": {"collect_list": [
    {"file_path": "/var/log/vnjob/services.log", "log_group_name": "/vn-it-job-market/ec2", "log_stream_name": "{instance_id}/services"}
  ]}}}
}
JSON
systemctl daemon-reload
systemctl enable --now vnjob-log-export.service
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -c file:/opt/aws/amazon-cloudwatch-agent/etc/vnjob.json -s
systemctl is-active amazon-cloudwatch-agent vnjob-log-export
echo CLOUDWATCH_AGENT_READY
