#!/bin/sh
set -e
# Baca password dari file secret (baris pertama = "user:pass")
AUTH_FILE=/run/secrets/proxy_auth
if [ ! -r "$AUTH_FILE" ]; then
  echo "FATAL: $AUTH_FILE tidak ditemukan/tidak bisa dibaca" >&2
  exit 1
fi
PROXY_PASS=$(cut -d: -f2 "$AUTH_FILE" | tr -d '\r\n')
if [ -z "$PROXY_PASS" ]; then
  echo "FATAL: password kosong di $AUTH_FILE" >&2
  exit 1
fi
# Render config dari template, substitusi password dari file secret
sed "s|__PROXY_PASS__|${PROXY_PASS}|g" /template/tinyproxy.conf.template > /tmp/tinyproxy.conf
chmod 644 /tmp/tinyproxy.conf
exec tinyproxy -d -c /tmp/tinyproxy.conf
