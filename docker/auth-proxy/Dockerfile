FROM alpine:3.20
RUN apk add --no-cache tinyproxy
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
# Password di-inject via env PROXY_PASS saat start, bukan di-bake ke image
ENTRYPOINT ["/entrypoint.sh"]
