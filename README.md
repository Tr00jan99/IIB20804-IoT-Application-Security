<div align="center">

# 🛡️ IIB20804 IoT Application Security — Campus Hazardous Gas Monitoring & Hardened SOC Platform

[![ESP32](https://img.shields.io/badge/ESP32-mbedTLS_ECDSA_P256-E7352C?style=for-the-badge&logo=espressif&logoColor=white)](src/main.cpp)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](server.py)
[![MQTTS](https://img.shields.io/badge/Mosquitto-Mutual_TLS_X.509-660066?style=for-the-badge&logo=eclipsemosquitto&logoColor=white)](generate_certs.py)
[![oneM2M](https://img.shields.io/badge/oneM2M-Mobius_IN--CSE-008080?style=for-the-badge)](ubuntu_gateway_soc/configs/nginx/onem2m.conf)
[![Grafana](https://img.shields.io/badge/Grafana_11.2-InfluxDB_&_Node--RED-F46800?style=for-the-badge&logo=grafana&logoColor=white)](ubuntu_gateway_soc/stack/docker-compose.yml)
[![MySQL](https://img.shields.io/badge/MySQL-8.4-4479A1?style=for-the-badge&logo=mysql&logoColor=white)](db_watcher.py)

*End-to-end multi-tier IoT security architecture combining hardware ECDSA-SHA256 sensor telemetry signing on ESP32, Mutual-TLS (mTLS) MQTT & oneM2M enforcement, real-time MySQL telemetry auditing, and an Ubuntu 24.04 SOC monitoring stack (Node-RED, InfluxDB 2.7, and Grafana 11.2).*

</div>

---

## 📌 System Overview

This repository provides the complete deployment setup across three integrated layers for **IIB20804 IoT Application Security**:

1. **Tier 1 — Hardware Edge Node (`src/main.cpp`, `platformio.ini`):**
   * **ESP32 DevKit V1** interfaced with an **MQ-7 / MQ-2 Hazardous Gas Sensor** (`GPIO 34`) and **3-Color Traffic Light LED Module** (`R: GPIO 26`, `Y: GPIO 25`, `G: GPIO 27`).
   * **Hardware Cryptographic Sensor Signing:** Every ADC reading is signed directly inside the ESP32 using **`mbedTLS ECDSA P-256 + SHA-256`** paired with an X.509 device certificate and monotonic anti-replay sequence counter (`SEQ`).

2. **Tier 2, 3 & 4 — X.509 Verifier Gateway, MQTTS Broker, Sensor DB & Live Web Dashboard (`server.py`, `dashboard.html`):**
   * **PKI & Mutual TLS (`generate_certs.py`):** Generates a local Root CA, MQTTS Broker certificate (`Port 8885`, `require_certificate true`), and ECDSA P-256 Sensor X.509 certificate.
   * **Cryptographic Payload Verification:** Validates CA trust chain, certificate validity window, ECDSA-SHA256 signature over `device|seq|adc|voltage`, and anti-replay sequence order before persisting to **MySQL 8.4 (`SENSOR DB`)**. Spoofed or tampered packets are automatically rejected and logged to `security_audit_logs`.
   * **Real-Time Web Dashboard (`http://localhost:5000`):** Live telemetry charts, acoustic Web Audio emergency siren, X.509 signature status panel, unlimited real-time SQL stream, and built-in **Fake Cert / Tampered ADC** attack simulation triggers.

3. **Ubuntu Hardened Gateway & SOC Monitoring Stack (`ubuntu_gateway_soc/`):**
   * **Mosquitto MQTTS (`Port 8883`):** Mutual TLS 1.2/1.3, CRL revocation (`crlfile`), and per-CN RBAC topic ACLs (`telemetry/%u/#`).
   * **nginx oneM2M mTLS Proxy (`Port 8443`) $\rightarrow$ Mobius IN-CSE (`Port 7579`):** Enforces client certificate CRL checks, `CN` $\leftrightarrow$ `X-M2M-Origin` binding, and ACP `4103` access control.
   * **Docker SOC Stack (`stack/docker-compose.yml`):** **Node-RED 4.0** (Welford online z-score flood anomaly detection, `SR-06` gas plausibility checks, & brute-force rules), **InfluxDB 2.7**, and **Grafana 11.2.0** RBAC dashboard.

4. **Baseline Exploitation Testbed (`1_SETUP_ENVIRONMENT.bat` – `4_STOP_ALL.bat`, `mobius/`, `scripts/`):**
   * Preserves the initial Lab 1 baseline oneM2M/MQTT testbed and automated penetration-testing demonstration scripts for before-and-after security comparison.

---

## 🖼️ Hardware Wiring Architecture

![Hardware Pictorial Diagram](assets/hardware_pictorial_diagram.png)

| Component | Pin | ESP32 GPIO | Function |
|---|---|---|---|
| **MQ-7 / MQ-2 Gas Sensor** | `AO` | `GPIO 34` | 12-bit Analog ADC Sampling (40 Hz EMA Filtered) |
| **Traffic Light Module** | `R` / `Y` / `G` | `GPIO 26 / 25 / 27` | Local Visual Safety State (`SAFE`, `WARNING`, `DANGER`) |

---

## 📁 Repository Structure

```text
IIB20804-IoT-Application-Security/
│
├── platformio.ini                 # ESP32 PlatformIO build config (auto-runs pre-build PKI hook)
├── ensure_certs.py                # Pre-build hook generating local X.509 certs & key header
├── src/main.cpp                   # ESP32 firmware with mbedTLS ECDSA-SHA256 sensor signing
├── flash.bat / flash.ps1          # Smart USB COM port auto-detect & firmware deployer
│
├── generate_certs.py              # X.509 Root CA, Broker & Sensor ECDSA P-256 PKI generator
├── server.py                      # Central X.509 Verifier, MQTTS Gateway, MySQL & Ubuntu SOC Bridge
├── mqtt_monitor.py                # Tier 2 MQTTS Mutual-TLS live telemetry console
├── db_watcher.py                  # Tier 4 MySQL 8.4 certified telemetry watcher
├── dashboard.html                 # Real-Time Web UI, Web Audio Siren & Attack Demo Panel
├── START_SYSTEM.bat               # 1-Click Master Launcher for all local tiers & dashboard
├── STOP_SYSTEM.bat                # Clean background process & COM lock terminator
├── requirements.txt               # Python dependencies
├── .env.example                   # Environment variable template (no secrets stored in Git)
│
├── ubuntu_gateway_soc/            # Hardened Ubuntu 24.04 Gateway & Docker SOC Stack Setup
│   ├── configs/                   # Mosquitto 8883 mTLS/ACL, nginx 8443 oneM2M, logshipper
│   ├── stack/                     # Docker Compose (InfluxDB 2.7, Node-RED 4.0, Grafana 11.2)
│   ├── flows/flows.json           # Sanitized Node-RED detection flows (SR-06, Welford, Brute-Force)
│   ├── grafana/                   # Grafana SOC Dashboard JSON definition
│   ├── pki/                       # OpenSSL CA & extension config templates (keys excluded)
│   ├── scripts/                   # Automated PKI, deployment, attack (A1-A7) & revocation scripts
│   └── diagrams/                  # Monitoring pipeline & 3-layer revocation workflow diagrams
│
└── mobius/ & scripts/             # Lab 1 Baseline oneM2M IN-CSE & Exploitation Testbed
```

---

## 🚀 Quick Start

### A. Windows Edge Sensor Node, X.509 Verifier & Web Dashboard

1. **Install Python Dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

2. **Generate Fresh Local X.509 PKI Certificates (Private keys stay strictly local):**
   ```powershell
   python generate_certs.py
   ```

3. **Compile & Flash ESP32 Firmware (via USB):**
   ```powershell
   .\flash.bat
   ```

4. **Launch All Synchronized Tiers & Web Dashboard:**
   ```powershell
   .\START_SYSTEM.bat
   ```
   Opens the **MQTTS `8885` Monitor**, **MySQL `SENSOR DB` Watcher**, **Central X.509 Verifier Server (`Port 5000`)**, and **Live Dashboard (`http://localhost:5000`)**.

---

### B. Ubuntu 24.04 Hardened Gateway & Grafana SOC Stack (`ubuntu_gateway_soc/`)

1. Copy `ubuntu_gateway_soc/` to the Ubuntu Gateway VM (`~/Documents/IoT/Lab7`) and run:
   ```bash
   chmod +x scripts/*.sh
   ./scripts/setup_lab7_pki.sh
   sudo ./scripts/deploy_part_a.sh
   sudo ./scripts/setup_nodered.sh
   sudo ./scripts/deploy_part_b.sh
   python3 ./scripts/deploy_nodered_flows.py
   python3 ./scripts/setup_grafana.py
   ```

2. **Bridge Live ESP32 Certified Telemetry into Ubuntu Mosquitto (`:8883`), oneM2M (`:8443`) & Grafana (`:3000`):**
   From the Ubuntu terminal on the same network/hotspot as the ESP32 server:
   ```bash
   curl -s http://<SENSOR_SERVER_IP>:5000/ubuntu_bridge.py | python3 -
   ```

---

## 🔒 Security & Privacy Hygiene

* **Zero Hardcoded Secrets or Private Keys:** All `*.key`, `*.pem`, `.env`, `include/sensor_cert_keys.h`, and local SQLite/MySQL dumps are excluded via `.gitignore` and generated locally on deployment.
* **Standards Alignment:** Designed in accordance with **MTSFB 008:2020** IoT Security Guidelines, **ETSI EN 303 645**, and **NIST SP 800-61 Rev. 2**.
