# Public EC2 dashboard

Activated 28/10/2026: **https://13.212.204.251**.

The dashboard is publicly reachable without an SSM tunnel. Guest analytics remain
public; personal actions and admin pages retain the existing authentication/role
checks. No application authentication code or S3/DynamoDB data was changed.

## Network and TLS

- Separate CloudFormation stack `vn-it-job-market-ec2-public` manages exactly two
  IPv4 ingress rules on the existing project security group: TCP 80 and TCP 443.
- Port 80 serves ACME HTTP-01 challenges and redirects application requests to HTTPS.
- Nginx terminates TLS on 443 and proxies HTTP/WebSocket to 127.0.0.1:8501.
- Ports 22 and 8501 remain closed publicly. SSM management still works.
- Let's Encrypt certificate includes an IP-address SAN, not a fake DNS identifier.
  Certbot 5.8.0 installed in isolated /opt/vnjob-certbot. Private keys remain on
  EC2 under /etc/letsencrypt; never copy them into source or documentation.
- The shortlived IP certificate lasts about six days. vnjob-certbot.timer checks
  renewal every six hours, with a deployment hook to validate/reload Nginx.
- No domain, load balancer, extra EC2 or Elastic IP was purchased for this change.

External checks passed: HTTP 301 to the HTTPS IP URL, trusted TLS verification,
HTTPS page and /_stcore/health HTTP 200, WebSocket Upgrade HTTP 101 with public Origin.
Certbot renewal dry-run and the Nginx deploy hook also passed. Renewal service logs
are included in the existing CloudWatch exporter. The timer supplies jitter;
Certbot's additional random sleep is disabled for predictable service timeouts.

## Operations

```
sudo systemctl list-timers vnjob-certbot.timer
sudo journalctl -u vnjob-certbot -n 100
sudo /opt/vnjob-certbot/bin/certbot certificates
sudo /opt/vnjob-certbot/bin/certbot renew --dry-run --run-deploy-hooks
sudo nginx -t
```

The address is currently an auto-assigned EC2 public IPv4, not an Elastic IP.
Stop/start can assign a different address. If it changes, verify the new instance
IP, regenerate the public Nginx/certificate configuration for that IP, and update
the shared URL. Do not blindly rerun configure_public_https.sh with its old IP.
For a stable long-term endpoint, plan a domain and/or an Elastic IP separately.
Ordinary application restarts do not reassign the EC2 address.

The renewal account was registered without an email; no expiry email or SNS
notification was configured. Keep the renewal timer active and inspect failures.
Existing session-based throttling and missing email verification/password recovery
are unchanged; see AUTHENTICATION.md for current application limitations.

Public ingress is owned by the additional public stack, not inline in the base
private-bootstrap stack. Keep both stacks in deployment records. Delete only the
public stack to remove public ingress if returning to private-only access; do not
delete the existing data bucket or database tables.

References: https://letsencrypt.org/2026/03/11/shorter-certs-certbot
