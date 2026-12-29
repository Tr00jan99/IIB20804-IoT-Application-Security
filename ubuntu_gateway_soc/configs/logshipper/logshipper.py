#!/usr/bin/env python3
"""
Lab 7 Part B - Security Log Shipper for Campus Gas Monitoring Gateway (grp3)
Tails Mosquitto, fail2ban, and systemd journal (sshd + ufw) logs and publishes
normalized JSON security events to secmon/<host>/events over MQTT/mTLS (8883).
"""
import json
import os
import re
import socket
import subprocess
import threading
import time
import paho.mqtt.client as mqtt

HOST = socket.gethostname()
BROKER_HOST = os.environ.get("SECMON_BROKER_HOST", "gw.grp3.lab")
BROKER_PORT = int(os.environ.get("SECMON_BROKER_PORT", "8883"))
CERT_DIR = os.environ.get("SECMON_CERT_DIR", "/opt/logshipper")

# Adjusted regex patterns verified against Ubuntu 24.04 (Mosquitto 2.0.18,
# OpenSSH 9.6p1, UFW, fail2ban 1.0.2). Documented in Lab 7 report per Part B Tip.
RULES = [
    (
        "mqtt_tls_fail",
        re.compile(r"OpenSSL Error|alert certificate required|peer did not return a certificate|certificate revoked"),
    ),
    (
        "mqtt_acl_deny",
        re.compile(r"Denied (?P<op>PUBLISH|SUBSCRIBE) from (?P<id>\S+)"),
    ),
    (
        "mqtt_connect",
        re.compile(r"New client connected from (?P<src>[\d.]+):\d+ as (?P<cid>\S+).*?u'(?P<id>[^']+)'"),
    ),
    (
        "mqtt_connect",
        re.compile(r"New client connected from (?P<src>[\d.]+):\d+ as (?P<id>\S+)"),
    ),
    (
        "ssh_fail",
        re.compile(r"Failed \S+ for (?:invalid user )?(?P<id>\S+) from (?P<src>[\d.]+)"),
    ),
    (
        "ssh_invalid_user",
        re.compile(r"Invalid user (?P<id>\S+) from (?P<src>[\d.]+)"),
    ),
    (
        "ssh_login",
        re.compile(r"Accepted \S+ for (?P<id>\S+) from (?P<src>[\d.]+)"),
    ),
    (
        "fw_block",
        re.compile(r"\[UFW BLOCK\].*SRC=(?P<src>[\d.]+).*DPT=(?P<port>\d+)"),
    ),
    (
        "f2b_ban",
        re.compile(r"Ban (?P<src>[\d.]+)"),
    ),
]

MQTT_NEW_CONN_RE = re.compile(r"New connection from (?P<src>[\d.]+):\d+ on port 8883")

# Compatible with both paho-mqtt 2.x (CallbackAPIVersion) and Ubuntu 24.04 apt 1.6.x
if hasattr(mqtt, "CallbackAPIVersion"):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="logshipper")

    def on_connect(c, userdata, flags, rc, properties=None):
        print(f"[logshipper] Connected to {BROKER_HOST}:{BROKER_PORT} via mTLS (rc={rc})", flush=True)
else:
    client = mqtt.Client(client_id="logshipper")

    def on_connect(c, userdata, flags, rc):
        print(f"[logshipper] Connected to {BROKER_HOST}:{BROKER_PORT} via mTLS (rc={rc})", flush=True)


client.tls_set(
    ca_certs=os.path.join(CERT_DIR, "ca.crt"),
    certfile=os.path.join(CERT_DIR, "logshipper.crt"),
    keyfile=os.path.join(CERT_DIR, "logshipper.key"),
)
client.on_connect = on_connect
client.reconnect_delay_set(min_delay=1, max_delay=15)
client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
client.loop_start()


def follow(cmd):
    last_mqtt_src = None
    cid_to_user = {}
    cid_to_src = {}
    while True:
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            for line in proc.stdout:
                m_conn = MQTT_NEW_CONN_RE.search(line)
                if m_conn:
                    last_mqtt_src = m_conn.group("src")
                for etype, rx in RULES:
                    m = rx.search(line)
                    if m:
                        fields = {k: v for k, v in m.groupdict().items() if v is not None}
                        if etype == "mqtt_connect":
                            cid = fields.get("cid")
                            uid = fields.get("id")
                            if cid and uid:
                                cid_to_user[cid] = uid
                                if "src" in fields:
                                    cid_to_src[cid] = fields["src"]
                        elif etype == "mqtt_acl_deny":
                            raw_id = fields.get("id", "")
                            if raw_id in cid_to_user:
                                fields["id"] = cid_to_user[raw_id]
                            if raw_id in cid_to_src:
                                fields["src"] = cid_to_src[raw_id]
                            elif last_mqtt_src:
                                fields["src"] = last_mqtt_src
                        elif etype == "mqtt_tls_fail":
                            if "src" not in fields and last_mqtt_src:
                                fields["src"] = last_mqtt_src
                        ev = {
                            "ts": time.time(),
                            "host": HOST,
                            "type": etype,
                            **fields,
                            "raw": line.strip()[:300],
                        }
                        client.publish(f"secmon/{HOST}/events", json.dumps(ev), qos=1)
                        break
            proc.wait()
        except Exception as exc:
            print(f"[logshipper] Error in follower {cmd}: {exc}", flush=True)
        time.sleep(2)


SOURCES = [
    ["tail", "-n0", "-F", "/var/log/mosquitto/mosquitto.log"],
    ["tail", "-n0", "-F", "/var/log/fail2ban.log"],
    ["journalctl", "-f", "-n0", "-o", "cat"],
]

if __name__ == "__main__":
    print(f"[logshipper] Starting gateway security log shipper on host={HOST}", flush=True)
    for cmd in SOURCES:
        threading.Thread(target=follow, args=(cmd,), daemon=True).start()
    while True:
        time.sleep(60)
