# Automatic EC2 HTTPS — 03/11/2026

Installed on i-0e6d841407d7baa32 (Singapore), current URL https://13.250.57.36.

`deploy/ec2/auto_https.py` is installed root-owned at `/usr/local/sbin/vnjob-auto-https.py`.
`deploy/ec2/configure_public_https.sh` installs this helper and the systemd units; it must be run as root with the sibling Python file available and the existing Nginx proxy include / Certbot runtime already installed.

The enabled `vnjob-certbot.timer` starts reconciliation 30 seconds after boot and every 30 minutes after the preceding run. The helper uses IMDSv2 (no AWS credentials), validates the global IPv4, checks certificate IP and remaining lifetime, and obtains a short-lived certificate only after an IP change or when fewer than two days remain. HTTP only exposes ACME challenges until a matching certificate is available; successful configuration redirects HTTP to HTTPS. Nginx configuration is validated before reload, with previous config restored if validation fails. A process lock prevents overlapping runs.

Existing nginx/certbot units and Nginx configuration were backed up under `/var/backups/vnjob-https-20261103`. No application/data release, account change, instance replacement, domain purchase, or security-group change was made.

Verified: SSM installation succeeded; TLS verification enabled from Windows returned HTTPS 200, dashboard health 200 `ok`, HTTP 301 to current HTTPS. A second service run kept the same certificate serial; timer enabled/active, Nginx and dashboard active, `nginx -t` passed. Actual stop/start was not performed to avoid interrupting access. Boot configuration was inspected, not a completed reboot test.

After Stop/Start: wait for EC2 checks and reconciliation (usually a few minutes), copy the current Public IPv4 from EC2, open `https://CURRENT_IP`. IP itself still changes; this feature fixes certificates, not stable addressing. Internet access, open inbound 80/443, working ACME service, and CA rate limits remain prerequisites. Failed issuance retries on the next timer; repeated rapid stop/start can encounter CA limits.

Troubleshooting on EC2:
```
sudo systemctl start vnjob-certbot.service
sudo journalctl -u vnjob-certbot.service -n 50 --no-pager
sudo systemctl list-timers vnjob-certbot.timer
```
