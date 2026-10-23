<div align="center">

# 🛡️ IIB20804 IoT Application Security — Testbed & Exploitation Suite

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Node.js](https://img.shields.io/badge/Node.js-v24-339933?style=for-the-badge&logo=nodedotjs&logoColor=white)](https://nodejs.org/)
[![oneM2M](https://img.shields.io/badge/oneM2M-Mobius_3.0.1-008080?style=for-the-badge)](https://github.com/IoTKETI/Mobius)
[![MQTT](https://img.shields.io/badge/MQTT-Mosquitto_2.x-660066?style=for-the-badge&logo=eclipsemosquitto&logoColor=white)](https://mosquitto.org/)
[![MySQL](https://img.shields.io/badge/MySQL-8.4-4479A1?style=for-the-badge&logo=mysql&logoColor=white)](https://www.mysql.com/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge)](LICENSE)

*An end-to-end, multi-tier IoT security lab testbed featuring an insecure baseline architecture, real-time telemetry streaming, automated exploitation tools, and an interactive monitoring dashboard.*

[Features](#-key-features) • [Architecture](#-system-architecture) • [Quick Start](#-quick-start) • [Security Findings](#-mtsfb-baseline-security-findings) • [Peer Testing](#-peer-penetration-testing)

---

</div>

## 📌 Overview

This project implements **Lab 1: Building the Testbed and an Insecure Baseline** for the *IIB20804 IoT Application Security* course. 

The testbed connects simulated IoT sensor nodes (`sensor01` & `sensor02`) to a **real Mosquitto MQTT broker**, routes messages through an **HTTP Bridge**, and stores telemetry records into a **real Mobius oneM2M IN-CSE platform** backed by **MySQL 8.4**. The deliberate absence of security controls (no TLS encryption, anonymous MQTT access, and lack of Access Control Policies) provides authentic baseline evidence for vulnerability assessment and penetration testing.

---

## ✨ Key Features

* 🚀 **1-Click Auto-Setup Bot (`1_SETUP_ENVIRONMENT.bat`):** Automatic dependency verification, Python library installation, firewall rule configuration, and oneM2M resource registration with zero manual setup.
* 🖥️ **Live Multi-Window Synchronization (`2_START_TESTBED.bat`):** Launches dedicated color-coded consoles for Tier 1 (Sensors), Tier 2 (Gateway Bridge), and Tier 3 (Mobius Server).
* 🤖 **Automated Cyber Attack Bot (`3_CYBER_ATTACKS.bat`):** Simulates 6 genuine exploitation attacks with realistic auto-typing command animation and live system verification.
* 📊 **Real-Time Web Dashboard (`LIVE_DASHBOARD.html`):** Modern responsive web UI featuring live gauges, automatic compromise detection, and a persistent security incident audit log.
* 🔒 **Active Sensor Hijack Simulation:** When rogue temperatures (e.g. $99.9^\circ\text{C}$) are injected, sensor nodes actively enter a compromised state, locking values and updating downstream systems to visibly prove exploit impact.

---

## 🏛️ System Architecture

```text
+-------------------------------------------------------------------------------+
|                            TIER 1: SENSOR NODES                               |
|   [sensor01] & [sensor02] Simulators (Python 3.12)                            |
|   Telemetry Format: {"device": ID, "temp": float, "hum": int, "ts": epoch}    |
+-------------------------------------------------------------------------------+
                                        │
                                        │ MQTT Publish (Port 1883 | Plaintext | No Auth)
                                        ▼
+-------------------------------------------------------------------------------+
|                            TIER 2: GATEWAY BROKER                             |
|   • Mosquitto 2.x Broker (Listening on 0.0.0.0:1883, allow_anonymous=true)    |
|   • HTTP Bridge (bridge.py): Subscribes to campus/+/telemetry                  |
+-------------------------------------------------------------------------------+
                                        │
                                        │ HTTP POST REST (Port 7579 | Content-Type: ty=4)
                                        ▼
+-------------------------------------------------------------------------------+
|                            TIER 3: CLOUD PLATFORM                             |
|   • Mobius 3.0.1 oneM2M IN-CSE Platform (Node.js)                             |
|   • MySQL 8.4 Database (mobiusdb schema)                                      |
|   • Resource Tree: /Mobius/<device>/telemetry/la                              |
+-------------------------------------------------------------------------------+
                                        ▲
                                        │ Eavesdrop / Sniff / Inject / Spoof
+---------------------------------------┴---------------------------------------+
|                         ATTACKER / AUDITOR VECTOR                             |
|   • Wireshark Sniffing (lab1_plain_mqtt.pcapng)                               |
|   • Rogue Injections (99.9 °C) & Originator Spoofing (Chacker)                |
+-------------------------------------------------------------------------------+
```

---

## 📁 Repository Structure

```text
IOT SECURITY/
│
├── 🚀 1_SETUP_ENVIRONMENT.bat    # 1-Click Environment Setup & Auto-Installer Bot
├── 🟢 2_START_TESTBED.bat        # Master 3-Tier Live Testbed Launcher
├── 🔴 3_CYBER_ATTACKS.bat        # Automated Cyber Exploitation Hacker Bot
├── ⏹️ 4_STOP_ALL.bat             # Clean Process Termination Utility
├── 🌐 LIVE_DASHBOARD.html        # Real-Time Browser Dashboard & Incident Log
├── 📄 README.md                  # Project Documentation
│
├── 📁 database/                  # Database Schemas & Queries
│   ├── mobiusdb.sql              # Mobius 3.0.1 MySQL Schema Definition
│   └── view_mobiusdb.sql         # Diagnostic Queries for Resource Tables
│
├── 📁 docs/                      # Lab Sheets & Peer Pen-Testing Guides
│   ├── Lab1_Testbed_Setup...docx # Official Course Lab Manual
│   ├── Mobius_Installation...    # Mobius Setup and Validation Guide
│   └── PEER_ATTACK_GUIDE.md      # Command Cheatsheet for Network Attackers
│
├── 📁 evidence/                  # Audit Evidence & Submission Report
│   └── lab1/
│       ├── lab1_plain_mqtt.pcapng# Genuine Wireshark Packet Capture
│       ├── Lab1_Report_Findings...# Formatted Assessment Report & Reflections
│       └── *.txt / *.json        # Checkpoint Outputs (A1, B1, C1, C2, D1-D6)
│
├── 📁 mobius/                    # Mobius 3.0.1 IN-CSE Source Code
└── 📁 scripts/                   # Core Python Logic & Bot Engines
    ├── bot_terminal.py           # Auto-Typing Terminal Animation Engine
    ├── auto_installer.py         # Automated Dependency & Config Deployer
    ├── bot_attacks.py            # Automated Cyber Exploitation Engine
    ├── bridge.py                 # MQTT-to-HTTP Mobius Bridge
    ├── sensor_sim.py             # Telemetry Generator & Hijack State Machine
    └── start_sensors.py          # Dual Sensor Multi-Process Spawner
```

---

## 🚀 Quick Start

### 1. Environment Deployment
Right-click **`1_SETUP_ENVIRONMENT.bat`** and select **Run as administrator**.  
The setup bot will automatically:
* Verify Python runtime and install `paho-mqtt` & `requests`.
* Validate Node.js & Mosquitto configurations.
* Configure Mosquitto listener (`0.0.0.0:1883`) with anonymous access enabled.
* Verify MySQL `mobiusdb` database schema.
* Open inbound Windows Defender Firewall rules for ports `1883`, `7579`, and ICMP Ping.
* Initialize oneM2M Application Entities (`sensor01`, `sensor02`) and telemetry containers.

### 2. Launching the Testbed
Double-click **`2_START_TESTBED.bat`**.  
Three synchronized terminal windows will open:
* 🟡 **Yellow Window:** Mobius IN-CSE Platform listening on port `7579`.
* 🔵 **Cyan Window:** Bridge receiving MQTT packets and forwarding to Mobius.
* 🟢 **Green Window:** Sensor nodes streaming temperature and humidity readings every 5 seconds.

### 3. Real-Time Web Monitoring
Open **`LIVE_DASHBOARD.html`** in any web browser.  
Enter your target IP or `127.0.0.1` and click **Set IP**. The dashboard auto-refreshes every 2 seconds, displaying live telemetry cards and highlighting any security breaches.

---

## 🎯 Cyber Exploits Demonstration

Double-click **`3_CYBER_ATTACKS.bat`** to execute 6 automated baseline attacks:

| Attack ID | Description | Threat Mechanism | MTSFB Reference |
| :---: | :--- | :--- | :---: |
| **A1** | **Anonymous MQTT Eavesdropping** | Subscribes to wildcard `#` without authentication | `T-Sec-3 / R-Sec-5` |
| **A2** | **Cleartext Packet Sniffing** | Decodes unencrypted MQTT payload frames | `T-Sec-4 / R-Sec-3` |
| **A3** | **Malicious Data Injection** | Spoofs anomalous reading ($99.9^\circ\text{C}$) into telemetry | `T-Sec-1 / R-Sec-1` |
| **A4** | **Originator Identity Forgery** | Claims arbitrary identity `Chacker` via HTTP headers | `T-Sec-2 / R-Sec-2` |
| **A5** | **Network Service Discovery** | Nmap service probe revealing open ports (1883, 3306, 7579) | `T-Sec-5 / R-Sec-6` |
| **A6** | **Simultaneous Dual Injection** | Overrides both sensor streams simultaneously | `T-Sec-1 / R-Sec-1` |

---

## 👥 Peer Penetration Testing

Peers connected to the same local network can target the host machine:

### Eavesdrop on Live Streams:
```bash
mosquitto_sub -h <TARGET_IP> -t "campus/#" -v
```

### Inject Rogue Readings:
```bash
mosquitto_pub -h <TARGET_IP> -t "campus/sensor01/telemetry" -m "{\"device\":\"sensor01\",\"temp\":99.9,\"status\":\"HACKED\"}"
```

### Spoof Originator on Mobius:
```bash
curl -i http://<TARGET_IP>:7579/Mobius/sensor01/telemetry/la \
  -H "X-M2M-Origin: Chacker" \
  -H "X-M2M-RI: rq-peer" \
  -H "X-M2M-RVI: 3" \
  -H "Accept: application/json"
```

*For complete peer commands and Wireshark capture guides, refer to [`docs/PEER_ATTACK_GUIDE.md`](docs/PEER_ATTACK_GUIDE.md).*

---

## 📝 MTSFB Baseline Security Findings

Summary of vulnerabilities recorded in [`evidence/lab1/Lab1_Report_Findings_and_Reflection.md`](evidence/lab1/Lab1_Report_Findings_and_Reflection.md):

* **F1 — Anonymous Broker Access (`T-Sec-3 / R-Sec-5`):** Anyone can read all published messages on port 1883.
* **F2 — Plaintext Communication (`T-Sec-4 / R-Sec-3`):** MQTT packets lack TLS encryption; readable via packet analyzers.
* **F3 — Unauthorized Data Injection (`T-Sec-1 / R-Sec-1`):** Lack of message authentication allows rogue telemetry injection.
* **F4 — Broken Access Control on Platform (`T-Sec-2 / R-Sec-2`):** Mobius accepts arbitrary `X-M2M-Origin` values without ACP verification.
* **F5 — Exposed Infrastructure Services (`T-Sec-5 / R-Sec-6`):** Database and management ports exposed directly to the network.
* **F6 — Hardcoded Credentials (`T-Sec-6 / R-Sec-4`):** Database passwords and identifiers stored in plaintext configurations.
* **F7 — Unencrypted Gateway-to-Cloud Transport (`T-Sec-4 / R-Sec-3`):** Plain HTTP REST communication between bridge and CSE.

---

## 📄 License & Attribution

Developed for academic and educational purposes under the **IIB20804 IoT Application Security** curriculum.  
Mobius platform core is maintained by [KETI (Korea Electronics Technology Institute)](https://github.com/IoTKETI/Mobius) under the BSD-3-Clause License.
