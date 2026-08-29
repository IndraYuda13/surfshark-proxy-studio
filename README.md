# 🦈 Surfshark Proxy Studio

<p align="center">
  <strong>Enterprise Distributed Egress Engine, Physical vs Virtual Location Discovery & Apple-Grade Telemetry Hub</strong>
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" /></a>
  <a href="https://www.docker.com/"><img src="https://img.shields.io/badge/Docker-Multi--Node%20Pool-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Multi-Node" /></a>
  <a href="https://cloudflare.com/"><img src="https://img.shields.io/badge/Cloudflare_Tunnel-Live%20Ready-F38020?style=for-the-badge&logo=cloudflare&logoColor=white" alt="Cloudflare Tunnel" /></a>
  <a href="https://docs.pytest.org/"><img src="https://img.shields.io/badge/Pytest-60%2F60%20PASS%20(100%25)-46BE12?style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest 60/60 PASS" /></a>
  <a href="#"><img src="https://img.shields.io/badge/UI-Apple%20Dark%20Glass-000000?style=for-the-badge&logo=apple&logoColor=white" alt="Apple Dark UI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License MIT" /></a>
</p>

---

## 🌟 Overview

**Surfshark Proxy Studio** is an enterprise-grade proxy orchestration engine and distributed egress gateway. Engineered for high-throughput web scraping, API load distribution, and automated workflows, it transforms Surfshark's global infrastructure into an isolated, containerized multi-node HTTP/SOCKS5 proxy cluster with sub-second health checks, automated server intelligence, and a sleek real-time monitoring dashboard.

### 🌐 Live Public Gateway
- **Web Dashboard:** [https://proxy-studio.indrayuda.my.id/studio](https://proxy-studio.indrayuda.my.id/studio)
- **API Base URL:** `https://proxy-studio.indrayuda.my.id/proxies`

---

## 🚀 Key Highlights

* **Physical vs Virtual Server Intelligence Engine**  
  Real-time auto-discovery across **142+ Surfshark clusters**. Automatically categorizes physical bare-metal nodes (95 locations) versus virtual routing locations (47 locations), evaluates live latency, and ranks egress nodes.

* **Docker Multi-Node Egress Pool**  
  Containerized egress architecture with strict Linux network namespace isolation. Spin up multiple proxy exit nodes concurrently on dedicated ports (`31001-31005` HTTP, `32001-32005` SOCKS5) without route leaking or IP collision.

* **Pure Python HTTP Automation Client**  
  Zero browser driver overhead. Execute direct, high-concurrency REST interactions using modern HTTP clients (`requests` / `urllib` / `httpx`) with transparent per-request or sticky session IP rotation.

* **Apple-Grade Dark Glassmorphic Dashboard**  
  Engineered with Tailwind CSS and modern DOM styling. Features live telemetry, real-time node latency visualizers, egress health scores, protocol distribution matrices, and one-click proxy credential exports.

* **Zero-Trust Cloudflare Tunnel Ingress**  
  Pre-configured for Cloudflare Tunnels (`cloudflared`). Deploy securely on any local VPS or private server without opening public firewall ports or exposing internal gateway sockets.

---

## 🏗️ System Architecture

```text
               +-------------------------------------------------------------+
               |                  External Clients & Scraping Ops            |
               +------------------------------+------------------------------+
                                              |
                        +---------------------+---------------------+
                        | HTTPS Ingress                             | HTTP / SOCKS5 Proxy Traffic
                        v                                           v
         +-----------------------------+             +-------------------------------+
         |   Cloudflare Edge Network   |             |   Public Proxy Hub :33101-33105|
         | (proxy-studio.indrayuda...) |             +---------------+---------------+
         +--------------+--------------+                             |
                        | Secure Tunnel                              | Authenticated Proxy Bridge
                        v                                            |
         +-----------------------------+                             v
         |     cloudflared Daemon      |              +-----------------------------+
         +--------------+--------------+              |  Docker Multi-Node Pods     |
                        |                             |  +-----------------------+  |
            +-----------+-----------+                 |  | Node 01: ID (Physical)|  |
            |                       |                 |  | SOCKS5 / HTTP Proxy   |  |
            v                       v                 |  +-----------------------+  |
+-----------------------+  +-----------------------+  |  | Node 02: SG (Physical)|  |
|  Apple Dark Glass UI  |  |  FastAPI Core Engine  |  |  | SOCKS5 / HTTP Proxy   |  |
|  /studio              |  |  Port :8808           |  |  +-----------------------+  |
+-----------------------+  +-----------+-----------+  |  | Node 03: JP (Physical)|  |
                                       |              |  | SOCKS5 / HTTP Proxy   |  |
                                       | SQLite / ORM |  +-----------------------+  |
                                       v              +--------------+--------------+
                        +--------------------------+                 |
                        | Cluster Discovery Engine |                 v
                        | 142 Surfshark Endpoints  |======> [ Global Surfshark Nodes ]
                        +--------------------------+
```

---

## 📂 Project Directory Structure

```text
surfshark-proxy-studio/
├── configs/
│   ├── nodes.yaml               # Active node definitions & server_type filters
│   ├── surfshark-locations.json # Discovered 142+ clusters with physical/virtual tags
│   └── surfshark/               # OpenVPN profiles per node container
├── docker/
│   └── node/
│       ├── Dockerfile           # Alpine + OpenVPN + Tinyproxy + Dante SOCKS5
│       └── entrypoint.sh        # Self-healing VPN tunnel & proxy daemon
├── src/proxy_studio/
│   ├── api.py                   # FastAPI application & Apple Dark Studio UI
│   ├── cli.py                   # Typer CLI manager
│   ├── config.py                # Configuration loader & validator
│   ├── db.py                    # SQLite database engine
│   ├── models.py                # Node, observation & score data models
│   ├── scoring.py               # IP quality & captcha readiness scoring
│   ├── public_proxy.py          # Authenticated public proxy forwarder
│   └── services/
│       ├── nodes.py             # Node management, start/stop/restart
│       ├── profile_rotation.py  # Smart Physical/Virtual rotation engine
│       ├── query.py             # Filtered proxy exporter & statistics
│       ├── safe_start.py        # Throttled container pool bootstrap
│       └── scanner.py           # Egress IP & IPQualityScore probe runner
├── scripts/
│   ├── generate_surfshark_location_catalog.py # 142-cluster auto-discovery
│   ├── luckywatch_client.py     # Pure Python HTTP automation client
│   └── visual_qa_audit.py       # Multi-viewport browser visual tester
├── tests/
│   ├── test_api.py              # REST API endpoint tests
│   ├── test_cli.py              # CLI commands test suite
│   ├── test_profile_rotation.py # Physical vs Virtual rotation tests
│   ├── test_scoring.py          # Quality calculation verification
│   └── test_server_type_filter.py # Filter engine exhaustive tests
├── docker-compose.yml           # Multi-node compose stack
├── pyproject.toml               # Python package specification
└── README.md
```

---

## ⚡ Quickstart Guide

### 1. Prerequisites
- Docker Engine 24.0+ & Docker Compose v2+
- Python 3.11+ (if running bare metal)
- Active Surfshark VPN Credentials (OpenVPN manual service credentials)

### 2. Configuration & Credentials
Place manual OpenVPN credentials in `secrets/surfshark.auth`:
```text
your_openvpn_username
your_openvpn_password
```

Configure nodes in `configs/nodes.yaml`:
```yaml
manager:
  bind_host: 127.0.0.1
  bind_port: 8808
  database_url: sqlite:///data/proxy-studio.sqlite

nodes:
  - id: surfshark-node-01
    http_proxy_port: 31001
    socks_proxy_port: 32001
    server_type: physical # Options: physical | virtual | any
    rotation_mode: reconnect_profile
    enabled: true
```

### 3. Running with Docker Compose

Start the proxy studio stack:
```bash
# Start all node containers in detached mode
docker compose up -d

# Check running status
docker compose ps
```

The services will be available at:
- **Web UI Dashboard:** `http://localhost:8808/studio`
- **HTTP Proxy Node 1:** `http://127.0.0.1:31001`
- **SOCKS5 Proxy Node 1:** `socks5://127.0.0.1:32001`

---

## 💻 CLI & Automation Usage

### Command Line Interface

```bash
# Initialize database & sync configured nodes
python -m proxy_studio.cli init

# Scan all active nodes for IP quality & risk scores
python -m proxy_studio.cli scan

# Check status of all proxies in terminal table
python -m proxy_studio.cli status

# Rotate node to a physical location
python -m proxy_studio.cli rotate surfshark-node-01 --server-type physical

# Export clean proxies formatted for scrapers
python -m proxy_studio.cli export --risk-max 30
```

### Pure Python Scraper Integration

```python
import urllib.request
import json

# Route Python request directly through Node 01
proxy_url = "http://127.0.0.1:31001"

opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
)
req = urllib.request.Request("https://api.ipify.org?format=json", headers={"User-Agent": "curl/7.81.0"})

with opener.open(req, timeout=10) as res:
    data = json.loads(res.read())
    print(f"Egress IP: {data.get('ip')}")
```

---

## 📡 REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/studio` | Apple Dark Minimalist Web Dashboard |
| `GET` | `/proxies` | List scored proxies with `?server_type=physical\|virtual` filter |
| `GET` | `/nodes` | Inspect container status and active profile mapping |
| `POST` | `/nodes/{id}/rotate` | Rotate node profile with optional `?server_type=` constraint |
| `POST` | `/nodes/{id}/restart` | Restart node Docker container |
| `POST` | `/scan` | Trigger full on-demand egress rescan |

#### Example: Query Filtered Physical Proxies (`curl`)
```bash
curl -s "https://proxy-studio.indrayuda.my.id/proxies?server_type=physical" | jq .
```

---

## 🧪 Testing & Verification Suite

The repository contains an exhaustive 60-test verification suite covering catalog discovery, rotation constraints, database persistence, REST endpoints, and scoring algorithms.

```bash
pytest -v
```

### Test Suite Execution Summary
```text
============================= test session starts ==============================
platform linux -- Python 3.11.15, pytest-9.1.1, pluggy-1.6.0
rootdir: /root/.openclaw/workspace/projects/surfshark-proxy-studio
configfile: pyproject.toml
collected 60 items

tests/test_api.py ...........                                            [ 18%]
tests/test_cli.py ....                                                   [ 25%]
tests/test_config.py ..                                                  [ 28%]
tests/test_db.py ....                                                    [ 35%]
tests/test_docker_node.py ......                                         [ 45%]
tests/test_nodes.py ..                                                   [ 48%]
tests/test_probes.py .......                                             [ 60%]
tests/test_profile_rotation.py ...                                       [ 65%]
tests/test_qa_verification_prism.py ...                                  [ 70%]
tests/test_query.py ...                                                  [ 75%]
tests/test_scanner.py ...                                                [ 80%]
tests/test_scoring.py ........                                           [ 93%]
tests/test_server_type_filter.py ....                                    [100%]

============================= 60 passed in 14.64s ==============================
```

---

## 🛡️ Security & Privacy Notice

This tool is designed for legitimate research, automation, and privacy enhancement. Always ensure compliance with target services terms of service and relevant regulations. All credentials and OpenVPN configs are isolated within local secrets files and never exposed in public repositories.

---

## 📄 License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---

<p align="center">
  Crafted with precision by <strong>Indra Yuda</strong> (<a href="https://github.com/IndraYuda13">@IndraYuda13</a>)
</p>
