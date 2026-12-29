#!/usr/bin/env python3
"""
Lab 7 Part C - Deploy & Export Node-RED Security Processing Flows (Group grp3)
Deploys all 4 monitoring flows + shared InfluxDB & brute-force nodes into the
authenticated Node-RED 4.0 container via Admin API, and exports a sanitized
flows/flows.json (with credentials removed) for the Section 9 evidence checklist.
"""
import json
import os
import urllib.request
import urllib.parse

LAB7 = "/home/ubuntura/Documents/IoT/Lab7"
NR_URL = "http://127.0.0.1:1880"


def load_env(path):
    env = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def get_token(username, password):
    data = urllib.parse.urlencode({
        "client_id": "node-red-admin",
        "grant_type": "password",
        "scope": "*",
        "username": username,
        "password": password,
    }).encode("utf-8")
    req = urllib.request.Request(f"{NR_URL}/auth/token", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))["access_token"]


def build_flows(influx_token: str, sanitize: bool = False):
    tab_id = "tab-grp3-secmon"
    tls_id = "cfg-tls-dashboard"
    broker_id = "cfg-mqtt-gw"
    influx_id = "cfg-influx-grp3"

    fn_normalise_gw = """const e = msg.payload;
if (!e || !e.type) return null;
msg.event = {
    type: e.type,
    source: e.src || e.host || "ubunturaVM",
    identity: e.id || "none",
    detail: e.raw || JSON.stringify(e)
};
let f2bAlert = null;
if (e.type === "f2b_ban") {
    f2bAlert = {
        alert: {
            severity: "high",
            rule: "fail2ban-ssh-ban",
            source: e.src || e.host,
            detail: "fail2ban banned SSH attacker " + (e.src || "unknown")
        }
    };
}
return [msg, f2bAlert];"""

    fn_classify_cse = """let e;
try { e = JSON.parse(msg.payload); } catch (err) { return null; }
let type = null;
if (e.status === 400 && !e.cn)                     type = "tls_no_client_cert";
else if (e.status === 403 && !e.rsc)               type = "cse_origin_mismatch";
else if (e.rsc === "4103")                         type = "cse_denied";
else if (e.method === "DELETE")                    type = "cse_delete";
else if (e.method === "PUT" && /acp/i.test(e.uri)) type = "cse_acp_change";
if (!type) return null;
msg.event = {
    type: type,
    source: e.src || "unknown",
    identity: e.cn || "none",
    detail: `${e.origin || "none"} ${e.method} ${e.uri} -> ${e.status}/${e.rsc || "-"}`
};
return msg;"""

    fn_acp_watch = """msg.headers = { "X-M2M-RSC": "2000" };
const sgn = msg.payload && msg.payload["m2m:sgn"];
if (!sgn || sgn.vrq) { return [msg, null]; }
const net = sgn.nev && sgn.nev.net;
const alert = {
    payload: "",
    alert: {
        severity: "critical",
        rule: "acp-changed",
        source: sgn.sur || "/Mobius/acp-telemetry",
        detail: "net=" + net + " on " + (sgn.sur || "/Mobius/acp-telemetry")
    }
};
return [msg, alert];"""

    fn_count_plausibility = """// Flow 4: Per-device telemetry rate counter + SR-06 MQ-2 gas_ppm plausibility check
if (msg.topic === "tick") {
    const counts = context.get("counts") || {};
    const known = context.get("known") || [];
    context.set("counts", {});
    if (known.length === 0) return [null, null];
    return [known.map(d => ({ payload: { device: d, rate: counts[d] || 0 } })), null];
}
const parts = (msg.topic || "").split("/");
const d = parts[1] || "unknown";
const counts = context.get("counts") || {};
counts[d] = (counts[d] || 0) + 1;
context.set("counts", counts);
const known = context.get("known") || [];
if (!known.includes(d)) { known.push(d); context.set("known", known); }

let p = msg.payload;
if (typeof p === "string") {
    try { p = JSON.parse(p); } catch (err) { return [null, null]; }
}
if (!p || typeof p !== "object") return [null, null];

// SR-06: MQ-2 physical bounds (0-10,000 PPM) & erratic jump check (>2,000 PPM/100ms)
if (typeof p.gas_ppm === "number") {
    const now = Date.now();
    const prevMap = context.get("prev_ppm") || {};
    const prev = prevMap[d];
    prevMap[d] = { val: p.gas_ppm, ts: now };
    context.set("prev_ppm", prevMap);

    if (p.gas_ppm < 0 || p.gas_ppm > 10000) {
        return [null, {
            alert: {
                severity: "high",
                rule: "implausible-value",
                source: d,
                detail: "gas_ppm=" + p.gas_ppm + " out of physical bounds [0..10000] (SR-06)"
            }
        }];
    }
    if (prev && (now - prev.ts) <= 1000 && Math.abs(p.gas_ppm - prev.val) > 2000) {
        return [null, {
            alert: {
                severity: "high",
                rule: "implausible-value",
                source: d,
                detail: "erratic jump gas_ppm " + prev.val + " -> " + p.gas_ppm + " (SR-06)"
            }
        }];
    }
} else if (typeof p.temp === "number" && (p.temp < -10 || p.temp > 60)) {
    return [null, {
        alert: {
            severity: "high",
            rule: "implausible-value",
            source: d,
            detail: "temp=" + p.temp
        }
    }];
}
return [null, null];"""

    fn_rate_to_influx = """const r = msg.payload;
if (!r || !r.device) return null;
msg.measurement = "rates";
msg.payload = [{ rate: Number(r.rate) }, { device: String(r.device) }];
return msg;"""

    fn_zscore_welford = """// Welford online z-score detector (Lecture 6 / Lab 7 Flow 4)
const r = msg.payload;
if (!r || !r.device || typeof r.rate !== "number") return null;
const d = r.device;
const x = r.rate;
const stats = context.get("welford") || {};
const s = stats[d] || { n: 0, mean: 0, m2: 0 };

let alertMsg = null;
if (s.n >= 5) {
    const variance = s.n > 1 ? s.m2 / (s.n - 1) : 0;
    const std = Math.sqrt(variance);
    const z = std > 0.01 ? (x - s.mean) / std : (x > s.mean * 3 && x >= 15 ? 10.0 : 0);
    if (z > 3.0 && x >= 15) {
        alertMsg = {
            alert: {
                severity: "high",
                rule: "rate-anomaly-zscore",
                source: d,
                detail: `rate=${x}/min z=${z.toFixed(2)} (baseline mean=${s.mean.toFixed(1)}, std=${std.toFixed(2)})`
            }
        };
    }
}

// Update Welford baseline only for non-anomalous windows so floods do not poison stats
if (!alertMsg) {
    s.n += 1;
    const delta = x - s.mean;
    s.mean += delta / s.n;
    const delta2 = x - s.mean;
    s.m2 += delta * delta2;
    stats[d] = s;
    context.set("welford", stats);
}
return alertMsg;"""

    fn_to_influx = """const ev = msg.event;
if (!ev) return null;
msg.measurement = "secevents";
msg.payload = [
    { count: 1, detail: String(ev.detail || "") },
    { type: String(ev.type), source: String(ev.source || "unknown"), identity: String(ev.identity || "none") }
];
return msg;"""

    fn_alert_out = """const a = msg.alert;
if (!a) return null;
msg.measurement = "alerts";
msg.payload = [
    { count: 1, detail: String(a.detail || "") },
    { severity: String(a.severity || "high"), rule: String(a.rule || "unknown"), source: String(a.source || "unknown") }
];
return msg;"""

    fn_rule_bruteforce = """// Rule: brute force (5 or more failures from one source within 60 s)
const FAIL = ["mqtt_tls_fail", "ssh_fail", "ssh_invalid_user",
              "tls_no_client_cert", "cse_origin_mismatch", "cse_denied"];
if (!msg.event || !FAIL.includes(msg.event.type)) return null;
const now = Date.now();
const key = "f_" + msg.event.source + "_" + msg.event.type;
const t = (context.get(key) || []).filter(x => now - x < 60000);
t.push(now);
context.set(key, t);
if (t.length !== 5) return null;  // alert once per burst
return {
    alert: {
        severity: "high",
        rule: "auth-bruteforce",
        source: msg.event.source,
        detail: t.length + " failures in 60 s (" + msg.event.type + ")"
    }
};"""

    nodes = [
        {
            "id": tab_id,
            "type": "tab",
            "label": "grp3 IoT Security Centre",
            "disabled": False,
            "info": "Lab 7 security event ingestion, rule-based + statistical detection, and InfluxDB storage for Campus Gas Monitoring System (grp3)."
        },
        {
            "id": tls_id,
            "type": "tls-config",
            "name": "grp3-dashboard-mTLS",
            "cert": "/pki/dashboard.crt",
            "key": "/pki/dashboard.key",
            "ca": "/pki/ca.crt",
            "certname": "",
            "keyname": "",
            "caname": "",
            "servername": "gw.grp3.lab",
            "verifyservercert": True,
            "alpnprotocol": "",
            "uselocalfiles": True
        },
        {
            "id": broker_id,
            "type": "mqtt-broker",
            "name": "gw.grp3.lab (mTLS 8883)",
            "broker": "gw.grp3.lab",
            "port": "8883",
            "tls": tls_id,
            "clientid": "dashboard-nodered",
            "autoConnect": True,
            "usetls": True,
            "protocolVersion": "4",
            "keepalive": "60",
            "cleansession": True,
            "autoUnsubscribe": True,
            "birthTopic": "",
            "birthQos": "0",
            "birthPayload": "",
            "closeTopic": "",
            "closeQos": "0",
            "closePayload": "",
            "willTopic": "",
            "willQos": "0",
            "willPayload": ""
        },
        {
            "id": influx_id,
            "type": "influxdb",
            "hostname": "influxdb",
            "port": "8086",
            "protocol": "http",
            "database": "security",
            "name": "InfluxDB v2 (grp3/security)",
            "usetls": False,
            "tls": "",
            "influxdbVersion": "2.0",
            "url": "http://influxdb:8086",
            "timeout": "10",
            "rejectUnauthorized": True,
            "credentials": {"token": "<REDACTED_INFLUX_TOKEN>" if sanitize else influx_token}
        },
        # --- Flow 1: Gateway Events ---
        {
            "id": "n-f1-mqtt",
            "type": "mqtt in",
            "z": tab_id,
            "name": "F1: secmon/+/events (mTLS)",
            "topic": "secmon/+/events",
            "qos": "1",
            "datatype": "json",
            "broker": broker_id,
            "nl": False,
            "rap": True,
            "rh": 0,
            "inputs": 0,
            "x": 160,
            "y": 80,
            "wires": [["n-f1-norm"]]
        },
        {
            "id": "n-f1-norm",
            "type": "function",
            "z": tab_id,
            "name": "normalise-gw",
            "func": fn_normalise_gw,
            "outputs": 2,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 420,
            "y": 80,
            "wires": [["n-to-influx", "n-bruteforce"], ["n-alert-out"]]
        },
        # --- Flow 2: oneM2M Access Log ---
        {
            "id": "n-f2-tail",
            "type": "tail",
            "z": tab_id,
            "name": "F2: /logs/nginx/onem2m.json",
            "filetype": "text",
            "split": "[\\r]{0,1}\\n",
            "filename": "/logs/nginx/onem2m.json",
            "inputs": 0,
            "x": 160,
            "y": 170,
            "wires": [["n-f2-classify"]]
        },
        {
            "id": "n-f2-classify",
            "type": "function",
            "z": tab_id,
            "name": "classify-cse",
            "func": fn_classify_cse,
            "outputs": 1,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 420,
            "y": 170,
            "wires": [["n-to-influx", "n-bruteforce"]]
        },
        # --- Flow 3: Mobius Notifications ---
        {
            "id": "n-f3-http-in",
            "type": "http in",
            "z": tab_id,
            "name": "F3: POST /onem2m/notify",
            "url": "/onem2m/notify",
            "method": "post",
            "upload": False,
            "swaggerDoc": "",
            "x": 150,
            "y": 260,
            "wires": [["n-f3-acp-watch"]]
        },
        {
            "id": "n-f3-acp-watch",
            "type": "function",
            "z": tab_id,
            "name": "acp-watch",
            "func": fn_acp_watch,
            "outputs": 2,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 410,
            "y": 260,
            "wires": [["n-f3-http-resp"], ["n-alert-out"]]
        },
        {
            "id": "n-f3-http-resp",
            "type": "http response",
            "z": tab_id,
            "name": "200 OK (X-M2M-RSC)",
            "statusCode": "200",
            "headers": {},
            "x": 660,
            "y": 240,
            "wires": []
        },
        # --- Flow 4: Telemetry Rate & Plausibility (SR-06) ---
        {
            "id": "n-f4-mqtt",
            "type": "mqtt in",
            "z": tab_id,
            "name": "F4: telemetry/+/gas",
            "topic": "telemetry/+/gas",
            "qos": "0",
            "datatype": "auto-detect",
            "broker": broker_id,
            "nl": False,
            "rap": True,
            "rh": 0,
            "inputs": 0,
            "x": 140,
            "y": 360,
            "wires": [["n-f4-count"]]
        },
        {
            "id": "n-f4-tick",
            "type": "inject",
            "z": tab_id,
            "name": "tick (every 30s)",
            "props": [{"p": "topic", "vt": "str"}],
            "repeat": "30",
            "crontab": "",
            "once": False,
            "onceDelay": "10",
            "topic": "tick",
            "x": 140,
            "y": 420,
            "wires": [["n-f4-count"]]
        },
        {
            "id": "n-f4-count",
            "type": "function",
            "z": tab_id,
            "name": "count + gas_ppm plausibility",
            "func": fn_count_plausibility,
            "outputs": 2,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 420,
            "y": 390,
            "wires": [["n-f4-zscore", "n-f4-rate-influx"], ["n-alert-out"]]
        },
        {
            "id": "n-f4-zscore",
            "type": "function",
            "z": tab_id,
            "name": "zscore (Welford)",
            "func": fn_zscore_welford,
            "outputs": 1,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 680,
            "y": 370,
            "wires": [["n-alert-out"]]
        },
        {
            "id": "n-f4-rate-influx",
            "type": "function",
            "z": tab_id,
            "name": "rate-to-influx",
            "func": fn_rate_to_influx,
            "outputs": 1,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 680,
            "y": 430,
            "wires": [["n-influx-rates"]]
        },
        {
            "id": "n-influx-rates",
            "type": "influxdb out",
            "z": tab_id,
            "influxdb": influx_id,
            "name": "InfluxDB: rates",
            "measurement": "rates",
            "precision": "",
            "retentionPolicy": "",
            "database": "security",
            "precisionV18FluxV20": "ms",
            "retentionPolicyV18Flux": "",
            "org": "grp3",
            "bucket": "security",
            "x": 930,
            "y": 430,
            "wires": []
        },
        # --- Shared Nodes ---
        {
            "id": "n-to-influx",
            "type": "function",
            "z": tab_id,
            "name": "to-influx",
            "func": fn_to_influx,
            "outputs": 1,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 670,
            "y": 90,
            "wires": [["n-influx-events"]]
        },
        {
            "id": "n-influx-events",
            "type": "influxdb out",
            "z": tab_id,
            "influxdb": influx_id,
            "name": "InfluxDB: secevents",
            "measurement": "secevents",
            "precision": "",
            "retentionPolicy": "",
            "database": "security",
            "precisionV18FluxV20": "ms",
            "retentionPolicyV18Flux": "",
            "org": "grp3",
            "bucket": "security",
            "x": 930,
            "y": 90,
            "wires": []
        },
        {
            "id": "n-bruteforce",
            "type": "function",
            "z": tab_id,
            "name": "rule-bruteforce (5/60s)",
            "func": fn_rule_bruteforce,
            "outputs": 1,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 690,
            "y": 160,
            "wires": [["n-alert-out"]]
        },
        {
            "id": "n-alert-out",
            "type": "function",
            "z": tab_id,
            "name": "alert-out",
            "func": fn_alert_out,
            "outputs": 1,
            "noerr": 0,
            "initialize": "",
            "finalize": "",
            "libs": [],
            "x": 900,
            "y": 270,
            "wires": [["n-influx-alerts", "n-debug-alerts"]]
        },
        {
            "id": "n-influx-alerts",
            "type": "influxdb out",
            "z": tab_id,
            "influxdb": influx_id,
            "name": "InfluxDB: alerts",
            "measurement": "alerts",
            "precision": "",
            "retentionPolicy": "",
            "database": "security",
            "precisionV18FluxV20": "ms",
            "retentionPolicyV18Flux": "",
            "org": "grp3",
            "bucket": "security",
            "x": 1120,
            "y": 250,
            "wires": []
        },
        {
            "id": "n-debug-alerts",
            "type": "debug",
            "z": tab_id,
            "name": "Alert Debug",
            "active": True,
            "tosidebar": True,
            "console": True,
            "tostatus": False,
            "complete": "payload",
            "targetType": "msg",
            "x": 1110,
            "y": 310,
            "wires": []
        }
    ]
    return nodes


def main():
    env = load_env(os.path.join(LAB7, "stack", ".env"))
    token = get_token("secadmin", env["NODERED_PASSWORD"])

    live_flows = build_flows(env["INFLUX_TOKEN"], sanitize=False)
    body = json.dumps({"flows": live_flows}).encode("utf-8")
    req = urllib.request.Request(
        f"{NR_URL}/flows",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "Node-RED-API-Version": "v2",
            "Node-RED-Deployment-Type": "full",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        print(f"Deployed Node-RED flows successfully! rev={res.get('rev')}")

    # Export sanitized flows.json (credentials removed) for Section 9 evidence checklist
    sanitized = build_flows("", sanitize=True)
    for n in sanitized:
        if "credentials" in n:
            del n["credentials"]
    os.makedirs(os.path.join(LAB7, "flows"), exist_ok=True)
    out_path = os.path.join(LAB7, "flows", "flows.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(sanitized, f, indent=2)
    print(f"Exported sanitized flows (credentials stripped): {out_path}")


if __name__ == "__main__":
    main()
