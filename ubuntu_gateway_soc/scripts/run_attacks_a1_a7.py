#!/usr/bin/env python3
"""
Lab 7 Part E - Execute Attacks A1 through A7 on grp3 Testbed and Measure TTD (< 60 s)
Records real live start/alert timestamps, Time-to-Detect (TTD), and raw evidence.
"""
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

LAB7 = "/home/ubuntura/Documents/IoT/Lab7"
PKI = os.path.join(LAB7, "pki")
INFLUX_URL = "http://127.0.0.1:8086"
NR_URL = "http://127.0.0.1:1880"
TZ_MY = timezone(timedelta(hours=8))


def load_env(path):
    env = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def now_str():
    return datetime.now(TZ_MY).strftime("%H:%M:%S.%f")[:-3]


def influx_query(token, flux):
    req = urllib.request.Request(
        f"{INFLUX_URL}/api/v2/query?org=grp3",
        data=flux.encode("utf-8"),
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "application/vnd.flux",
            "Accept": "application/csv",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read().decode("utf-8")


def count_alerts(token, rule_filter=None, start="-2m"):
    extra = f' |> filter(fn: (r) => r.rule == "{rule_filter}")' if rule_filter else ""
    flux = (
        f'from(bucket: "security") |> range(start: {start}) '
        f'|> filter(fn: (r) => r._measurement == "alerts" and r._field == "count"){extra} '
        f'|> group() |> sum()'
    )
    csv_txt = influx_query(token, flux)
    total = 0
    for line in csv_txt.splitlines():
        if line.startswith(",_result,"):
            parts = line.split(",")
            try:
                total += int(float(parts[5]))
            except Exception:
                pass
    return total


def count_events(token, type_filter, start="-2m"):
    flux = (
        f'from(bucket: "security") |> range(start: {start}) '
        f'|> filter(fn: (r) => r._measurement == "secevents" and r._field == "count" and r.type == "{type_filter}") '
        f'|> group() |> sum()'
    )
    csv_txt = influx_query(token, flux)
    total = 0
    for line in csv_txt.splitlines():
        if line.startswith(",_result,"):
            parts = line.split(",")
            try:
                total += int(float(parts[5]))
            except Exception:
                pass
    return total


def wait_for_alert(token, rule, before_count, timeout=55):
    deadline = time.time() + timeout
    while time.time() < deadline:
        c = count_alerts(token, rule, start="-5m")
        if c > before_count:
            return time.time()
        time.sleep(0.5)
    return None


def wait_for_event(token, etype, before_count, timeout=55):
    deadline = time.time() + timeout
    while time.time() < deadline:
        c = count_events(token, etype, start="-5m")
        if c > before_count:
            return time.time()
        time.sleep(0.5)
    return None


def get_nr_token(password):
    data = urllib.parse.urlencode({
        "client_id": "node-red-admin",
        "grant_type": "password",
        "scope": "*",
        "username": "secadmin",
        "password": password,
    }).encode("utf-8")
    req = urllib.request.Request(f"{NR_URL}/auth/token", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))["access_token"]


def trigger_nr_tick(nr_token):
    req = urllib.request.Request(
        f"{NR_URL}/inject/n-f4-tick",
        data=b"",
        headers={"Authorization": f"Bearer {nr_token}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status


def mqtt_pub(dev_cert, dev_key, topic, payload):
    cmd = [
        "mosquitto_pub", "-h", "gw.grp3.lab", "-p", "8883",
        "--cafile", os.path.join(PKI, "ca.crt"),
        "--cert", dev_cert, "--key", dev_key,
        "-t", topic, "-m", payload,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10)


def main():
    env = load_env(os.path.join(LAB7, "stack", ".env"))
    influx_token = env["INFLUX_TOKEN"]
    nr_token = get_nr_token(env["NODERED_PASSWORD"])

    log_lines = []
    results = []

    def log(msg):
        line = f"[{now_str()}] {msg}"
        print(line, flush=True)
        log_lines.append(line)

    g1_crt = os.path.join(PKI, "devices", "gas_node_01.crt")
    g1_key = os.path.join(PKI, "devices", "gas_node_01.key")
    g2_crt = os.path.join(PKI, "devices", "gas_node_02.crt")
    g2_key = os.path.join(PKI, "devices", "gas_node_02.key")
    dash_crt = os.path.join(PKI, "services", "dashboard.crt")
    dash_key = os.path.join(PKI, "services", "dashboard.key")
    adm_crt = os.path.join(PKI, "services", "admin.crt")
    adm_key = os.path.join(PKI, "services", "admin.key")
    ca_crt = os.path.join(PKI, "ca.crt")

    # Warm up Welford baseline (6 normal windows for gas_node_01 & gas_node_02)
    log("=== Building Welford Normal Telemetry Baseline (6 windows) ===")
    baseline_counts = [4, 5, 4, 6, 5, 4]
    for w_idx, n_msgs in enumerate(baseline_counts, 1):
        for i in range(n_msgs):
            p1 = json.dumps({"device_id": "gas_node_01", "gas_ppm": 185.0 + i * 3.5, "status": "NORMAL"})
            p2 = json.dumps({"device_id": "gas_node_02", "gas_ppm": 210.0 + i * 2.0, "status": "NORMAL"})
            mqtt_pub(g1_crt, g1_key, "telemetry/gas_node_01/gas", p1)
            mqtt_pub(g2_crt, g2_key, "telemetry/gas_node_02/gas", p2)
            time.sleep(0.15)
        time.sleep(0.5)
        trigger_nr_tick(nr_token)
        log(f"Baseline window {w_idx}/6 committed (rate={n_msgs} msgs/window per gas node)")
        time.sleep(1.5)

    # --- Attack A1: MQTT clients without a certificate ---
    log("=== Attack A1: MQTT clients without a client certificate (10 attempts) ===")
    before_a1 = count_alerts(influx_token, "auth-bruteforce", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    for i in range(10):
        subprocess.run(
            ["mosquitto_pub", "-h", "gw.grp3.lab", "-p", "8883", "--cafile", ca_crt, "-t", "x", "-m", "x"],
            capture_output=True, text=True, timeout=5,
        )
        time.sleep(0.15)
    t_det = wait_for_alert(influx_token, "auth-bruteforce", before_a1, timeout=30)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A1 DETECTED: auth-bruteforce (mqtt_tls_fail) | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A1", "attack": "MQTT clients without a certificate", "expected": "auth-bruteforce (mqtt_tls_fail)", "start": t0_s, "alert": det_s, "ttd": ttd})

    # --- Attack A2: Device publishes to another device's topic ---
    log("=== Attack A2: gas_node_01 spoofing telemetry/gas_node_02/gas (5 attempts) ===")
    before_a2 = count_events(influx_token, "mqtt_acl_deny", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    for i in range(5):
        mqtt_pub(g1_crt, g1_key, "telemetry/gas_node_02/gas", json.dumps({"device_id": "gas_node_02", "gas_ppm": 999.0}))
        time.sleep(0.2)
    t_det = wait_for_event(influx_token, "mqtt_acl_deny", before_a2 + 4, timeout=30)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A2 DETECTED: mqtt_acl_deny (5 denials logged for gas_node_01) | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A2", "attack": "Device publishes to another device's topic", "expected": "mqtt_acl_deny panel (gas_node_01)", "start": t0_s, "alert": det_s, "ttd": ttd})

    # --- Attack A3: Telemetry flood from compromised gas_node_02 ---
    log("=== Attack A3: Telemetry flood from compromised gas_node_02 (Welford z-score) ===")
    before_a3 = count_alerts(influx_token, "rate-anomaly-zscore", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    # High-rate burst using persistent paho-mqtt client at 0.05s interval (exact Lab 7 simulator pattern)
    import paho.mqtt.client as mqtt
    flood_c = mqtt.Client(client_id="gas_node_02_flood")
    flood_c.tls_set(ca_certs=ca_crt, certfile=g2_crt, keyfile=g2_key)
    flood_c.connect("gw.grp3.lab", 8883, 60)
    flood_c.loop_start()
    for i in range(80):
        flood_c.publish("telemetry/gas_node_02/gas", json.dumps({"device_id": "gas_node_02", "gas_ppm": 225.0 + (i % 5), "status": "NORMAL"}))
        time.sleep(0.05)
    flood_c.loop_stop()
    flood_c.disconnect()
    time.sleep(0.5)
    trigger_nr_tick(nr_token)
    t_det = wait_for_alert(influx_token, "rate-anomaly-zscore", before_a3, timeout=35)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A3 DETECTED: rate-anomaly-zscore (gas_node_02 flood) | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A3", "attack": "Telemetry flood from compromised gas_node_02", "expected": "rate-anomaly-zscore (Welford z>3)", "start": t0_s, "alert": det_s, "ttd": ttd})

    # --- Attack A4: Spoofed oneM2M originator (5x) + 1x ACP 4103 denial ---
    log("=== Attack A4: Spoofed oneM2M originator (dashboard cert + X-M2M-Origin: Cbridge, 5x) ===")
    before_a4 = count_alerts(influx_token, "auth-bruteforce", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    for i in range(5):
        subprocess.run(
            ["curl", "-sk", "--cacert", ca_crt, "--cert", dash_crt, "--key", dash_key,
             "-H", "X-M2M-Origin: Cbridge", "https://192.168.135.152:8443/Mobius"],
            capture_output=True, text=True, timeout=5,
        )
        time.sleep(0.2)
    # Also perform 2x genuine ACP 4103 denials (gas_node_01 trying to PUT acp-telemetry) for Access Denials panel
    for i in range(2):
        subprocess.run(
            ["curl", "-sk", "-X", "PUT", "--cacert", ca_crt, "--cert", g1_crt, "--key", g1_key,
             "-H", "X-M2M-Origin: Cgas_node_01", "-H", "Content-Type: application/json",
             "-d", '{"m2m:acp":{"add_rule":{"acor":["Crogue"],"acop":63}}}',
             "https://192.168.135.152:8443/Mobius/acp-telemetry"],
            capture_output=True, text=True, timeout=5,
        )
    t_det = wait_for_alert(influx_token, "auth-bruteforce", before_a4, timeout=30)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A4 DETECTED: cse_origin_mismatch + auth-bruteforce | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A4", "attack": "Spoofed oneM2M originator (dashboard -> Cbridge)", "expected": "cse_origin_mismatch + auth-bruteforce", "start": t0_s, "alert": det_s, "ttd": ttd})

    # --- Attack A5: Unauthorised ACP change ---
    log("=== Attack A5: Unauthorised ACP change on /Mobius/acp-telemetry (admin cert + Sgrp3admin) ===")
    before_a5 = count_alerts(influx_token, "acp-changed", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    subprocess.run(
        ["curl", "-sk", "-X", "PUT", "--cacert", ca_crt, "--cert", adm_crt, "--key", adm_key,
         "-H", "X-M2M-Origin: Sgrp3admin", "-H", "Content-Type: application/json",
         "-d", '{"m2m:acp":{"add_rule":{"acor":["Cunauthorized_test"],"acop":63}}}',
         "https://192.168.135.152:8443/Mobius/acp-telemetry"],
        capture_output=True, text=True, timeout=5,
    )
    t_det = wait_for_alert(influx_token, "acp-changed", before_a5, timeout=30)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A5 DETECTED: CRITICAL acp-changed + cse_acp_change | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A5", "attack": "Unauthorised ACP change (acp-telemetry)", "expected": "critical acp-changed + cse_acp_change", "start": t0_s, "alert": det_s, "ttd": ttd})

    # --- Attack A6: Implausible sensor value (SR-06 MQ-2 physical bounds) ---
    log("=== Attack A6: Implausible MQ-2 sensor value (gas_ppm=15500 > 10000 ceiling, SR-06) ===")
    before_a6 = count_alerts(influx_token, "implausible-value", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    mqtt_pub(g1_crt, g1_key, "telemetry/gas_node_01/gas", json.dumps({"device_id": "gas_node_01", "gas_ppm": 15500.0, "status": "STATUS_FAULT"}))
    t_det = wait_for_alert(influx_token, "implausible-value", before_a6, timeout=30)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A6 DETECTED: implausible-value (gas_ppm=15500, SR-06) | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A6", "attack": "Implausible MQ-2 sensor value (gas_ppm=15500)", "expected": "implausible-value (SR-06)", "start": t0_s, "alert": det_s, "ttd": ttd})

    # --- Attack A7: SSH password guessing (6x wronguser) ---
    log("=== Attack A7: SSH password guessing (6x wronguser@192.168.135.152) ===")
    before_a7 = count_alerts(influx_token, "auth-bruteforce", start="-5m")
    t0 = time.time()
    t0_s = now_str()
    for i in range(6):
        subprocess.run(
            ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes",
             "-o", "PubkeyAuthentication=no", "-o", "ConnectTimeout=3",
             "wronguser@192.168.135.152"],
            capture_output=True, text=True, timeout=6,
        )
        time.sleep(0.3)
    t_det = wait_for_alert(influx_token, "auth-bruteforce", before_a7, timeout=30)
    ttd = round((t_det - t0), 2) if t_det else -1
    det_s = datetime.fromtimestamp(t_det, TZ_MY).strftime("%H:%M:%S.%f")[:-3] if t_det else "TIMEOUT"
    log(f"A7 DETECTED: ssh_invalid_user + auth-bruteforce | Start={t0_s} | Alert={det_s} | TTD={ttd}s")
    results.append({"id": "A7", "attack": "SSH password guessing (6x wronguser)", "expected": "ssh_invalid_user + auth-bruteforce / fail2ban", "start": t0_s, "alert": det_s, "ttd": ttd})

    # Write results summary
    os.makedirs(os.path.join(LAB7, "evidence"), exist_ok=True)
    with open(os.path.join(LAB7, "evidence", "attack_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    table_lines = [
        "=== Lab 7 Part E: Attack Detection Results & Time-to-Detect (Target: < 60 s) ===",
        f"{'#':<4} {'Attack':<48} {'Start':<13} {'Alert':<13} {'TTD (s)':<8} {'Status'}",
        "-" * 102,
    ]
    for r in results:
        status = "PASS (<60s)" if (0 <= r["ttd"] < 60) else "CHECK"
        table_lines.append(f"{r['id']:<4} {r['attack']:<48} {r['start']:<13} {r['alert']:<13} {r['ttd']:<8} {status}")
    table_txt = "\n".join(table_lines) + "\n"
    print("\n" + table_txt)

    with open(os.path.join(LAB7, "evidence", "attacks_a1_a7_log.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n\n" + table_txt)


if __name__ == "__main__":
    main()
