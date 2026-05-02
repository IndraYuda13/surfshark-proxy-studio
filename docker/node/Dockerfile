FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        openvpn \
        iproute2 \
        iptables \
        curl \
        ca-certificates \
        tinyproxy \
        dante-server \
        gettext-base \
    && rm -rf /var/lib/apt/lists/*

COPY entrypoint.sh /entrypoint.sh
COPY tinyproxy.conf.template /tinyproxy.conf.template
COPY sockd.conf.template /sockd.conf.template

RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
