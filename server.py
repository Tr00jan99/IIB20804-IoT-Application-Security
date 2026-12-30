"""
Campus Facilities IoT Hazardous Gas Monitoring & Safety Alert System
Central Backend Server (Tier 3: X.509 Sensor Certificate Verifier, mTLS MQTT & Real-Time SSE Engine)
Course: IIB20804 IoT Application Security | UniKL MIIT
"""

import os
import sys
import ssl
import time
import json
import re
import uuid
import subprocess
import threading
import sqlite3
import socket
import urllib.request
import concurrent.futures
from datetime import datetime, timezone
from flask import Flask, Response, jsonify, request, send_from_directory
import paho.mqtt.client as mqtt
import mysql.connector
import serial
import serial.tools.list_ports

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding
from cryptography.exceptions import InvalidSignature

# Color codes
C_CYAN = "\033[96m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_MAGENTA = "\033[95m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

app = Flask(__name__)

# Suppress flask default request logs for clean console
import logging
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CERTS_DIR = os.path.join(BASE_DIR, "certs")
CA_CERT_PATH = os.path.join(CERTS_DIR, "ca.crt")
SERVER_CERT_PATH = os.path.join(CERTS_DIR, "server.crt")
SERVER_KEY_PATH = os.path.join(CERTS_DIR, "server.key")
SENSOR_CERT_PATH = os.path.join(CERTS_DIR, "gas_sensor01.crt")
SENSOR_KEY_PATH = os.path.join(CERTS_DIR, "gas_sensor01.key")
MOSQ_CONF_PATH = os.path.join(CERTS_DIR, "mosquitto_mtls.conf")

# Lab 7 Ubuntu Gateway (ubunturaVM / grp3 -> Mosquitto 8883 -> Node-RED -> InfluxDB -> Grafana 3000)
LAB7_PKI_DIR = (
    os.path.join(BASE_DIR, "Lab7_setup", "Lab7", "pki")
    if os.path.exists(os.path.join(BASE_DIR, "Lab7_setup", "Lab7", "pki"))
    else os.path.join(BASE_DIR, "ubuntu_gateway_soc", "pki")
)
LAB7_CA_PATH = os.path.join(LAB7_PKI_DIR, "ca.crt")
LAB7_CERT_PATH = os.path.join(LAB7_PKI_DIR, "devices", "gas_node_01.crt")
LAB7_KEY_PATH = os.path.join(LAB7_PKI_DIR, "devices", "gas_node_01.key")
LAB7_MQTT_TOPIC = "telemetry/gas_node_01/gas"

# ===== CONFIGURATION =====
MQTT_BROKER = os.environ.get("MQTT_BROKER", "127.0.0.1")
MQTT_TLS_PORT = int(os.environ.get("MQTT_TLS_PORT", "8885"))          # Mutual TLS (mTLS X.509) Port
MQTT_FALLBACK_PORT = int(os.environ.get("MQTT_FALLBACK_PORT", "1883"))
MQTT_TOPIC_TELEMETRY = "campus/gas_sensor01/telemetry"
MQTT_TOPIC_SECURITY = "campus/security/cert_alerts"

MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
MYSQL_USER = os.environ.get("MYSQL_USER", "root")
MYSQL_PASS = os.environ.get("MYSQL_PASS", "root")
MYSQL_DB = os.environ.get("MYSQL_DB", "gas_safety_db")
SQLITE_DB = os.path.join(BASE_DIR, "gas_safety_backup.db")

THRESHOLD_SAFE_MAX = 850      # <= 850: SAFE (Normal 600-800)
THRESHOLD_RED_MIN = 1200      # >= 1200: DANGER (Red + Web Siren)

# ===== PKI X.509 CERTIFICATE AUTHORITY & SENSOR VERIFIER =====
ca_cert_obj = None
sensor_cert_obj = None
sensor_pub_key = None
sensor_priv_key_for_sim = None
sensor_cert_info = {
    "subject_cn": "gas_sensor01",
    "issuer_cn": "UniKL-MIIT-Campus-IoT-Root-CA",
    "serial": "UNKNOWN",
    "algorithm": "ECDSA-SHA256 (NIST P-256)",
    "valid_until": "N/A",
    "chain_trusted": False
}


def format_serial_hex(serial_int: int) -> str:
    h = f"{serial_int:X}"
    if len(h) % 2 != 0:
        h = "0" + h
    short_h = h[:16]
    return ":".join(short_h[i:i+2] for i in range(0, len(short_h), 2))


def load_pki_certificates():
    global ca_cert_obj, sensor_cert_obj, sensor_pub_key, sensor_priv_key_for_sim
    from cryptography.hazmat.primitives import serialization

    if not (os.path.exists(CA_CERT_PATH) and os.path.exists(SENSOR_CERT_PATH)):
        print(f"{C_YELLOW}[PKI INIT]{C_RESET} Certificates missing, generating PKI hierarchy...")
        import generate_certs
        generate_certs.generate_pki()

    with open(CA_CERT_PATH, "rb") as f:
        ca_cert_obj = x509.load_pem_x509_certificate(f.read())

    with open(SENSOR_CERT_PATH, "rb") as f:
        sensor_cert_obj = x509.load_pem_x509_certificate(f.read())

    if os.path.exists(SENSOR_KEY_PATH):
        with open(SENSOR_KEY_PATH, "rb") as f:
            sensor_priv_key_for_sim = serialization.load_pem_private_key(f.read(), password=None)

    # 1. Verify Sensor X.509 Certificate was genuinely signed by Campus Root CA
    now_utc = datetime.now(timezone.utc)
    ca_pub = ca_cert_obj.public_key()
    ca_pub.verify(
        sensor_cert_obj.signature,
        sensor_cert_obj.tbs_certificate_bytes,
        padding.PKCS1v15(),
        sensor_cert_obj.signature_hash_algorithm,
    )

    # 2. Verify Certificate Validity Window
    valid_from = sensor_cert_obj.not_valid_before_utc
    valid_to = sensor_cert_obj.not_valid_after_utc
    if not (valid_from <= now_utc <= valid_to):
        raise ValueError("Sensor X.509 certificate is expired or not yet valid!")

    sensor_pub_key = sensor_cert_obj.public_key()
    cn_attr = sensor_cert_obj.subject.get_attributes_for_oid(x509.oid.NameOID.COMMON_NAME)
    iss_attr = sensor_cert_obj.issuer.get_attributes_for_oid(x509.oid.NameOID.COMMON_NAME)

    sensor_cert_info["subject_cn"] = cn_attr[0].value if cn_attr else "gas_sensor01"
    sensor_cert_info["issuer_cn"] = iss_attr[0].value if iss_attr else "Campus-Root-CA"
    sensor_cert_info["serial"] = format_serial_hex(sensor_cert_obj.serial_number)
    sensor_cert_info["valid_until"] = valid_to.strftime("%Y-%m-%d")
    sensor_cert_info["chain_trusted"] = True

    print(f"{C_GREEN}[PKI X.509 OK]{C_RESET} Root CA Trusted   : {sensor_cert_info['issuer_cn']}")
    print(f"{C_GREEN}[PKI X.509 OK]{C_RESET} Sensor Cert Valid : CN={sensor_cert_info['subject_cn']} | Serial={sensor_cert_info['serial']} | Valid Until {sensor_cert_info['valid_until']}")


def sign_canonical_for_authorized_sim(device_id: str, seq: int, adc: int, voltage: float):
    """Signs authorized test reading using the provisioned sensor key so dashboard Safe/Warn/Alert tests carry a real ECDSA signature."""
    canonical = f"{device_id}|{seq}|{adc}|{voltage:.2f}"
    if sensor_priv_key_for_sim is None:
        return "", sensor_cert_info["serial"]
    sig_bytes = sensor_priv_key_for_sim.sign(canonical.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    return sig_bytes.hex(), sensor_cert_info["serial"]


last_verified_hardware_seq = -1


def verify_sensor_value_certificate(device_id: str, seq: int, adc: int, voltage: float, cert_serial: str, sig_hex: str, is_hardware: bool = True):
    """
    Verifies a sensor value reading against:
      1. X.509 Certificate Trust Chain & Serial Match (gas_sensor01.crt signed by Campus Root CA)
      2. ECDSA P-256 + SHA-256 Cryptographic Digital Signature over "device|seq|adc|voltage"
      3. Anti-Replay Monotonic Sequence Check (for hardware stream)
    Returns: (is_valid: bool, status_code: str, reason: str)
    """
    global last_verified_hardware_seq

    if not sensor_cert_info["chain_trusted"] or sensor_pub_key is None:
        return False, "CA_UNTRUSTED", "Root CA trust chain broken"

    if not cert_serial or cert_serial.upper() != sensor_cert_info["serial"].upper():
        return False, "INVALID_CERT", f"Untrusted Cert Serial ({cert_serial or 'NONE'})"

    if not sig_hex or sig_hex == "UNSIGNED":
        return False, "UNSIGNED", "Missing ECDSA sensor signature"

    try:
        sig_bytes = bytes.fromhex(sig_hex)
    except ValueError:
        return False, "BAD_SIG_FMT", "Malformed signature hex"

    canonical = f"{device_id}|{seq}|{adc}|{voltage:.2f}"
    try:
        sensor_pub_key.verify(sig_bytes, canonical.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False, "TAMPERED_SIG", "ECDSA-SHA256 Signature Mismatch (Payload Tampered / Spoofed!)"
    except Exception as e:
        return False, "VERIFY_ERR", str(e)

    # Anti-replay sequence enforcement on hardware stream (resets cleanly if ESP32 reboots to seq <= 5)
    if is_hardware and seq > 0:
        if seq <= 5 and last_verified_hardware_seq > 5:
            last_verified_hardware_seq = -1  # ESP32 rebooted
        if seq <= last_verified_hardware_seq:
            return False, "REPLAY_BLOCKED", f"Replay Attack Blocked (Duplicate/Old SEQ {seq})"
        last_verified_hardware_seq = seq

    return True, "VERIFIED", "X.509 mTLS + ECDSA-SHA256 Verified"


def ensure_mosquitto_mtls_broker():
    """Starts dedicated Mosquitto MQTTS broker on 127.0.0.1:8885 using certs/mosquitto_mtls.conf if not already listening."""
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    already_up = (sock.connect_ex((MQTT_BROKER, MQTT_TLS_PORT)) == 0)
    sock.close()
    if already_up:
        print(f"{C_GREEN}[MQTTS 8885]{C_RESET} Secure mTLS Mosquitto Broker already active on {MQTT_BROKER}:{MQTT_TLS_PORT}")
        return True

    mosq_exe = r"C:\Program Files\mosquitto\mosquitto.exe"
    if os.path.exists(mosq_exe) and os.path.exists(MOSQ_CONF_PATH):
        try:
            subprocess.Popen(
                [mosq_exe, "-c", MOSQ_CONF_PATH],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            time.sleep(0.8)
            print(f"{C_GREEN}[MQTTS 8885]{C_RESET} Launched Dedicated Mutual-TLS Mosquitto Broker on {MQTT_BROKER}:{MQTT_TLS_PORT}")
            return True
        except Exception as e:
            print(f"{C_YELLOW}[MQTTS WARN]{C_RESET} Could not spawn mTLS Mosquitto: {e}")
    return False


current_data = {
    "id": 0,
    "device_id": "gas_sensor01",
    "timestamp": "--",
    "has_real_reading": False,
    "raw_adc": 0,
    "voltage": 0.0,
    "gas_state": "WAITING",
    "buzzer_active": False,
    "traffic_light": "OFF",
    "cert_verified": True,
    "cert_status": "VERIFIED",
    "cert_reason": "Waiting for real ESP32 hardware stream...",
    "cert_serial": "",
    "cert_issuer": "UniKL-MIIT-Campus-IoT-Root-CA",
    "cert_subject": "gas_sensor01",
    "cert_valid_until": "",
    "signature_short": "",
    "packet_seq": 0,
    "rejected_attacks": 0,
    "last_attack_msg": "None (0 attacks blocked)",
    "mqtt_connected": False,
    "mqtt_tls": False,
    "mqtt_port": MQTT_TLS_PORT,
    "mysql_connected": False,
    "serial_connected": False,
    "com_port": "Disconnected",
    "total_sql_records": 0,
    "gas_ppm": 0.0,
    "ubuntu_connected": False,
    "ubuntu_target_ip": "192.168.100.19",
    "ubuntu_active_ip": "Auto-Scanning...",
    "ubuntu_mqtt_sent": 0,
    "ubuntu_onem2m_sent": 0,
    "ubuntu_last_status": "Auto-scanning Wi-Fi LAN (:8883)...",
    "ubuntu_grafana_url": "http://192.168.100.19:3000/d/grp3-iot-sec-centre/grp3-iot-security-centre",
    "local_wifi_ip": "127.0.0.1"
}

sse_clients = []
data_lock = threading.Lock()
mysql_conn = None
mysql_lock = threading.Lock()
sim_seq_counter = 100000


# ===== DATABASE INITIALIZATION & SCHEMA MIGRATION =====
def get_mysql_connection():
    global mysql_conn
    with mysql_lock:
        try:
            if mysql_conn is None or not mysql_conn.is_connected():
                mysql_conn = mysql.connector.connect(
                    host=MYSQL_HOST,
                    user=MYSQL_USER,
                    password=MYSQL_PASS,
                    database=MYSQL_DB,
                    autocommit=True
                )
            return mysql_conn
        except Exception:
            mysql_conn = None
            return None


def init_databases():
    # 1. SQLite fallback + schema upgrade for certificate columns
    try:
        conn = sqlite3.connect(SQLITE_DB)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT,
                timestamp DATETIME,
                raw_adc INTEGER,
                voltage REAL,
                gas_state TEXT,
                buzzer_active INTEGER,
                cert_serial TEXT DEFAULT '',
                signature_hash TEXT DEFAULT '',
                cert_status TEXT DEFAULT 'VERIFIED'
            )
        """)
        for col_sql in [
            "ALTER TABLE sensor_readings ADD COLUMN cert_serial TEXT DEFAULT ''",
            "ALTER TABLE sensor_readings ADD COLUMN signature_hash TEXT DEFAULT ''",
            "ALTER TABLE sensor_readings ADD COLUMN cert_status TEXT DEFAULT 'VERIFIED'",
        ]:
            try:
                c.execute(col_sql)
            except Exception:
                pass
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[DB Error] SQLite: {e}")

    # 2. MySQL initialization + schema upgrade for certificate columns
    try:
        mconn = mysql.connector.connect(host=MYSQL_HOST, user=MYSQL_USER, password=MYSQL_PASS)
        mcur = mconn.cursor()
        mcur.execute(f"CREATE DATABASE IF NOT EXISTS {MYSQL_DB};")
        mcur.execute(f"USE {MYSQL_DB};")
        mcur.execute("""
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INT AUTO_INCREMENT PRIMARY KEY,
                device_id VARCHAR(50) NOT NULL DEFAULT 'gas_sensor01',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                raw_adc INT NOT NULL,
                voltage FLOAT NOT NULL,
                gas_state VARCHAR(20) NOT NULL,
                buzzer_active TINYINT(1) DEFAULT 0,
                cert_serial VARCHAR(40) DEFAULT '',
                signature_hash VARCHAR(180) DEFAULT '',
                cert_status VARCHAR(25) DEFAULT 'VERIFIED',
                INDEX idx_timestamp (timestamp)
            );
        """)
        for col_sql in [
            "ALTER TABLE sensor_readings ADD COLUMN cert_serial VARCHAR(40) DEFAULT ''",
            "ALTER TABLE sensor_readings ADD COLUMN signature_hash VARCHAR(180) DEFAULT ''",
            "ALTER TABLE sensor_readings ADD COLUMN cert_status VARCHAR(25) DEFAULT 'VERIFIED'",
        ]:
            try:
                mcur.execute(col_sql)
            except Exception:
                pass

        mcur.execute("""
            CREATE TABLE IF NOT EXISTS security_audit_logs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                device_id VARCHAR(50),
                attempted_adc INT,
                cert_serial VARCHAR(40),
                verdict VARCHAR(30),
                reason TEXT
            );
        """)
        mcur.execute("SELECT COUNT(*) FROM sensor_readings;")
        current_data["total_sql_records"] = mcur.fetchone()[0]
        mconn.commit()
        mconn.close()
        current_data["mysql_connected"] = True
        print(f"{C_GREEN}[MYSQL OK]{C_RESET} Connected to MySQL database '{MYSQL_DB}' on localhost:3306")
        print(f"         Total verified records in SENSOR DB: {current_data['total_sql_records']}")
    except Exception as e:
        print(f"{C_YELLOW}[MYSQL WARNING]{C_RESET} MySQL connection warning: {e}. Fallback to SQLite is active.")
        current_data["mysql_connected"] = False


def log_reading_to_db(device_id, raw_adc, voltage, gas_state, buzzer_active, cert_serial, sig_hex, cert_status):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inserted_id = None
    sig_short = sig_hex[:24] + "..." if sig_hex and len(sig_hex) > 24 else (sig_hex or "")

    if current_data["mysql_connected"]:
        conn = get_mysql_connection()
        if conn:
            try:
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO sensor_readings
                    (device_id, timestamp, raw_adc, voltage, gas_state, buzzer_active, cert_serial, signature_hash, cert_status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (device_id, now_str, raw_adc, voltage, gas_state, 1 if buzzer_active else 0, cert_serial, sig_short, cert_status))
                inserted_id = cur.lastrowid
                current_data["total_sql_records"] += 1
                cur.close()
            except Exception:
                pass

    try:
        sconn = sqlite3.connect(SQLITE_DB)
        scur = sconn.cursor()
        scur.execute("""
            INSERT INTO sensor_readings
            (device_id, timestamp, raw_adc, voltage, gas_state, buzzer_active, cert_serial, signature_hash, cert_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (device_id, now_str, raw_adc, voltage, gas_state, 1 if buzzer_active else 0, cert_serial, sig_short, cert_status))
        if inserted_id is None:
            inserted_id = scur.lastrowid
            current_data["total_sql_records"] += 1
        sconn.commit()
        sconn.close()
    except Exception:
        pass

    return inserted_id, now_str


def log_security_incident(device_id, adc, cert_serial, verdict, reason):
    if current_data["mysql_connected"]:
        conn = get_mysql_connection()
        if conn:
            try:
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO security_audit_logs (device_id, attempted_adc, cert_serial, verdict, reason)
                    VALUES (%s, %s, %s, %s, %s)
                """, (device_id, adc, cert_serial or "NONE", verdict, reason))
                cur.close()
            except Exception:
                pass


# ===== CLASSIFICATION & VERIFIED INGESTION =====
def classify_reading(adc):
    if adc >= THRESHOLD_RED_MIN:
        return "DANGER", "RED", True
    elif adc > THRESHOLD_SAFE_MAX:
        return "WARNING", "YELLOW", False
    else:
        return "SAFE", "GREEN", False


def adc_to_calibrated_ppm(adc: int) -> float:
    """Maps 12-bit ADC reading cleanly to Lab 7 MQ gas_ppm within SR-06 physical bounds [0..10000]."""
    if adc <= THRESHOLD_SAFE_MAX:
        return round(max(12.0, (adc / 850.0) * 85.0), 1)
    elif adc < THRESHOLD_RED_MIN:
        return round(85.0 + ((adc - 850.0) / 350.0) * 450.0, 1)
    else:
        return round(min(9200.0, 620.0 + (adc - 1200.0) * 1.8), 1)


def broadcast_sse(payload_dict):
    payload = json.dumps(payload_dict)
    for q in sse_clients:
        try:
            q.append(payload)
        except Exception:
            pass


def process_signed_sensor_packet(device_id, seq, adc, voltage, cert_serial, sig_hex, source="HARDWARE"):
    is_hw = (source == "HARDWARE")
    is_valid, status_code, reason = verify_sensor_value_certificate(
        device_id=device_id,
        seq=seq,
        adc=adc,
        voltage=voltage,
        cert_serial=cert_serial,
        sig_hex=sig_hex,
        is_hardware=is_hw
    )

    now_time = datetime.now().strftime("%H:%M:%S")

    if not is_valid:
        # REJECT UNTRUSTED / TAMPERED / SPOOFED SENSOR READING! Do NOT pollute SENSOR DB sensor_readings!
        with data_lock:
            current_data["rejected_attacks"] += 1
            attack_count = current_data["rejected_attacks"]
            attack_summary = f"[{now_time}] BLOCKED ({status_code}): Fake ADC={adc} | {reason}"
            current_data["last_attack_msg"] = attack_summary

            alert_event = dict(current_data)
            alert_event["security_event"] = "REJECTED_SPOOF"
            alert_event["spoof_adc"] = adc
            alert_event["spoof_status"] = status_code
            alert_event["spoof_reason"] = reason

        log_security_incident(device_id, adc, cert_serial, status_code, reason)
        print(f"[{now_time}] {C_RED}{C_BOLD}[CERT REJECTED - {status_code}]{C_RESET} Blocked Spoofed ADC: {adc} | Cert: {cert_serial or 'NONE'} | Reason: {reason} (Total Blocked: {attack_count})")

        if current_data["mqtt_connected"]:
            try:
                mqtt_client.publish(MQTT_TOPIC_SECURITY, json.dumps({
                    "event": "CERT_VERIFICATION_FAILED",
                    "device": device_id,
                    "attempted_adc": adc,
                    "cert_serial": cert_serial,
                    "verdict": status_code,
                    "reason": reason,
                    "timestamp": datetime.now().isoformat()
                }))
            except Exception:
                pass

        broadcast_sse(alert_event)
        return False, status_code, reason

    # VALID X.509 + ECDSA SIGNATURE -> ACCEPT & RECORD INTO SENSOR DB
    state, color, buzzer = classify_reading(adc)
    ppm_val = adc_to_calibrated_ppm(adc)
    sig_short = sig_hex[:16] + "..." if len(sig_hex) > 16 else sig_hex

    row_id, now_str = log_reading_to_db(device_id, adc, voltage, state, buzzer, cert_serial, sig_hex, status_code)

    with data_lock:
        current_data["id"] = row_id if row_id else current_data["total_sql_records"]
        current_data["device_id"] = device_id
        current_data["timestamp"] = now_str
        current_data["has_real_reading"] = True
        current_data["raw_adc"] = adc
        current_data["voltage"] = voltage
        current_data["gas_ppm"] = ppm_val
        current_data["gas_state"] = state
        current_data["traffic_light"] = color
        current_data["buzzer_active"] = buzzer
        current_data["cert_verified"] = True
        current_data["cert_status"] = status_code
        current_data["cert_reason"] = reason
        current_data["cert_serial"] = cert_serial
        current_data["cert_issuer"] = sensor_cert_info["issuer_cn"]
        current_data["cert_subject"] = sensor_cert_info["subject_cn"]
        current_data["cert_valid_until"] = sensor_cert_info["valid_until"]
        current_data["signature_short"] = sig_short
        current_data["packet_seq"] = seq
        snapshot = dict(current_data)
        snapshot["security_event"] = "VERIFIED_READING"

    state_color = C_GREEN if state == "SAFE" else (C_YELLOW if state == "WARNING" else C_RED)
    print(f"[{now_time}] {state_color}[{state:7s}]{C_RESET} SEQ:{seq:<4d} | ADC:{adc:4d} | {voltage:.2f}V | {C_GREEN}[X.509 CERT VERIFIED: {cert_serial[:11]} | SIG:{sig_short[:10]}]{C_RESET} | DB:{current_data['total_sql_records']}")

    if current_data["mqtt_connected"]:
        try:
            payload = json.dumps({
                "device": device_id,
                "seq": seq,
                "adc": adc,
                "voltage": voltage,
                "gas_state": state,
                "buzzer": buzzer,
                "cert_serial": cert_serial,
                "cert_status": status_code,
                "signature": sig_short,
                "tls_encrypted": current_data["mqtt_tls"],
                "timestamp": datetime.now().isoformat()
            })
            mqtt_client.publish(MQTT_TOPIC_TELEMETRY, payload)
        except Exception:
            pass

    broadcast_sse(snapshot)
    return True, status_code, reason


# ===== MUTUAL TLS (mTLS) MQTT CLIENT =====
unique_id = f"GasGateway_mTLS_{uuid.uuid4().hex[:6]}"
mqtt_client = mqtt.Client(client_id=unique_id)


def on_mqtt_connect(client, userdata, flags, rc):
    if rc == 0:
        current_data["mqtt_connected"] = True
        mode_str = f"Mutual-TLS X.509 (Port {current_data['mqtt_port']})" if current_data["mqtt_tls"] else f"Port {current_data['mqtt_port']}"
        print(f"{C_GREEN}[MQTTS OK]{C_RESET} Authenticated to Mosquitto Broker via {mode_str} (Client Cert: gas_sensor01.crt)")
    else:
        current_data["mqtt_connected"] = False


mqtt_client.on_connect = on_mqtt_connect


def start_mqtt():
    global mqtt_client
    mtls_ready = ensure_mosquitto_mtls_broker()
    if mtls_ready and os.path.exists(CA_CERT_PATH) and os.path.exists(SENSOR_CERT_PATH) and os.path.exists(SENSOR_KEY_PATH):
        try:
            mqtt_client.tls_set(
                ca_certs=CA_CERT_PATH,
                certfile=SENSOR_CERT_PATH,
                keyfile=SENSOR_KEY_PATH,
                cert_reqs=ssl.CERT_REQUIRED,
                tls_version=ssl.PROTOCOL_TLS_CLIENT,
            )
            mqtt_client.tls_insecure_set(False)
            current_data["mqtt_tls"] = True
            current_data["mqtt_port"] = MQTT_TLS_PORT
            mqtt_client.connect(MQTT_BROKER, MQTT_TLS_PORT, 60)
            mqtt_client.loop_start()
            return
        except Exception as e:
            print(f"{C_YELLOW}[MQTTS FALLBACK]{C_RESET} mTLS handshake warning ({e}), falling back to 1883...")
            mqtt_client = mqtt.Client(client_id=unique_id)
            mqtt_client.on_connect = on_mqtt_connect

    try:
        current_data["mqtt_tls"] = False
        current_data["mqtt_port"] = MQTT_FALLBACK_PORT
        mqtt_client.connect(MQTT_BROKER, MQTT_FALLBACK_PORT, 60)
        mqtt_client.loop_start()
    except Exception as e:
        print(f"{C_YELLOW}[MQTT WARNING]{C_RESET} Mosquitto connection warning: {e}")


# ===== HARDWARE SERIAL READER (VERIFIES ESP32 X.509 ECDSA SIGNATURES) =====
SERIAL_REGEX = re.compile(
    r"SEQ:\s*(\d+)\s*\|\s*ADC:\s*(\d+)\s*\|\s*Volt:\s*([\d\.]+)V\s*\|\s*CERT:\s*([0-9A-Fa-f:]+)\s*\|\s*SIG:\s*([0-9A-Fa-f]+)"
)


def serial_worker():
    """Strictly reads REAL physical ESP32 hardware packets over USB Serial (ZERO dummy/simulated data generation)."""
    was_connected = None
    while True:
        try:
            com_port = None
            ports = list(serial.tools.list_ports.comports())
            for p in ports:
                desc = (p.description or "").upper()
                if any(k in desc for k in ["CP210", "CH340", "CH9102", "FTDI", "USB SERIAL", "USB-SERIAL", "UART"]) or "COM10" in p.device:
                    if "BLUETOOTH" not in desc:
                        com_port = p.device
                        break

            if com_port:
                try:
                    ser = serial.Serial(com_port, 115200, timeout=1)
                    with data_lock:
                        current_data["com_port"] = com_port
                        current_data["serial_connected"] = True
                    was_connected = True
                    print(f"\n{C_GREEN}[HARDWARE LINK ONLINE]{C_RESET} Streaming 100% REAL ECDSA-signed sensor packets from ESP32 on {com_port}...\n")

                    while True:
                        line = ser.readline().decode("utf-8", errors="ignore").strip()
                        if line:
                            m = SERIAL_REGEX.search(line)
                            if m:
                                seq = int(m.group(1))
                                raw_adc = int(m.group(2))
                                volt = float(m.group(3))
                                cert_ser = m.group(4)
                                sig_hex = m.group(5)
                                process_signed_sensor_packet(
                                    device_id="gas_sensor01",
                                    seq=seq,
                                    adc=raw_adc,
                                    voltage=volt,
                                    cert_serial=cert_ser,
                                    sig_hex=sig_hex,
                                    source="HARDWARE"
                                )
                            else:
                                legacy_m = re.search(r"ADC:\s*(\d+)", line)
                                if legacy_m:
                                    raw_adc = int(legacy_m.group(1))
                                    process_signed_sensor_packet("gas_sensor01", 0, raw_adc, 0.0, "NONE", "UNSIGNED", source="HARDWARE")
                        time.sleep(0.02)
                except (serial.SerialException, PermissionError):
                    try:
                        ser.close()
                    except Exception:
                        pass
                    with data_lock:
                        current_data["serial_connected"] = False
                        current_data["has_real_reading"] = False
                        current_data["com_port"] = "Disconnected"
                        current_data["gas_state"] = "WAITING"
                        snap = dict(current_data)
                        snap["security_event"] = "HARDWARE_STATUS"
                    broadcast_sse(snap)
                    time.sleep(1.5)
            else:
                if was_connected is not False:
                    was_connected = False
                    with data_lock:
                        current_data["serial_connected"] = False
                        current_data["has_real_reading"] = False
                        current_data["com_port"] = "Disconnected"
                        current_data["gas_state"] = "WAITING"
                        snap = dict(current_data)
                        snap["security_event"] = "HARDWARE_STATUS"
                    print(f"{C_YELLOW}[WAITING FOR ESP32]{C_RESET} No ESP32 USB detected. Standing by for REAL sensor hardware (Zero dummy data mode)...")
                    broadcast_sse(snap)
                time.sleep(1.0)
        except Exception:
            with data_lock:
                current_data["serial_connected"] = False
            time.sleep(1.0)


# ===== LAB 7 UBUNTU GATEWAY (ubunturaVM -> MQTTS :8883 & oneM2M :8443 -> GRAFANA :3000) =====
ubuntu_mqtt_client = None
ubuntu_lock = threading.Lock()
ubuntu_manual_ip = ""
ubuntu_pull_queue = []
ubuntu_last_pull_ack_ts = 0.0


def get_local_ipv4_set():
    local_ips = {"127.0.0.1", "0.0.0.0"}
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            local_ips.add(info[4][0])
    except Exception:
        pass
    return local_ips


def get_preferred_wifi_ip() -> str:
    """Returns the active Wi-Fi / LAN IPv4 address (e.g. 192.168.100.9), ignoring VMware VMnet8 and VPN virtual adapters."""
    all_ips = [
        ip for ip in get_local_ipv4_set()
        if not ip.startswith(("127.", "0.", "169.254.", "192.168.152.", "10.8."))
    ]
    # Try default outbound route socket first
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.100.1", 80))
        routed = s.getsockname()[0]
        s.close()
        if routed and not routed.startswith(("127.", "169.254.", "192.168.152.", "10.8.")):
            return routed
    except Exception:
        pass
    for ip in sorted(all_ips):
        if ip.startswith(("192.168.", "172.20.", "10.")):
            return ip
    return all_ips[0] if all_ips else "127.0.0.1"


def discover_ubuntu_gateway_ip():
    """
    Auto-discovers reachable ubunturaVM port 8883 across ANY network (VMware NAT, iPhone/Android Hotspot, ARP peers, or LAN)
    and verifies a genuine Campus-GasSafety-CA TLS ServerHello so dead portproxies never stall auto-connect.
    """
    local_ips = get_local_ipv4_set()
    candidates = []
    if ubuntu_manual_ip and ubuntu_manual_ip not in candidates:
        candidates.append(ubuntu_manual_ip)
    for fixed in ["192.168.135.152", "192.168.135.15"]:
        if fixed not in local_ips and fixed not in candidates:
            candidates.append(fixed)

    # 1. Parse live Windows ARP table neighbors (instant across ANY Wi-Fi / Hotspot / Ethernet!)
    try:
        arp_out = subprocess.check_output(["arp", "-a"], text=True, timeout=2, stderr=subprocess.DEVNULL)
        for m in re.finditer(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", arp_out):
            aip = m.group(1)
            if (
                aip not in local_ips
                and not aip.startswith(("224.", "239.", "255.", "127.", "169.254."))
                and not aip.endswith(".255")
                and aip not in candidates
            ):
                candidates.append(aip)
    except Exception:
        pass

    # 2. Scan active Hotspot /28 or local 192.168.x.0/24 subnet
    for lip in list(local_ips):
        if lip.startswith("172.20.10."):
            for i in range(1, 15):
                ip = f"172.20.10.{i}"
                if ip not in local_ips and ip not in candidates:
                    candidates.append(ip)
        elif lip.startswith("192.168."):
            prefix = ".".join(lip.split(".")[:3])
            for i in range(1, 255):
                ip = f"{prefix}.{i}"
                if ip not in local_ips and ip not in candidates:
                    candidates.append(ip)

    has_lab7_pki = (
        os.path.exists(LAB7_CA_PATH)
        and os.path.exists(LAB7_CERT_PATH)
        and os.path.exists(LAB7_KEY_PATH)
    )

    def check_8883_real_tls(ip):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.35)
        if s.connect_ex((ip, 8883)) != 0:
            s.close()
            return None
        if not has_lab7_pki:
            s.close()
            return ip
        try:
            s.settimeout(1.4)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.load_verify_locations(cafile=LAB7_CA_PATH)
            ctx.load_cert_chain(certfile=LAB7_CERT_PATH, keyfile=LAB7_KEY_PATH)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_REQUIRED
            ss = ctx.wrap_socket(s, server_hostname="gw.grp3.lab")
            ss.close()
            return ip
        except Exception:
            try:
                s.close()
            except Exception:
                pass
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as ex:
        for res in ex.map(check_8883_real_tls, candidates):
            if res:
                return res
    return None


def push_onem2m_cin_to_ubuntu(target_ip: str, payload_obj: dict) -> bool:
    """Pushes authenticated oneM2M m2m:cin over mTLS (:8443, X-M2M-Origin: Cgas_node_01) to Mobius CSE if port 8443 is reachable."""
    if not (os.path.exists(LAB7_CA_PATH) and os.path.exists(LAB7_CERT_PATH) and os.path.exists(LAB7_KEY_PATH)):
        return False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.35)
        if s.connect_ex((target_ip, 8443)) != 0:
            s.close()
            return False
        s.close()

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile=LAB7_CA_PATH)
        ctx.load_cert_chain(certfile=LAB7_CERT_PATH, keyfile=LAB7_KEY_PATH)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_REQUIRED

        body = json.dumps({"m2m:cin": {"con": payload_obj}}).encode("utf-8")
        req = urllib.request.Request(
            f"https://{target_ip}:8443/Mobius/gas_node_01",
            data=body,
            headers={
                "Host": "mobius.grp3.lab",
                "Content-Type": "application/json;ty=4",
                "X-M2M-Origin": "Cgas_node_01",
                "X-M2M-RI": f"cin-{int(time.time() * 1000)}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3, context=ctx) as resp:
            return resp.status in (200, 201)
    except Exception:
        return False


def connect_ubuntu_mtls_client(target_ip: str):
    global ubuntu_mqtt_client
    if not (os.path.exists(LAB7_CA_PATH) and os.path.exists(LAB7_CERT_PATH) and os.path.exists(LAB7_KEY_PATH)):
        with data_lock:
            current_data["ubuntu_last_status"] = "Missing Lab7_setup/Lab7/pki/devices/gas_node_01 certs"
        return False

    try:
        if ubuntu_mqtt_client is not None:
            try:
                ubuntu_mqtt_client.loop_stop()
                ubuntu_mqtt_client.disconnect()
            except Exception:
                pass

        cid = f"gas_node_01_live_{uuid.uuid4().hex[:5]}"
        cli = mqtt.Client(client_id=cid)

        def on_ub_connect(c, u, flags, rc):
            if rc == 0:
                with data_lock:
                    current_data["ubuntu_connected"] = True
                    current_data["ubuntu_active_ip"] = target_ip
                    current_data["ubuntu_grafana_url"] = f"http://{target_ip}:3000/d/grp3-iot-sec-centre/grp3-iot-security-centre"
                    current_data["ubuntu_last_status"] = f"Connected mTLS 8883 -> {target_ip} (CN=gas_node_01 -> Grafana)"
                print(f"{C_GREEN}[UBUNTU LAB7 OK]{C_RESET} Connected via mTLS (CN=gas_node_01) to ubunturaVM @ {target_ip}:8883 -> Grafana!")
            else:
                with data_lock:
                    current_data["ubuntu_connected"] = False
                    current_data["ubuntu_last_status"] = f"Broker rejected connection (rc={rc})"

        def on_ub_disconnect(c, u, rc):
            with data_lock:
                current_data["ubuntu_connected"] = False
                current_data["ubuntu_last_status"] = f"Disconnected from {target_ip}:8883 (re-scanning...)"

        cli.on_connect = on_ub_connect
        cli.on_disconnect = on_ub_disconnect
        cli.tls_set(
            ca_certs=LAB7_CA_PATH,
            certfile=LAB7_CERT_PATH,
            keyfile=LAB7_KEY_PATH,
            cert_reqs=ssl.CERT_REQUIRED,
            tls_version=ssl.PROTOCOL_TLS_CLIENT,
        )
        # Verify Campus-GasSafety-CA signature strictly while allowing Hotspot portproxy IP
        cli.tls_insecure_set(True)
        cli.connect(target_ip, 8883, keepalive=30)
        cli.loop_start()
        ubuntu_mqtt_client = cli
        time.sleep(0.6)
        return current_data["ubuntu_connected"]
    except Exception as e:
        with data_lock:
            current_data["ubuntu_connected"] = False
            current_data["ubuntu_last_status"] = f"TLS connect failed ({target_ip}:8883): {str(e)[:60]}"
        return False


def publish_to_ubuntu_grafana(custom_payload: dict = None, custom_topic: str = None, also_onem2m: bool = True):
    """Publishes REAL live sensor reading to ubunturaVM Mosquitto :8883 -> Node-RED Flow 4 -> InfluxDB -> Grafana."""
    if not current_data["ubuntu_connected"] or ubuntu_mqtt_client is None:
        return False, "Ubuntu Gateway (:8883) not reachable yet"

    if custom_payload is None and not (current_data["serial_connected"] and current_data["has_real_reading"]):
        return False, "Standing by for real ESP32 hardware reading..."

    topic = custom_topic or LAB7_MQTT_TOPIC
    with data_lock:
        adc = current_data["raw_adc"]
        volt = current_data["voltage"]
        ppm = current_data["gas_ppm"]
        state = current_data["gas_state"]
        c_ser = current_data["cert_serial"]
        active_ip = current_data["ubuntu_active_ip"]

    payload_dict = custom_payload or {
        "device": "gas_node_01",
        "gas_ppm": ppm,
        "raw_adc": adc,
        "voltage": volt,
        "gas_state": state,
        "local_ecdsa_cert": c_ser,
        "ts": datetime.now().isoformat()
    }

    try:
        info = ubuntu_mqtt_client.publish(topic, json.dumps(payload_dict), qos=0)
        if info.rc == mqtt.MQTT_ERR_SUCCESS:
            onem2m_ok = False
            if also_onem2m and topic == LAB7_MQTT_TOPIC:
                onem2m_ok = push_onem2m_cin_to_ubuntu(active_ip, payload_dict)
            with data_lock:
                current_data["ubuntu_mqtt_sent"] += 1
                if onem2m_ok:
                    current_data["ubuntu_onem2m_sent"] += 1
                current_data["ubuntu_last_status"] = (
                    f"LIVE -> {active_ip}:8883 [{topic}] gas_ppm={payload_dict.get('gas_ppm')} "
                    f"(Sent: {current_data['ubuntu_mqtt_sent']})"
                )
            return True, current_data["ubuntu_last_status"]
        return False, f"MQTT publish error rc={info.rc}"
    except Exception as e:
        return False, str(e)


def ubuntu_gateway_worker():
    """Background auto-discovery and 3-second telemetry streamer to ubunturaVM Grafana (Welford-safe 10 msg/30s rate)."""
    tick_count = 0
    while True:
        try:
            # If ubunturaVM pull-bridge agent acknowledged within the last 12 seconds, let pull-bridge handle NAT traversal cleanly!
            if (time.time() - ubuntu_last_pull_ack_ts) < 12.0:
                with data_lock:
                    current_data["ubuntu_connected"] = True
                time.sleep(2.0)
                continue

            if not current_data["ubuntu_connected"]:
                found_ip = discover_ubuntu_gateway_ip()
                # Verify real TLS response on 8883 before marking found (avoids empty portproxy false-positives)
                if found_ip:
                    connect_ubuntu_mtls_client(found_ip)
                if not current_data["ubuntu_connected"]:
                    srv_ip = get_preferred_wifi_ip()
                    with data_lock:
                        current_data["local_wifi_ip"] = srv_ip
                        current_data["ubuntu_active_ip"] = "Auto-Scanning..."
                        current_data["ubuntu_last_status"] = f"Scanning Wi-Fi ({srv_ip}/24 :8883) | Bridge: http://{srv_ip}:5000/ubuntu_bridge.py"
                time.sleep(3.5)
            else:
                tick_count += 1
                also_m2m = (tick_count % 2 == 0)
                ok, msg = publish_to_ubuntu_grafana(also_onem2m=also_m2m)
                if ok:
                    print(f"{C_MAGENTA}[GRAFANA BRIDGE]{C_RESET} {msg}")
                time.sleep(3.0)
        except Exception:
            time.sleep(3.0)


UBUNTU_PULL_AGENT_SCRIPT = r'''#!/usr/bin/env python3
"""
Live NAT-Traversal mTLS Bridge Agent for ubunturaVM (grp3 Lab 7 -> Mosquitto :8883, oneM2M :8443 & Grafana :3000)
Supports 1-time permanent systemd auto-start installation on Ubuntu:
  curl -s http://<SENSOR_LAPTOP_IP>:5000/ubuntu_bridge.py | sudo python3 - --install-service
Once installed, Ubuntu automatically connects whenever START_SYSTEM.bat runs on the Windows ESP32 laptop!
"""
import json, os, socket, ssl, subprocess, sys, time, urllib.request, urllib.parse, concurrent.futures

DEFAULT_SERVER = os.environ.get("SENSOR_SERVER", "__SENSOR_SERVER__")
LAB7_DIR = "/home/ubuntura/Documents/IoT/Lab7" if os.path.exists("/home/ubuntura/Documents/IoT/Lab7") else os.path.expanduser("~/Documents/IoT/Lab7")
PKI_DIR = os.path.join(LAB7_DIR, "pki")
CA_CRT = os.path.join(PKI_DIR, "ca.crt")
DEV_CRT = os.path.join(PKI_DIR, "devices", "gas_node_01.crt")
DEV_KEY = os.path.join(PKI_DIR, "devices", "gas_node_01.key")

if "--install-service" in sys.argv:
    script_dest = "/opt/esp32_ubuntu_bridge.py"
    with urllib.request.urlopen(f"{DEFAULT_SERVER}/ubuntu_bridge.py", timeout=5) as r:
        code = r.read().decode("utf-8")
    with open(script_dest, "w", encoding="utf-8") as f:
        f.write(code)
    os.chmod(script_dest, 0o755)
    svc = f"""[Unit]
Description=ESP32 to ubunturaVM mTLS Grafana & oneM2M Auto-Bridge
After=network-online.target mosquitto.service
Wants=network-online.target

[Service]
Type=simple
Environment=SENSOR_SERVER={DEFAULT_SERVER}
ExecStart=/usr/bin/python3 {script_dest}
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
"""
    with open("/etc/systemd/system/esp32-grafana-bridge.service", "w", encoding="utf-8") as f:
        f.write(svc)
    subprocess.run(["systemctl", "daemon-reload"], check=False)
    subprocess.run(["systemctl", "enable", "--now", "esp32-grafana-bridge.service"], check=False)
    print("\033[92m[AUTO-START INSTALLED]\033[0m esp32-grafana-bridge.service is now PERMANENTLY active on Ubuntu!")
    print("Whenever START_SYSTEM.bat runs on the Windows ESP32 laptop, telemetry flows into Grafana automatically!")
    sys.exit(0)

def find_active_sensor_server(current_url):
    try:
        with urllib.request.urlopen(f"{current_url}/api/ubuntu_pull", timeout=2.2) as r:
            if r.status == 200:
                return current_url
    except Exception:
        pass
    # Auto-scan active Wi-Fi LAN (e.g. 192.168.100.x, 192.168.1.x, 192.168.0.x) & Hotspot (172.20.10.x) for port 5000
    cands = []
    try:
        host_part = current_url.split("://")[-1].split(":")[0]
        if host_part.count(".") == 3:
            pref = ".".join(host_part.split(".")[:3])
            cands.extend([f"{pref}.{i}" for i in range(1, 255)])
    except Exception:
        pass
    for sub in ["192.168.100", "172.20.10"]:
        limit_i = 15 if sub == "172.20.10" else 255
        for i in range(1, limit_i):
            ip = f"{sub}.{i}"
            if ip not in cands:
                cands.append(ip)

    def probe(ip):
        u = f"http://{ip}:5000"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.28)
            if s.connect_ex((ip, 5000)) != 0:
                s.close()
                return None
            s.close()
            with urllib.request.urlopen(f"{u}/api/ubuntu_pull", timeout=1.2) as r:
                if r.status == 200:
                    return u
        except Exception:
            pass
        return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=40) as ex:
        for res in ex.map(probe, cands):
            if res:
                return res
    return current_url

SENSOR_SERVER = DEFAULT_SERVER

print("\033[96m\033[1m==========================================================================")
print("  UBUNTURAVM <-> ESP32 LIVE mTLS GRAFANA & ONEM2M BRIDGE ACTIVE (grp3)   ")
print(f"  Sensor Source : {SENSOR_SERVER}")
print("  Target Broker : gw.grp3.lab:8883 (mTLS CN=gas_node_01 -> Grafana :3000)")
print("  Target oneM2M : https://192.168.135.152:8443/Mobius/gas_node_01")
print("==========================================================================\033[0m\n")

def mqtt_pub(topic, payload_dict):
    cmd = [
        "mosquitto_pub", "-h", "127.0.0.1", "-p", "8883",
        "--cafile", CA_CRT, "--cert", DEV_CRT, "--key", DEV_KEY,
        "--insecure", "-t", topic, "-m", json.dumps(payload_dict)
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
    return r.returncode == 0, (r.stderr or r.stdout).strip()

def onem2m_post(payload_dict):
    cmd = [
        "curl", "-sk", "-X", "POST",
        "--cacert", CA_CRT, "--cert", DEV_CRT, "--key", DEV_KEY,
        "-H", "Host: mobius.grp3.lab",
        "-H", "X-M2M-Origin: Cgas_node_01",
        "-H", f"X-M2M-RI: esp32-{int(time.time()*1000)}",
        "-H", "Content-Type: application/json;ty=4",
        "-d", json.dumps({"m2m:cin": {"con": payload_dict}}),
        "https://127.0.0.1:8443/Mobius/gas_node_01",
        "-o", "/dev/null", "-w", "%{http_code}"
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
    return r.stdout.strip() in ("200", "201")

def trigger_nodered_rate_flush():
    """Flushes Node-RED Flow 4 30s rate counter once on initial burst so Grafana Panels 8 & 9 populate immediately."""
    try:
        env_path = os.path.join(LAB7_DIR, "stack", ".env")
        if not os.path.exists(env_path):
            return
        pw = None
        for line in open(env_path):
            if line.startswith("NODERED_PASSWORD="):
                pw = line.split("=", 1)[1].strip()
        if not pw:
            return
        data = urllib.parse.urlencode({"client_id": "node-red-admin", "grant_type": "password", "scope": "*", "username": "secadmin", "password": pw}).encode()
        req = urllib.request.Request("http://127.0.0.1:1880/auth/token", data=data, method="POST")
        tok = json.loads(urllib.request.urlopen(req, timeout=4).read().decode())["access_token"]
        req2 = urllib.request.Request("http://127.0.0.1:1880/inject/n-f4-tick", data=b"", headers={"Authorization": f"Bearer {tok}"}, method="POST")
        urllib.request.urlopen(req2, timeout=4).read()
        print("\033[93m[GRAFANA SYNC]\033[0m Flushed Node-RED Flow 4 window -> Grafana Panel 8 & Panel 9 updated immediately!")
    except Exception:
        pass

sent_count = 0
while True:
    try:
        with urllib.request.urlopen(f"{SENSOR_SERVER}/api/ubuntu_pull", timeout=4) as resp:
            d = json.loads(resp.read().decode())

        # Execute any queued Grafana security demo triggers first
        for cmd_mode in d.get("commands", []):
            if cmd_mode == "SR06_IMPLAUSIBLE":
                ok_a, _ = mqtt_pub("telemetry/gas_node_01/gas", {"device": "gas_node_01", "gas_ppm": 15500, "note": "Live SR-06 Test from ESP32"})
                print(f"\033[91m[DEMO SR-06]\033[0m Injected gas_ppm=15500 -> Grafana Active Security Alerts triggered! (ok={ok_a})")
            elif cmd_mode == "A2_ACL_DENY":
                mqtt_pub("telemetry/gas_node_02/gas", {"device": "gas_node_01", "gas_ppm": 220})
                print("\033[91m[DEMO A2 ACL]\033[0m Triggered cross-topic telemetry/gas_node_02/gas -> Grafana Access Denials updated!")

        if not d.get("has_real_reading"):
            time.sleep(2.0)
            continue

        payload = {
            "device": "gas_node_01",
            "gas_ppm": d.get("gas_ppm", 45.0),
            "raw_adc": d.get("raw_adc", 720),
            "voltage": d.get("voltage", 0.58),
            "gas_state": d.get("gas_state", "SAFE"),
            "esp32_ecdsa_cert": d.get("cert_serial", ""),
            "seq": d.get("packet_seq", 0),
            "ts": d.get("timestamp", "")
        }

        mqtt_ok, err_txt = mqtt_pub("telemetry/gas_node_01/gas", payload)
        m2m_ok = onem2m_post(payload) if (sent_count % 2 == 0) else False

        if mqtt_ok:
            sent_count += 1
            if sent_count == 3:
                trigger_nodered_rate_flush()
            print(f"\033[92m[LIVE -> GRAFANA #{sent_count}]\033[0m ADC={payload['raw_adc']} | PPM={payload['gas_ppm']} | State={payload['gas_state']} | MQTTS:8883=OK | oneM2M:8443={'201' if m2m_ok else 'skip'}")
            ack_body = json.dumps({"mqtt_ok": True, "m2m_ok": m2m_ok, "ubuntu_ip": "192.168.135.152", "ppm": payload["gas_ppm"]}).encode()
            ack_req = urllib.request.Request(f"{SENSOR_SERVER}/api/ubuntu_ack", data=ack_body, headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(ack_req, timeout=3).read()
        else:
            print(f"\033[91m[MQTT ERR]\033[0m {err_txt}")

        time.sleep(2.5)
    except KeyboardInterrupt:
        print("\nStopped.")
        break
    except Exception as e:
        SENSOR_SERVER = find_active_sensor_server(SENSOR_SERVER)
        print(f"\033[93m[RETRY]\033[0m Auto-discovering ESP32 Server ({SENSOR_SERVER})... ({e})")
        time.sleep(2.5)
'''


@app.route("/ubuntu_bridge.py")
def serve_ubuntu_bridge_script():
    host_hdr = request.host  # e.g., 172.20.10.2:5000
    script = UBUNTU_PULL_AGENT_SCRIPT.replace("__SENSOR_SERVER__", f"http://{host_hdr}")
    return Response(script, mimetype="text/x-python")


@app.route("/api/ubuntu_pull")
def api_ubuntu_pull():
    with data_lock:
        cmds = list(ubuntu_pull_queue)
        ubuntu_pull_queue.clear()
        snap = {
            "has_real_reading": bool(current_data["serial_connected"] and current_data["has_real_reading"]),
            "raw_adc": current_data["raw_adc"],
            "voltage": current_data["voltage"],
            "gas_ppm": current_data["gas_ppm"],
            "gas_state": current_data["gas_state"],
            "cert_serial": current_data["cert_serial"],
            "packet_seq": current_data["packet_seq"],
            "timestamp": current_data["timestamp"],
            "commands": cmds
        }
    return jsonify(snap)


@app.route("/api/ubuntu_ack", methods=["POST"])
def api_ubuntu_ack():
    global ubuntu_last_pull_ack_ts
    d = request.json or {}
    ubuntu_last_pull_ack_ts = time.time()
    ub_ip = d.get("ubuntu_ip", "192.168.135.152")
    with data_lock:
        current_data["ubuntu_connected"] = True
        current_data["ubuntu_active_ip"] = ub_ip
        if d.get("mqtt_ok"):
            current_data["ubuntu_mqtt_sent"] += 1
        if d.get("m2m_ok"):
            current_data["ubuntu_onem2m_sent"] += 1
        current_data["ubuntu_last_status"] = (
            f"LIVE -> ubunturaVM ({ub_ip}:8883 -> Grafana :3000) | PPM={d.get('ppm')} | Sent: {current_data['ubuntu_mqtt_sent']}"
        )
        snap = dict(current_data)
    print(f"{C_MAGENTA}[UBUNTU GRAFANA OK]{C_RESET} Delivered ESP32 reading -> ubunturaVM ({ub_ip}:8883 & :8443) -> Grafana! (Total: {snap['ubuntu_mqtt_sent']})")
    broadcast_sse(snap)
    return jsonify({"ok": True})


@app.route("/api/ubuntu_config", methods=["POST"])
def api_ubuntu_config():
    global ubuntu_manual_ip
    data = request.json or {}
    ip = str(data.get("ip", "")).strip()
    if ip:
        ubuntu_manual_ip = ip
        with data_lock:
            current_data["ubuntu_target_ip"] = ip
            current_data["ubuntu_connected"] = False
            current_data["ubuntu_last_status"] = f"Connecting to {ip}:8883..."
        ok = connect_ubuntu_mtls_client(ip)
        if ok:
            publish_to_ubuntu_grafana(also_onem2m=True)
        return jsonify({"connected": ok, "ip": ip, "status": current_data["ubuntu_last_status"], "grafana_url": current_data["ubuntu_grafana_url"]})
    return jsonify({"connected": current_data["ubuntu_connected"], "status": current_data["ubuntu_last_status"]})


@app.route("/api/ubuntu_test", methods=["POST"])
def api_ubuntu_test():
    data = request.json or {}
    mode = data.get("mode", "SEND_NOW")

    # If connected via ubunturaVM pull-bridge agent, queue the demo command for immediate (<2s) execution inside Ubuntu!
    if (time.time() - ubuntu_last_pull_ack_ts) < 12.0:
        with data_lock:
            ubuntu_pull_queue.append(mode)
        if mode == "SR06_IMPLAUSIBLE":
            return jsonify({"ok": True, "message": "Queued SR-06 (gas_ppm=15500) -> Watch Grafana 'Active Security Alerts' in 2s!"})
        elif mode == "A2_ACL_DENY":
            return jsonify({"ok": True, "message": "Queued A2 Cross-Topic ACL Deny -> Watch Grafana 'Access Denials' in 2s!"})
        return jsonify({"ok": True, "message": "Live telemetry streaming via ubunturaVM mTLS Agent!"})

    if not current_data["ubuntu_connected"]:
        found_ip = discover_ubuntu_gateway_ip()
        if found_ip:
            connect_ubuntu_mtls_client(found_ip)

    if not current_data["ubuntu_connected"]:
        srv_ip = get_preferred_wifi_ip()
        return jsonify({
            "ok": False,
            "message": f"Run in Ubuntu terminal: curl -s http://{srv_ip}:5000/ubuntu_bridge.py | python3 -"
        })

    if mode == "SR06_IMPLAUSIBLE":
        # Triggers SR-06 implausible-value alert on Node-RED -> InfluxDB -> Grafana Panel 2 & Panel 7 in <1s!
        ok, msg = publish_to_ubuntu_grafana(
            custom_payload={"device": "gas_node_01", "gas_ppm": 15500, "note": "SR-06 Plausibility Test from ESP32 Node"},
            custom_topic=LAB7_MQTT_TOPIC,
            also_onem2m=False
        )
        return jsonify({"ok": ok, "message": "Sent gas_ppm=15500 -> Check Grafana 'Active Security Alerts' (implausible-value)!" if ok else msg})

    elif mode == "A2_ACL_DENY":
        # Attempts cross-topic publish to telemetry/gas_node_02/gas -> triggers mqtt_acl_deny on Grafana Panel 3 & 6!
        ok, msg = publish_to_ubuntu_grafana(
            custom_payload={"device": "gas_node_01", "gas_ppm": 250, "note": "A2 Cross-Topic ACL Test"},
            custom_topic="telemetry/gas_node_02/gas",
            also_onem2m=False
        )
        return jsonify({"ok": ok, "message": "Sent cross-topic telemetry/gas_node_02/gas -> Check Grafana 'Access Denials (ACL)'!" if ok else msg})

    ok, msg = publish_to_ubuntu_grafana(also_onem2m=True)
    return jsonify({"ok": ok, "message": msg})


# ===== WEB ROUTES =====
@app.route("/")
def index():
    dashboard_path = os.path.join(BASE_DIR, "dashboard.html")
    if os.path.exists(dashboard_path):
        with open(dashboard_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>Dashboard file not found.</h1>"


@app.route("/assets/<path:filename>")
def serve_assets(filename):
    return send_from_directory(os.path.join(BASE_DIR, "assets"), filename)


@app.route("/api/latest")
def api_latest():
    with data_lock:
        return jsonify(current_data)


@app.route("/api/cert_info")
def api_cert_info():
    return jsonify({
        "pki": sensor_cert_info,
        "mqtt_tls": current_data["mqtt_tls"],
        "mqtt_port": current_data["mqtt_port"],
        "rejected_attacks": current_data["rejected_attacks"],
        "last_attack_msg": current_data["last_attack_msg"]
    })


@app.route("/api/history")
def api_history():
    records = []
    limit_param = request.args.get("limit", type=int)
    limit_clause = f"LIMIT {int(limit_param)}" if limit_param and limit_param > 0 else ""

    if current_data["mysql_connected"]:
        conn = get_mysql_connection()
        if conn:
            try:
                cur = conn.cursor()
                cur.execute(f"""
                    SELECT id, device_id, timestamp, raw_adc, voltage, gas_state, buzzer_active, cert_serial, signature_hash, cert_status
                    FROM sensor_readings
                    ORDER BY id DESC {limit_clause}
                """)
                for row in cur.fetchall():
                    records.append({
                        "id": row[0],
                        "device_id": row[1],
                        "timestamp": str(row[2]),
                        "raw_adc": row[3],
                        "voltage": row[4],
                        "gas_state": row[5],
                        "buzzer_active": bool(row[6]),
                        "cert_serial": row[7] or sensor_cert_info["serial"],
                        "signature_hash": row[8] or "",
                        "cert_status": row[9] or "VERIFIED"
                    })
                cur.close()
                return jsonify(records)
            except Exception:
                pass

    try:
        conn = sqlite3.connect(SQLITE_DB)
        c = conn.cursor()
        c.execute(f"""
            SELECT id, device_id, timestamp, raw_adc, voltage, gas_state, buzzer_active, cert_serial, signature_hash, cert_status
            FROM sensor_readings
            ORDER BY id DESC {limit_clause}
        """)
        for row in c.fetchall():
            records.append({
                "id": row[0],
                "device_id": row[1],
                "timestamp": str(row[2]),
                "raw_adc": row[3],
                "voltage": row[4],
                "gas_state": row[5],
                "buzzer_active": bool(row[6]),
                "cert_serial": row[7] or sensor_cert_info["serial"],
                "signature_hash": row[8] or "",
                "cert_status": row[9] or "VERIFIED"
            })
        conn.close()
    except Exception:
        pass
    return jsonify(records)


@app.route("/api/clear", methods=["POST"])
def api_clear_data():
    """Wipes all previous telemetry & audit records from MySQL and SQLite, resetting row IDs to #1."""
    if current_data["mysql_connected"]:
        conn = get_mysql_connection()
        if conn:
            try:
                cur = conn.cursor()
                cur.execute("TRUNCATE TABLE sensor_readings;")
                cur.execute("TRUNCATE TABLE security_audit_logs;")
                cur.close()
            except Exception:
                pass

    try:
        sconn = sqlite3.connect(SQLITE_DB)
        scur = sconn.cursor()
        scur.execute("DELETE FROM sensor_readings;")
        try:
            scur.execute("DELETE FROM sqlite_sequence WHERE name='sensor_readings';")
        except Exception:
            pass
        sconn.commit()
        sconn.close()
    except Exception:
        pass

    with data_lock:
        current_data["total_sql_records"] = 0
        current_data["id"] = 0
        current_data["rejected_attacks"] = 0
        current_data["last_attack_msg"] = "None (0 attacks blocked)"
        current_data["ubuntu_mqtt_sent"] = 0
        current_data["ubuntu_onem2m_sent"] = 0
        snap = dict(current_data)
        snap["security_event"] = "DB_CLEARED"

    print(f"{C_YELLOW}{C_BOLD}[DATABASE CLEARED]{C_RESET} All previous SENSOR DB records wiped clean! Ready for fresh REAL ESP32 readings (#1)...")
    broadcast_sse(snap)
    return jsonify({"ok": True, "total_sql_records": 0})


@app.route("/api/publish", methods=["POST"])
def api_publish():
    """Only permits security rejection demonstrations (FAKE_CERT / TAMPERED_VALUE); blocks dummy telemetry injection."""
    global sim_seq_counter
    data = request.json or {}
    adc = int(data.get("adc", 1450))
    dev = data.get("device", "gas_sensor01")
    volt = round((adc / 4095.0) * 3.3, 2)
    attack_mode = data.get("attack_mode", None)

    sim_seq_counter += 1

    if attack_mode == "FAKE_CERT":
        ok, code, reason = process_signed_sensor_packet(
            device_id="rogue_hacker_node",
            seq=sim_seq_counter,
            adc=adc,
            voltage=volt,
            cert_serial="DE:AD:BE:EF:00:00:99:99",
            sig_hex="3045022100deadbeefdeadbeefdeadbeefdeadbeef0220deadbeefdeadbeef",
            source="ATTACK_SIM"
        )
        return jsonify({"status": "blocked", "verdict": code, "reason": reason, "rejected_attacks": current_data["rejected_attacks"]})

    elif attack_mode == "TAMPERED_VALUE":
        legit_sig, cert_ser = sign_canonical_for_authorized_sim(dev, sim_seq_counter, 720, 0.58)
        ok, code, reason = process_signed_sensor_packet(
            device_id=dev,
            seq=sim_seq_counter,
            adc=adc,
            voltage=volt,
            cert_serial=cert_ser,
            sig_hex=legit_sig,
            source="ATTACK_SIM"
        )
        return jsonify({"status": "blocked", "verdict": code, "reason": reason, "rejected_attacks": current_data["rejected_attacks"]})

    return jsonify({"status": "ignored", "reason": "Dummy telemetry disabled — system accepts REAL ESP32 hardware readings only"}), 403


@app.route("/api/stream")
def api_stream():
    def event_stream():
        q = []
        sse_clients.append(q)
        try:
            yield f"data: {json.dumps(current_data)}\n\n"
            while True:
                if q:
                    msg = q.pop(0)
                    yield f"data: {msg}\n\n"
                time.sleep(0.08)
        except GeneratorExit:
            if q in sse_clients:
                sse_clients.remove(q)

    return Response(event_stream(), mimetype="text/event-stream")


@app.route("/api/export")
def api_export():
    csv_lines = ["ID,Device,Timestamp,Raw_ADC,Voltage,Gas_State,Web_Alert_Active,Cert_Serial,Cert_Status,Signature\n"]
    if current_data["mysql_connected"]:
        conn = get_mysql_connection()
        if conn:
            try:
                cur = conn.cursor()
                cur.execute("SELECT id, device_id, timestamp, raw_adc, voltage, gas_state, buzzer_active, cert_serial, cert_status, signature_hash FROM sensor_readings ORDER BY id DESC")
                for r in cur.fetchall():
                    csv_lines.append(f"{r[0]},{r[1]},{r[2]},{r[3]},{r[4]},{r[5]},{r[6]},{r[7]},{r[8]},{r[9]}\n")
                cur.close()
                return Response("".join(csv_lines), mimetype="text/csv", headers={"Content-Disposition": "attachment;filename=gas_telemetry_certified.csv"})
            except Exception:
                pass

    try:
        conn = sqlite3.connect(SQLITE_DB)
        c = conn.cursor()
        c.execute("SELECT id, device_id, timestamp, raw_adc, voltage, gas_state, buzzer_active, cert_serial, cert_status, signature_hash FROM sensor_readings ORDER BY id DESC")
        for r in c.fetchall():
            csv_lines.append(f"{r[0]},{r[1]},{r[2]},{r[3]},{r[4]},{r[5]},{r[6]},{r[7]},{r[8]},{r[9]}\n")
        conn.close()
    except Exception as e:
        return str(e), 500

    return Response("".join(csv_lines), mimetype="text/csv", headers={"Content-Disposition": "attachment;filename=gas_telemetry_certified.csv"})


LOGO = f"""{C_GREEN}{C_BOLD}
  ███╗   ███╗ ██████╗ ██████╗ ██╗██╗   ██╗███████╗    ███████╗███████╗██████╗ ██╗   ██╗███████╗██████╗ 
  ████╗ ████║██╔═══██╗██╔══██╗██║██║   ██║██╔════╝    ██╔════╝██╔════╝██╔══██╗██║   ██║██╔════╝██╔══██╗
  ██╔████╔██║██║   ██║██████╔╝██║██║   ██║███████╗    ███████╗█████╗  ██████╔╝██║   ██║█████╗  ██████╔╝
  ██║╚██╔╝██║██║   ██║██╔══██╗██║██║   ██║╚════██║    ╚════██║██╔══╝  ██╔══██╗╚██╗ ██╔╝██╔══╝  ██╔══██╗
  ██║ ╚═╝ ██║╚██████╔╝██████╔╝██║╚██████╔╝███████║    ███████║███████╗██║  ██║ ╚████╔╝ ███████╗██║  ██║
  ╚═╝     ╚═╝ ╚═════╝ ╚═════╝ ╚═╝ ╚═════╝ ╚══════╝    ╚══════╝╚══════╝╚═╝  ╚═╝  ╚═══╝  ╚══════╝╚═╝  ╚═╝
  === [ TIER 3: MOBIUS GATEWAY, X.509 CERT VERIFIER & SAFETY SERVER (PORT 5000) ] ===
  Security: X.509 PKI + ECDSA-SHA256 Sensor Value Signing + MQTTS mTLS (Port 8885)
{C_RESET}"""

if __name__ == "__main__":
    print(LOGO)
    load_pki_certificates()
    current_data["cert_serial"] = sensor_cert_info["serial"]
    current_data["cert_valid_until"] = sensor_cert_info["valid_until"]
    current_data["local_wifi_ip"] = get_preferred_wifi_ip()

    init_databases()
    start_mqtt()

    t_serial = threading.Thread(target=serial_worker, daemon=True)
    t_serial.start()

    t_ubuntu = threading.Thread(target=ubuntu_gateway_worker, daemon=True)
    t_ubuntu.start()

    print(f"{C_GREEN}[DASHBOARD READY]{C_RESET} Local UI : http://127.0.0.1:5000  |  Wi-Fi LAN UI : http://{current_data['local_wifi_ip']}:5000")
    print(f"{C_MAGENTA}[UBUNTU GRAFANA ]{C_RESET} Auto-bridging on Wi-Fi {current_data['local_wifi_ip']}/24 (Pull URL: http://{current_data['local_wifi_ip']}:5000/ubuntu_bridge.py)")
    print(f"{C_CYAN}[CERT VERIFIER ]{C_RESET} Enforcing X.509 + ECDSA-SHA256 signature validation on all sensor values...\n")

    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
