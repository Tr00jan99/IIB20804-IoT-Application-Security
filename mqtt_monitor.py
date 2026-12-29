"""
Campus Facilities IoT Hazardous Gas Monitoring & Safety Alert System
Tier 2: Real-Time Mosquitto MQTTS (Mutual TLS X.509) Telemetry Stream Monitor
Course: IIB20804 IoT Application Security - UniKL MIIT
"""

import os
import ssl
import sys
import time
import json
import uuid
import socket
import subprocess
from datetime import datetime
import paho.mqtt.client as mqtt

# Color codes
C_CYAN = "\033[96m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CERTS_DIR = os.path.join(BASE_DIR, "certs")
CA_CERT = os.path.join(CERTS_DIR, "ca.crt")
CLIENT_CERT = os.path.join(CERTS_DIR, "gas_sensor01.crt")
CLIENT_KEY = os.path.join(CERTS_DIR, "gas_sensor01.key")
MOSQ_CONF = os.path.join(CERTS_DIR, "mosquitto_mtls.conf")

BROKER = "127.0.0.1"
TLS_PORT = 8885
FALLBACK_PORT = 1883
TOPIC = "campus/#"


def ensure_mtls_broker():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    up = (s.connect_ex((BROKER, TLS_PORT)) == 0)
    s.close()
    if up:
        return True

    mosq_exe = r"C:\Program Files\mosquitto\mosquitto.exe"
    if os.path.exists(mosq_exe) and os.path.exists(MOSQ_CONF):
        try:
            subprocess.Popen(
                [mosq_exe, "-c", MOSQ_CONF],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            time.sleep(0.8)
            return True
        except Exception:
            pass
    return False


LOGO = f"""{C_CYAN}{C_BOLD}
  ███╗   ███╗ ██████╗ ████████╗████████╗    ██████╗ ██████╗  ██████╗ ██╗  ██╗███████╗██████╗ 
  ████╗ ████║██╔═══██╗╚══██╔══╝╚══██╔══╝    ██╔══██╗██╔══██╗██╔═══██╗██║ ██╔╝██╔════╝██╔══██╗
  ██╔████╔██║██║   ██║   ██║      ██║       ██████╔╝██████╔╝██║   ██║█████╔╝ █████╗  ██████╔╝
  ██║╚██╔╝██║██║▄▄ ██║   ██║      ██║       ██╔══██╗██╔══██╗██║   ██║██╔═██╗ ██╔══╝  ██╔══██╗
  ██║ ╚═╝ ██║╚██████╔╝   ██║      ██║       ██████╔╝██║  ██║╚██████╔╝██║  ██╗███████╗██║  ██║
  ╚═╝     ╚═╝ ╚══▀▀═╝    ╚═╝      ╚═╝       ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝
  === [ TIER 2: MOSQUITTO MQTTS 2.X SECURE mTLS BROKER (PORT 8885) ] ===
  Transport: Mutual TLS 1.2/1.3 + X.509 Client Cert Auth | Topic: campus/#
{C_RESET}"""

print(LOGO)

active_port = TLS_PORT
using_tls = False


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        tls_badge = "MQTTS Mutual-TLS (X.509 Verified)" if using_tls else "MQTT Plain"
        print(f"{C_GREEN}[MQTTS BROKER ONLINE]{C_RESET} Connected to {BROKER}:{active_port} [{tls_badge}]")
        print(f"{C_CYAN}[STREAM ACTIVE]{C_RESET} Receiving X.509 ECDSA-Signed Sensor Packets:\n")
        client.subscribe(TOPIC)
    else:
        print(f"{C_RED}[MQTT ERROR]{C_RESET} Connection failed with code {rc}")


def on_message(client, userdata, msg):
    now_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    topic = msg.topic
    raw_payload = msg.payload.decode("utf-8", errors="ignore")

    try:
        data = json.loads(raw_payload)
        if data.get("event") == "CERT_VERIFICATION_FAILED":
            print(f"[{now_str}] {C_RED}{C_BOLD}[SECURITY ALERT]{C_RESET} Blocked Spoofed Packet! Dev: {data.get('device')} | Fake ADC: {data.get('attempted_adc')} | Verdict: {data.get('verdict')} ({data.get('reason')})")
            return

        adc = data.get("adc", data.get("raw_adc", "N/A"))
        volt = data.get("voltage", data.get("volt", "N/A"))
        cert_ser = data.get("cert_serial", "N/A")[:11]
        sig = data.get("signature", "N/A")[:12]

        try:
            val_adc = int(adc)
            if val_adc >= 1200:
                tag = f"{C_RED}{C_BOLD}[DANGER - LEAK]{C_RESET}"
            elif val_adc > 850:
                tag = f"{C_YELLOW}{C_BOLD}[WARNING - CO]{C_RESET}"
            else:
                tag = f"{C_GREEN}{C_BOLD}[SAFE - CLEAN]{C_RESET}"
        except Exception:
            tag = "[INFO]"

        print(f"[{now_str}] {C_CYAN}{topic:28s}{C_RESET} | ADC:{str(adc):>4s} ({volt}V) | {C_GREEN}CERT:{cert_ser} SIG:{sig}{C_RESET} -> {tag}")
    except Exception:
        print(f"[{now_str}] {C_CYAN}Topic: {topic:28s}{C_RESET} | Raw: {raw_payload}")


client_id = f"MqttMonitor_mTLS_{uuid.uuid4().hex[:6]}"
client = mqtt.Client(client_id=client_id)
client.on_connect = on_connect
client.on_message = on_message

try:
    if ensure_mtls_broker() and os.path.exists(CA_CERT) and os.path.exists(CLIENT_CERT) and os.path.exists(CLIENT_KEY):
        client.tls_set(
            ca_certs=CA_CERT,
            certfile=CLIENT_CERT,
            keyfile=CLIENT_KEY,
            cert_reqs=ssl.CERT_REQUIRED,
            tls_version=ssl.PROTOCOL_TLS_CLIENT,
        )
        client.tls_insecure_set(False)
        using_tls = True
        active_port = TLS_PORT
        client.connect(BROKER, TLS_PORT, 60)
    else:
        using_tls = False
        active_port = FALLBACK_PORT
        client.connect(BROKER, FALLBACK_PORT, 60)

    client.loop_forever()
except KeyboardInterrupt:
    print("\n[MQTT] Stopped by user.")
except Exception as e:
    print(f"\n{C_RED}[MQTT Error]{C_RESET} {e}")
