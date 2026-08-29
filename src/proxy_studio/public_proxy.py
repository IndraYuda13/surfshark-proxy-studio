from __future__ import annotations

import asyncio
import base64
import os
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class PublicProxy:
    node_id: str
    listen_host: str
    listen_port: int
    upstream_host: str
    upstream_port: int
    username: str
    password: str
    public_host: str
    rotating: bool = False

    @property
    def url(self) -> str:
        return f"http://{self.username}:{self.password}@{self.public_host}:{self.listen_port}"


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def load_public_proxies() -> list[PublicProxy]:
    public_host = _env("PROXY_STUDIO_PUBLIC_PROXY_HOST", "20.192.4.173")
    listen_host = _env("PROXY_STUDIO_PUBLIC_PROXY_LISTEN", "0.0.0.0")
    username_prefix = _env("PROXY_STUDIO_PUBLIC_PROXY_USER_PREFIX", "surfstudio-proxyId")
    password = _env("PROXY_STUDIO_PUBLIC_PROXY_PASSWORD")
    if not password:
        return []

    proxies: list[PublicProxy] = [
        PublicProxy(
            node_id="rotating",
            listen_host=listen_host,
            listen_port=33105,
            upstream_host="127.0.0.1",
            upstream_port=0,
            username=f"{username_prefix}-rotate",
            password=password,
            public_host=public_host,
            rotating=True,
        )
    ]
    for index in range(1, 5):
        node_id = f"surfshark-node-{index:02d}"
        username = f"{username_prefix}-node{index:02d}"
        proxies.append(
            PublicProxy(
                node_id=node_id,
                listen_host=listen_host,
                listen_port=33100 + index,
                upstream_host="127.0.0.1",
                upstream_port=31000 + index,
                username=username,
                password=password,
                public_host=public_host,
            )
        )
    return proxies


def static_proxy_line(proxy: PublicProxy) -> str:
    return f"{proxy.public_host}:{proxy.listen_port}:{proxy.username}:{proxy.password}"


def curl_test(proxy: PublicProxy) -> str:
    return f"curl --proxy 'http://{proxy.username}:{proxy.password}@{proxy.public_host}:{proxy.listen_port}' https://api.ipify.org"


def _auth_header(username: str, password: str) -> bytes:
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return f"Basic {token}".encode()


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


def _strip_proxy_auth(header_block: bytes) -> bytes:
    lines = header_block.split(b"\r\n")
    filtered = [line for line in lines if not line.lower().startswith(b"proxy-authorization:")]
    return b"\r\n".join(filtered)


async def handle_proxy_client(
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    proxy: PublicProxy,
) -> None:
    try:
        initial = await client_reader.readuntil(b"\r\n\r\n")
    except Exception:
        client_writer.close()
        await client_writer.wait_closed()
        return

    auth = _auth_header(proxy.username, proxy.password)
    auth_ok = False
    for line in initial.split(b"\r\n"):
        if line.lower().startswith(b"proxy-authorization:"):
            value = line.split(b":", 1)[1].strip()
            auth_ok = value == auth
            break

    if not auth_ok:
        client_writer.write(
            b"HTTP/1.1 407 Proxy Authentication Required\r\n"
            b"Proxy-Authenticate: Basic realm=\"Surfshark Proxy Studio\"\r\n"
            b"Content-Length: 0\r\n\r\n"
        )
        await client_writer.drain()
        client_writer.close()
        await client_writer.wait_closed()
        return

    upstream_port = proxy.upstream_port
    if proxy.rotating:
        upstream_port = random.choice([31001, 31002, 31003, 31004, 31005])

    upstream_reader, upstream_writer = await asyncio.open_connection(
        proxy.upstream_host,
        upstream_port,
    )
    upstream_writer.write(_strip_proxy_auth(initial))
    await upstream_writer.drain()

    await asyncio.gather(
        _pipe(client_reader, upstream_writer),
        _pipe(upstream_reader, client_writer),
    )


async def run_public_proxy_server(proxy: PublicProxy) -> asyncio.AbstractServer:
    return await asyncio.start_server(
        lambda reader, writer: handle_proxy_client(reader, writer, proxy),
        proxy.listen_host,
        proxy.listen_port,
    )


async def async_main() -> None:
    proxies = load_public_proxies()
    if not proxies:
        raise SystemExit("PROXY_STUDIO_PUBLIC_PROXY_PASSWORD is required")
    servers = [await run_public_proxy_server(proxy) for proxy in proxies]
    for proxy in proxies:
        print(f"{proxy.node_id} listening on {proxy.listen_host}:{proxy.listen_port} -> {proxy.upstream_host}:{proxy.upstream_port}", flush=True)
    await asyncio.gather(*(server.serve_forever() for server in servers))


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
