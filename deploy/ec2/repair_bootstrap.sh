#!/usr/bin/env bash
# Recovery for an interrupted regional package mirror sync during first boot.
set -euo pipefail
sed -i 's|http://ap-southeast-1.ec2.archive.ubuntu.com/ubuntu|https://archive.ubuntu.com/ubuntu|g; s|http://security.ubuntu.com/ubuntu|https://security.ubuntu.com/ubuntu|g' /etc/apt/sources.list.d/ubuntu.sources
bash /var/lib/cloud/instance/scripts/part-001
touch /var/lib/vnjob-bootstrap-recovered
