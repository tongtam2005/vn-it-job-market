#!/usr/bin/env bash
# Ubuntu 24.04 LTS. Run after uploading a source-only release to /opt/vn-it-job-market.
set -euo pipefail
test "$(id -u)" -eq 0 || { echo 'Run with sudo'; exit 1; }
source /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04 || { echo 'Requires Ubuntu 24.04 LTS'; exit 1; }
root=/opt/vn-it-job-market
test -f "$root/dashboard/app.py"
# The regional Ubuntu mirror can be mid-sync; use the signed main repository.
sed -i 's|http://ap-southeast-1.ec2.archive.ubuntu.com/ubuntu|https://archive.ubuntu.com/ubuntu|g; s|http://security.ubuntu.com/ubuntu|https://security.ubuntu.com/ubuntu|g' /etc/apt/sources.list.d/ubuntu.sources
apt-get -o Acquire::Retries=3 update
apt-get install -y python3 python3-venv python3-pip nginx ca-certificates
id vnjob >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/vnjob --shell /usr/sbin/nologin vnjob
install -d -o vnjob -g vnjob -m 0700 "$root/data" "$root/.streamlit"
python3 -m venv "$root/.venv"
"$root/.venv/bin/pip" install -r "$root/requirements.txt"
if test ! -f "$root/.streamlit/secrets.toml"; then
    install -o root -g vnjob -m 0640 "$root/.streamlit/secrets.toml.example" "$root/.streamlit/secrets.toml"
fi
chown root:vnjob "$root/.streamlit/secrets.toml"
chmod 0640 "$root/.streamlit/secrets.toml"
"$root/.venv/bin/python" - <<'PY'
import json,tomllib
from pathlib import Path
root=Path('/opt/vn-it-job-market')
config=tomllib.loads((root/'.streamlit/secrets.toml').read_text())
if config.get('moderation',{}).get('backend') != 'dynamodb':
    raise RuntimeError('EC2 deployment requires the existing DynamoDB moderation backend')
control=root/'data/control'
control.mkdir(parents=True,exist_ok=True)
# Recreate the local legacy fence; deployment packages deliberately exclude runtime data.
(control/'moderation_s3_active.json').write_text(json.dumps({'backend':'dynamodb','source':'ec2-deployment'}))
PY
chown vnjob:vnjob "$root/data/control"
if test ! -f /etc/vn-it-job-market.env; then
    install -o root -g vnjob -m 0640 "$root/deploy/ec2/runtime.env.example" /etc/vn-it-job-market.env
fi
install -m 0644 "$root/deploy/ec2/streamlit.service" /etc/systemd/system/vnjob-dashboard.service
install -m 0644 "$root/deploy/ec2/pipeline.service" /etc/systemd/system/vnjob-pipeline.service
install -m 0644 "$root/deploy/ec2/pipeline.timer" /etc/systemd/system/vnjob-pipeline.timer
install -m 0644 "$root/deploy/ec2/projection.service" /etc/systemd/system/vnjob-projection.service
install -m 0644 "$root/deploy/ec2/projection.timer" /etc/systemd/system/vnjob-projection.timer
# Do not replace a previously configured domain/TLS server on a later deployment.
if test ! -f /etc/nginx/sites-available/vnjob; then
    install -m 0644 "$root/deploy/ec2/nginx.conf" /etc/nginx/sites-available/vnjob
fi
install -m 0644 "$root/deploy/ec2/proxy.inc" /etc/nginx/vnjob-proxy.inc
rm -f /etc/nginx/sites-enabled/default
ln -sfn /etc/nginx/sites-available/vnjob /etc/nginx/sites-enabled/vnjob
nginx -t
systemctl daemon-reload
systemctl enable --now nginx vnjob-dashboard.service
systemctl reload nginx
systemctl enable --now vnjob-projection.timer
echo 'Dashboard installed. Pipeline timer remains OFF; publication remains OFF.'
echo 'Verify IAM, seed current state, smoke test, configure HTTPS, then enable timer.'
