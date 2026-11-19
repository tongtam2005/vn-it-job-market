#!/bin/bash
set -euo pipefail
backup=/var/backups/vnjob-https-$(date -u +%Y%m%dT%H%M%SZ)
install -d -m 0700 "$backup"
cp -an /etc/nginx/sites-available/vnjob "$backup/nginx.before"
for name in vnjob-certbot.service vnjob-certbot.timer; do
  if test -f /etc/systemd/system/$name; then cp -an /etc/systemd/system/$name "$backup/"; fi
done
test -x /opt/vnjob-certbot/bin/certbot
test -f /etc/nginx/vnjob-proxy.inc
systemctl stop vnjob-certbot.timer
systemctl stop vnjob-certbot.service
install -m 0750 -o root -g root "$(dirname "${BASH_SOURCE[0]}")/auto_https.py" /usr/local/sbin/vnjob-auto-https.py
chown root:root /usr/local/sbin/vnjob-auto-https.py
chmod 0750 /usr/local/sbin/vnjob-auto-https.py
/usr/bin/python3 -m py_compile /usr/local/sbin/vnjob-auto-https.py
cat >/etc/systemd/system/vnjob-certbot.service <<'UNIT'
[Unit]
Description=Reconcile public IPv4 HTTPS certificate and Nginx
Wants=network-online.target nginx.service
After=network-online.target nginx.service
[Service]
Type=oneshot
User=root
ExecStart=/usr/bin/python3 /usr/local/sbin/vnjob-auto-https.py
TimeoutStartSec=600
UMask=0027
UNIT
cat >/etc/systemd/system/vnjob-certbot.timer <<'UNIT'
[Unit]
Description=Configure HTTPS after boot and maintain short-lived certificates
[Timer]
OnBootSec=30s
OnUnitInactiveSec=30min
AccuracySec=10s
Unit=vnjob-certbot.service
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable vnjob-certbot.timer
systemctl start vnjob-certbot.service
systemctl start vnjob-certbot.timer
systemctl status vnjob-certbot.timer --no-pager
journalctl -u vnjob-certbot.service -n 12 --no-pager
/opt/vnjob-certbot/bin/certbot certificates
