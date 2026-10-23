# IIB20804 IoT Application Security — Lab 1 Report & Baseline Findings

**Group:** Group 3 (`grp3`)  
**Track:** Simulated Track (Python 3 device simulator + Local Mosquitto Broker + Mobius IN-CSE)  
**Date:** October 2026  

---

## 1. System Architecture & Data Flow

```
+-----------------------------------------------------------------------------------+
|                                     TIER 1                                        |
| [sensor01 (Python Sim)]  -->  MQTT Publish (Port 1883, No TLS, No Auth)          |
| [sensor02 (Python Sim)]  -->  Topic: campus/<device>/telemetry                    |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                                     TIER 2                                        |
| Mosquitto Broker (Listener 1883, allow_anonymous true)                            |
| Bridge Script (bridge.py): Subscribes to campus/+/telemetry                       |
+-----------------------------------------------------------------------------------+
                                          |
                                          | HTTP POST (ty=4, Port 7579, No TLS)
                                          v
+-----------------------------------------------------------------------------------+
|                                     TIER 3                                        |
| Mobius 3.0.1 IN-CSE (Node.js on MySQL 8.4)                                        |
| Resources: /Mobius/sensor01/telemetry & /Mobius/sensor02/telemetry                |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
                               [Attacker / Auditor]
        - Eavesdropping MQTT (#)
        - Wireshark Sniffing (port 1883)
        - Injecting Fake Data (temp: 99.9)
        - Spoofing Originator (Chacker with RSC 2001)
        - Port Scanning (Nmap)
```

---

## 2. Checkpoints Evidence Summary

| Checkpoint | Description | Evidence File | Status / Verification |
| :--- | :--- | :--- | :--- |
| **A1** | Gateway MQTT Broker anonymous listener | [`evidence/lab1/A1_mqtt_test.txt`](file:///c:/Users/Syafiq/Desktop/IOT%20SECURITY/evidence/lab1/A1_mqtt_test.txt) | Verified: `campus/test hello` received anonymously |
| **B1** | Sensor telemetry generation (5s interval) | [`evidence/lab1/B1_sensor_telemetry.txt`](file:///c:/Users/Syafiq/Desktop/IOT%20SECURITY/evidence/lab1/B1_sensor_telemetry.txt) | Verified: sensor01 and sensor02 telemetry published |
| **C1** | Bridge forwarding telemetry to Mobius | [`evidence/lab1/C1_bridge_output.txt`](file:///c:/Users/Syafiq/Desktop/IOT%20SECURITY/evidence/lab1/C1_bridge_output.txt) | Verified: ContentInstance created (`X-M2M-RSC: 2001`) |
| **C2** | Latest reading retrieved from Mobius (`/la`) | [`evidence/lab1/C2_mobius_latest_cin.json`](file:///c:/Users/Syafiq/Desktop/IOT%20SECURITY/evidence/lab1/C2_mobius_latest_cin.json) | Verified: Mobius returned newest sensor readings |

---

## 3. Section 8: Baseline Findings Table (Mini Project Evidence)

| # | Finding Description | Evidence File | MTSFB Threat / Weakness | Fixed In |
|---|---|---|---|---|
| **F1** | Broker accepts anonymous clients; anyone can read all topics | `A1_mqtt_test.txt`, `D1_eavesdropping.txt` | **T-Sec-3 / R-Sec-5** (Lack of authentication / anonymous access) | Lab 3 |
| **F2** | Telemetry sent in plaintext; payload readable in Wireshark | `lab1_plain_mqtt.pcapng`, `D2_packet_sniffing_payload.txt` | **T-Sec-4 / R-Sec-3** (Eavesdropping / Plaintext transmission) | Lab 3 |
| **F3** | Anyone can inject fake sensor readings without authorization | `D3_data_injection_result.json` | **T-Sec-1 / R-Sec-1** (Data spoofing & unauthorized injection) | Lab 3, Lab 5 |
| **F4** | CSE trusts any arbitrary `X-M2M-Origin` value without ACP verification | `D4_spoofed_originator.txt` | **T-Sec-2 / R-Sec-2** (Originator identity spoofing & broken access control) | Lab 5 |
| **F5** | Unnecessary open services & ports on gateway/server (1883, 3306, 7579) | `D5_nmap_scan_results.txt` | **T-Sec-5 / R-Sec-6** (Service exposure / lack of network hardening) | Lab 4 |
| **F6** | Hardcoded database & Wi-Fi credentials in configuration and scripts | `D6_credential_hunting.txt` | **T-Sec-6 / R-Sec-4** (Hardcoded credentials & secrets storage) | Lab 3 |
| **F7** | Plain HTTP bridge forwarding without mTLS or API token authorization | `bridge.py`, `D_attack_summary.txt` | **T-Sec-4 / R-Sec-3** (Unencrypted transport layer across tiers) | Lab 5 |

---

## 4. Section 10: Reflection Questions

### Question 1: Which finding would an attacker exploit first in a real deployment, and why?
**Answer:**  
An attacker would first exploit **F1 (Anonymous broker access / Eavesdropping)** and **F5 (Service discovery via Nmap)**. In the reconnaissance phase of an attack, network and port scanning quickly reveals open port 1883. Because the broker allows anonymous connections without credentials, an attacker can silently subscribe to `#` (wildcard) without triggering any authentication alarms. This allows them to harvest device identities, message schemas, and telemetry data, which provides the precise reconnaissance required to perform **F3 (Data Injection)** and **F4 (Identity Spoofing)**.

### Question 2: Map findings F1–F6 to the four security domains (Device, Communication, Gateway, Cloud/Platform).
**Answer:**
* **Device Domain:** **F6** (Hardcoded credentials on firmware/scripts) and **F3** (Lack of device-level cryptographic signature on telemetry).
* **Communication Domain:** **F2** (Plaintext MQTT over port 1883) and **F7** (Plain HTTP between gateway bridge and platform).
* **Gateway Domain:** **F1** (Anonymous access allowed on Mosquitto broker) and **F5** (Exposed unfiltered network ports on gateway).
* **Cloud / Platform Domain:** **F4** (Mobius CSE accepting arbitrary `X-M2M-Origin` headers without Access Control Policies / ACP) and **F6** (Database root credentials stored in plaintext `conf.json`).

### Question 3: Why is “the lab network is private” not a sufficient security control? Relate your answer to Zero Trust.
**Answer:**  
Assuming a private network is secure is a classic perimeter-based security fallacy. In modern environments:
1. **Perimeter Breach:** Any compromised laptop, infected BYOD device, or guest Wi-Fi user inside the same subnet can immediately sniff, manipulate, or inject traffic.
2. **Insider Threats:** Legitimate internal users can misbehave or make accidental configuration errors.
3. **Zero Trust Principle:** Zero Trust dictates: *"Never Trust, Always Verify"*. Every request, whether originating inside or outside the network perimeter, must be explicitly authenticated, encrypted (mutual TLS), and authorized using least-privilege access control (such as oneM2M ACPs). Network location alone must never confer trust.

### Question 4: For your chosen use case (Campus IoT Temperature & Humidity Monitoring), describe one safety harm and one privacy harm that the baseline weaknesses could cause.
**Answer:**
* **Safety Harm:** If this testbed is used to monitor critical campus facilities (such as server rooms, chemical laboratories, or electrical switchgear), an attacker injecting fake low-temperature readings (e.g. forging 22°C when actual temperatures exceed 80°C) could mask a critical overheating condition, delaying automated cooling or fire suppression systems and leading to equipment destruction or fire hazard.
* **Privacy Harm:** By eavesdropping on ambient temperature, humidity, and device telemetry timestamps across different rooms/laboratories, an attacker can perform occupancy inference attacks — tracking whether specific lecture halls or offices are occupied or vacant, exposing staff and student work routines and patterns.
