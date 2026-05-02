FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        openvpn \
        iproute2 \
        iptables \
        curl \
        ca-certificates \
        3proxy \
        gettext-base \
    && rm -rf /var/lib/apt/lists/*

COPY entrypoint.sh /entrypoint.sh
COPY 3proxy.cfg.template /3proxy.cfg.template

RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
