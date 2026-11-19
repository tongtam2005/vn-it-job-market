"""Reconcile Nginx and a short-lived certificate with EC2's IMDSv2 public IP.

Installed root-owned at /usr/local/sbin/vnjob-auto-https.py; no AWS keys needed.
"""
import fcntl
import ipaddress
from pathlib import Path
import subprocess
import urllib.request

SITE = Path('/etc/nginx/sites-available/vnjob')
CERT = '/etc/letsencrypt/live/vnjob-ip/fullchain.pem'
CERTBOT = '/opt/vnjob-certbot/bin/certbot'


def run(*args, check=True):
    return subprocess.run(args, check=check, capture_output=True, text=True)


def public_ip():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = 'http://169.254.169.254/latest/'
    req = urllib.request.Request(base + 'api/token', method='PUT',
                                 headers={'X-aws-ec2-metadata-token-ttl-seconds': '60'})
    with opener.open(req, timeout=10) as response:
        token = response.read().decode()
    req = urllib.request.Request(base + 'meta-data/public-ipv4',
                                 headers={'X-aws-ec2-metadata-token': token})
    with opener.open(req, timeout=10) as response:
        address = ipaddress.IPv4Address(response.read().decode().strip())
    if not address.is_global:
        raise ValueError('EC2 has no global public IPv4')
    return str(address)


def config(ip, tls):
    redirect = f'return 301 https://{ip}$request_uri;' if tls else 'return 503;'
    text = '''server {
    listen 80 default_server;
    server_name IP;
    server_tokens off;
    location ^~ /.well-known/acme-challenge/ { root /var/www/letsencrypt; }
    location / { REDIRECT }
}
'''.replace('IP', ip).replace('REDIRECT', redirect)
    if tls:
        text += '''server {
    listen 443 ssl default_server;
    server_name IP;
    server_tokens off;
    ssl_certificate /etc/letsencrypt/live/vnjob-ip/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/vnjob-ip/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:VNJobTLS:10m;
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
    include /etc/nginx/vnjob-proxy.inc;
}
'''.replace('IP', ip)
    return text


def install_config(text):
    old = SITE.read_text() if SITE.exists() else None
    if old == text:
        return
    pending = SITE.with_suffix('.pending')
    pending.write_text(text)
    pending.replace(SITE)
    try:
        run('/usr/sbin/nginx', '-t')
        run('/bin/systemctl', 'reload', 'nginx')
    except Exception:
        if old is not None:
            SITE.write_text(old)
            run('/usr/sbin/nginx', '-t')
            run('/bin/systemctl', 'reload', 'nginx')
        raise


def main():
    with open('/run/lock/vnjob-auto-https.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ip = public_ip()
        matches = run('/usr/bin/openssl', 'x509', '-in', CERT, '-noout',
                      '-checkip', ip, check=False)
        valid = run('/usr/bin/openssl', 'x509', '-in', CERT, '-noout',
                    '-checkend', '172800', check=False)
        # OpenSSL checkip may exit zero even when the address does not match.
        same_ip = matches.returncode == 0 and 'does match certificate' in matches.stdout
        if not same_ip or valid.returncode != 0:
            Path('/var/www/letsencrypt/.well-known/acme-challenge').mkdir(parents=True, exist_ok=True)
            if not same_ip or run('/usr/bin/openssl', 'x509', '-in', CERT,
                                  '-noout', '-checkend', '0', check=False).returncode != 0:
                install_config(config(ip, False))
            result = run(CERTBOT, 'certonly', '--non-interactive', '--agree-tos',
                         '--register-unsafely-without-email', '--preferred-profile', 'shortlived',
                         '--webroot', '--webroot-path', '/var/www/letsencrypt',
                         '--ip-address', ip, '--cert-name', 'vnjob-ip', '--force-renewal', check=False)
            if result.returncode:
                raise RuntimeError(result.stderr[-3000:])
            # Certbot may have renewed the files without changing Nginx config.
            run('/usr/sbin/nginx', '-t')
            run('/bin/systemctl', 'reload', 'nginx')
        install_config(config(ip, True))
        print('HTTPS_READY https://' + ip, flush=True)


if __name__ == '__main__':
    main()
