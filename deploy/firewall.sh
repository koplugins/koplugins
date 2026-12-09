#!/bin/sh
# Allow SSH from anywhere, and web traffic only from Cloudflare. Run as root, once, and again if Cloudflare's ranges change.
set -eu
v4=$(curl -fsS https://www.cloudflare.com/ips-v4)
v6=$(curl -fsS https://www.cloudflare.com/ips-v6)
[ -n "$v4" ] && [ -n "$v6" ] || { echo "could not fetch Cloudflare IP ranges" >&2; exit 1; }
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
for ip in $v4 $v6; do
	ufw allow proto tcp from "$ip" to any port 80,443
done
ufw --force enable
ufw status numbered
