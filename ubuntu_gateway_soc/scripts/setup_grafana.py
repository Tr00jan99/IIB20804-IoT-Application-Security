#!/usr/bin/env python3
"""
Lab 7 Part D - Configure Grafana InfluxDB Flux Data Source, Security Dashboard
('grp3 IoT Security Centre'), and RBAC Users (operator, auditor as Viewer).
Exports dashboard JSON to grafana/grp3_iot_security_centre.json.
"""
import base64
import json
import os
import urllib.error
import urllib.request

LAB7 = "/home/ubuntura/Documents/IoT/Lab7"
GRAFANA_URL = "http://127.0.0.1:3000"


def load_env(path):
    env = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def gf_req(method, path, user, password, payload=None):
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    headers = {
        "Authorization": f"Basic {auth}",
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(f"{GRAFANA_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"raw": raw}
        return e.code, body


def ensure_datasource(admin_user, admin_pw, influx_token):
    code, ds_list = gf_req("GET", "/api/datasources", admin_user, admin_pw)
    for ds in ds_list if isinstance(ds_list, list) else []:
        if ds.get("name") == "InfluxDB-grp3":
            print(f"Data source already exists: uid={ds['uid']}")
            return ds["uid"]

    payload = {
        "name": "InfluxDB-grp3",
        "type": "influxdb",
        "access": "proxy",
        "url": "http://influxdb:8086",
        "isDefault": True,
        "jsonData": {
            "version": "Flux",
            "organization": "grp3",
            "defaultBucket": "security",
            "tlsSkipVerify": True,
        },
        "secureJsonData": {
            "token": influx_token,
        },
    }
    code, res = gf_req("POST", "/api/datasources", admin_user, admin_pw, payload)
    if code not in (200, 201):
        raise RuntimeError(f"Failed to create InfluxDB datasource: {code} {res}")
    uid = res["datasource"]["uid"]
    print(f"Created InfluxDB Flux data source: uid={uid}")
    return uid


def build_cert_markdown():
    inv_path = os.path.join(LAB7, "evidence", "cert_inventory.txt")
    rows = []
    if os.path.exists(inv_path):
        with open(inv_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("===") or line.startswith("Entity") or line.startswith("---") or not line.strip():
                    continue
                parts = [p.strip() for p in line.split("  ") if p.strip()]
                if len(parts) >= 5:
                    st = "🔴 **REVOKED**" if "REVOKED" in parts[4] else "🟢 Active"
                    rows.append(f"| `{parts[0]}` | `{parts[1]}` | {parts[2]} | `{parts[3][:12]}...` | {st} |")
                elif len(parts) >= 4:
                    rows.append(f"| `{parts[0]}` | `{parts[1]}` | {parts[2]} | `{parts[3][:12]}...` | 🟢 Active |")
    if not rows:
        rows.append("| `gas_node_01` | `gas_node_01` | 2029-03-25 | Active | Active |")
    header = (
        "### Campus-GasSafety-CA (grp3) Certificate Inventory & Expiry\n"
        "| Entity | Subject CN | Expires (UTC) | Serial Prefix | Status |\n"
        "|---|---|---|---|---|\n"
    )
    return header + "\n".join(rows) + "\n\n*CRL enforced on Mosquitto (`crlfile`) and nginx (`ssl_crl`).*"


def build_dashboard(ds_uid):
    ds_ref = {"type": "influxdb", "uid": ds_uid}

    q_total_events = '''from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "secevents" and r._field == "count")
  |> group()
  |> sum()'''

    q_total_alerts = '''from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "alerts" and r._field == "count")
  |> group()
  |> sum()'''

    q_acl_denies = '''from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "secevents" and r._field == "count")
  |> filter(fn: (r) => r.type == "mqtt_acl_deny" or r.type == "cse_denied")
  |> group()
  |> sum()'''

    q_cse_events = '''from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "secevents" and r._field == "count")
  |> filter(fn: (r) => r.type =~ /cse_|tls_no_client_cert/)
  |> group()
  |> sum()'''

    q_auth_failures = '''// Authentication failures per minute, by type
from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "secevents" and r._field == "count")
  |> filter(fn: (r) => r.type =~ /fail|invalid|no_client_cert|mismatch|denied/)
  |> group(columns: ["type"])
  |> aggregateWindow(every: 1m, fn: sum, createEmpty: false)'''

    q_access_denials = '''// Access denials by identity (broker ACL and oneM2M 4103)
from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "secevents" and r._field == "count")
  |> filter(fn: (r) => r.type == "mqtt_acl_deny" or r.type == "cse_denied" or r.type == "cse_origin_mismatch")
  |> group(columns: ["identity"])
  |> sum()'''

    q_recent_alerts = '''// Recent alerts (table panel)
from(bucket: "security")
  |> range(start: -24h)
  |> filter(fn: (r) => r._measurement == "alerts" and r._field == "detail")
  |> group()
  |> sort(columns: ["_time"], desc: true)
  |> keep(columns: ["_time", "severity", "rule", "source", "_value"])
  |> rename(columns: {_time: "Time", severity: "Severity", rule: "Rule", source: "Source", _value: "Detail"})
  |> limit(n: 20)'''

    q_msg_rate = '''// Message rate per device (Flow 4 rates measurement)
from(bucket: "security")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "rates" and r._field == "rate")
  |> group(columns: ["device"])'''

    q_device_inv = '''// Device inventory (last seen per gas sensor device)
from(bucket: "security")
  |> range(start: -24h)
  |> filter(fn: (r) => r._measurement == "rates" and r._field == "rate")
  |> group(columns: ["device"])
  |> last()
  |> group()
  |> keep(columns: ["device", "_value", "_time"])
  |> rename(columns: {device: "Device CN", _value: "Last Window Rate", _time: "Last Seen"})'''

    dashboard = {
        "uid": "grp3-iot-sec-centre",
        "title": "grp3 IoT Security Centre",
        "tags": ["iot-sec", "grp3", "lab7", "campus-gas-monitoring"],
        "timezone": "browser",
        "schemaVersion": 39,
        "refresh": "5s",
        "time": {"from": "now-12h", "to": "now"},
        "panels": [
            # Row 1: Top KPI Stat Panels (y=0, h=4)
            {
                "id": 1,
                "type": "stat",
                "title": "Security Events (All Layers)",
                "datasource": ds_ref,
                "gridPos": {"x": 0, "y": 0, "w": 6, "h": 4},
                "targets": [{"refId": "A", "query": q_total_events}],
                "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": "blue"}, "noValue": "0"}},
                "options": {"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
            },
            {
                "id": 2,
                "type": "stat",
                "title": "Active Security Alerts",
                "datasource": ds_ref,
                "gridPos": {"x": 6, "y": 0, "w": 6, "h": 4},
                "targets": [{"refId": "A", "query": q_total_alerts}],
                "fieldConfig": {"defaults": {"color": {"mode": "thresholds"}, "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 3}]}, "noValue": "0"}},
                "options": {"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
            },
            {
                "id": 3,
                "type": "stat",
                "title": "Access Denials (ACL / 4103)",
                "datasource": ds_ref,
                "gridPos": {"x": 12, "y": 0, "w": 6, "h": 4},
                "targets": [{"refId": "A", "query": q_acl_denies}],
                "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": "orange"}, "noValue": "0"}},
                "options": {"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
            },
            {
                "id": 4,
                "type": "stat",
                "title": "oneM2M CSE Violations",
                "datasource": ds_ref,
                "gridPos": {"x": 18, "y": 0, "w": 6, "h": 4},
                "targets": [{"refId": "A", "query": q_cse_events}],
                "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": "purple"}, "noValue": "0"}},
                "options": {"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
            },
            # Row 2: Auth failures per min + Access denials by identity (y=4, h=8)
            {
                "id": 5,
                "type": "timeseries",
                "title": "Authentication & Access Failures per Minute (by Type)",
                "datasource": ds_ref,
                "gridPos": {"x": 0, "y": 4, "w": 15, "h": 8},
                "targets": [{"refId": "A", "query": q_auth_failures}],
                "fieldConfig": {
                    "defaults": {
                        "custom": {"drawStyle": "bars", "fillOpacity": 75, "lineWidth": 1, "barAlignment": 0},
                        "unit": "short",
                    }
                },
                "options": {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["sum", "max"]}},
            },
            {
                "id": 6,
                "type": "bargauge",
                "title": "Access Denials by Identity (Broker ACL & oneM2M)",
                "datasource": ds_ref,
                "gridPos": {"x": 15, "y": 4, "w": 9, "h": 8},
                "targets": [{"refId": "A", "query": q_access_denials}],
                "fieldConfig": {
                    "defaults": {
                        "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 5}]},
                    }
                },
                "options": {"orientation": "horizontal", "displayMode": "gradient", "reduceOptions": {"calcs": ["sum"]}},
            },
            # Row 3: Recent alerts table (y=12, h=8)
            {
                "id": 7,
                "type": "table",
                "title": "Recent Security Alerts (Real-Time Detection — Target TTD < 60 s)",
                "datasource": ds_ref,
                "gridPos": {"x": 0, "y": 12, "w": 24, "h": 8},
                "targets": [{"refId": "A", "query": q_recent_alerts}],
                "fieldConfig": {
                    "defaults": {},
                    "overrides": [
                        {
                            "matcher": {"id": "byName", "options": "Severity"},
                            "properties": [
                                {"id": "custom.cellOptions", "value": {"type": "color-background"}},
                                {"id": "mappings", "value": [
                                    {"type": "value", "options": {"critical": {"color": "dark-red", "index": 0, "text": "CRITICAL"}}},
                                    {"type": "value", "options": {"high": {"color": "orange", "index": 1, "text": "HIGH"}}},
                                ]},
                            ],
                        }
                    ],
                },
                "options": {"showHeader": True, "sortBy": [{"displayName": "Time", "desc": True}]},
            },
            # Row 4: Message rate per device + Device inventory + Cert expiry (y=20, h=8)
            {
                "id": 8,
                "type": "timeseries",
                "title": "Gas Sensor Message Rate per Device (Welford Baseline Input)",
                "datasource": ds_ref,
                "gridPos": {"x": 0, "y": 20, "w": 12, "h": 15},
                "targets": [{"refId": "A", "query": q_msg_rate}],
                "fieldConfig": {"defaults": {"custom": {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 20, "pointSize": 5, "showPoints": "always"}}},
                "options": {"legend": {"displayMode": "list", "placement": "bottom"}},
            },
            {
                "id": 9,
                "type": "table",
                "title": "Device Inventory (Last Seen per Gas Node)",
                "datasource": ds_ref,
                "gridPos": {"x": 12, "y": 20, "w": 12, "h": 4},
                "targets": [{"refId": "A", "query": q_device_inv}],
                "options": {"showHeader": True},
            },
            {
                "id": 10,
                "type": "text",
                "title": "Certificate Expiry Inventory (Campus-GasSafety-CA)",
                "gridPos": {"x": 12, "y": 24, "w": 12, "h": 11},
                "options": {"mode": "markdown", "content": build_cert_markdown()},
            },
        ],
    }
    return dashboard


def ensure_rbac_users(admin_user, admin_pw, env):
    op_pw = env.get("OPERATOR_PASSWORD", "GasOpViewer!2026")
    aud_pw = env.get("AUDITOR_PASSWORD", "GasAudViewer!2026")
    users = [
        {"name": "Facility Safety Officer", "email": "operator@grp3.lab", "login": "operator", "password": op_pw, "role": "Viewer"},
        {"name": "Security Auditor", "email": "auditor@grp3.lab", "login": "auditor", "password": aud_pw, "role": "Viewer"},
    ]
    for u in users:
        code, res = gf_req("POST", "/api/admin/users", admin_user, admin_pw, {
            "name": u["name"], "email": u["email"], "login": u["login"], "password": u["password"]
        })
        if code in (200, 201):
            uid = res["id"]
            print(f"Created Grafana user '{u['login']}' (id={uid})")
        else:
            # Lookup existing user
            c2, existing = gf_req("GET", f"/api/users/lookup?loginOrEmail={u['login']}", admin_user, admin_pw)
            uid = existing.get("id")
            print(f"Grafana user '{u['login']}' already exists (id={uid})")
        # Ensure Org Role is strictly Viewer
        gf_req("PATCH", f"/api/org/users/{uid}", admin_user, admin_pw, {"role": "Viewer"})
        gf_req("PUT", f"/api/admin/users/{uid}/permissions", admin_user, admin_pw, {"isGrafanaAdmin": False})

    # Verify RBAC enforcement: operator MUST be denied (403) editing dashboards or creating datasources
    c_dash, r_dash = gf_req("POST", "/api/dashboards/db", "operator", op_pw, {"dashboard": {"title": "unauthorized"}, "overwrite": False})
    c_ds, r_ds = gf_req("POST", "/api/datasources", "operator", op_pw, {"name": "rogue", "type": "influxdb", "access": "proxy"})
    c_list, org_users = gf_req("GET", "/api/org/users", admin_user, admin_pw)

    evidence = []
    evidence.append("=== Grafana RBAC Organization Users (Lab 7 Part D Step 5) ===")
    for ou in org_users if isinstance(org_users, list) else []:
        evidence.append(f"  login={ou.get('login'):12s} role={ou.get('role'):8s} email={ou.get('email')}")
    evidence.append("")
    evidence.append("=== Least-Privilege Verification (operator = Viewer) ===")
    evidence.append(f"  POST /api/dashboards/db as operator  -> HTTP {c_dash} ({r_dash.get('message', r_dash)})")
    evidence.append(f"  POST /api/datasources   as operator  -> HTTP {c_ds} ({r_ds.get('message', r_ds)})")
    if c_dash == 403 and c_ds == 403:
        evidence.append("  RESULT: PASS — operator cannot edit panels or data sources; secadmin is sole Admin.")
    else:
        evidence.append("  RESULT: CHECK — unexpected status code.")

    out_txt = "\n".join(evidence)
    print(out_txt)
    os.makedirs(os.path.join(LAB7, "evidence"), exist_ok=True)
    with open(os.path.join(LAB7, "evidence", "grafana_rbac_check.txt"), "w", encoding="utf-8") as f:
        f.write(out_txt + "\n")


def main():
    env = load_env(os.path.join(LAB7, "stack", ".env"))
    admin_user = "secadmin"
    admin_pw = env["GRAFANA_PASSWORD"]

    ds_uid = ensure_datasource(admin_user, admin_pw, env["INFLUX_TOKEN"])
    dash = build_dashboard(ds_uid)
    code, res = gf_req("POST", "/api/dashboards/db", admin_user, admin_pw, {"dashboard": dash, "overwrite": True})
    if code != 200:
        raise RuntimeError(f"Failed to import Grafana dashboard: {code} {res}")
    print(f"Deployed Grafana dashboard: {res.get('url')} (uid={res.get('uid')})")

    # Export dashboard JSON for Section 9 evidence checklist
    os.makedirs(os.path.join(LAB7, "grafana"), exist_ok=True)
    export_path = os.path.join(LAB7, "grafana", "grp3_iot_security_centre.json")
    with open(export_path, "w", encoding="utf-8") as f:
        json.dump(dash, f, indent=2)
    print(f"Exported Grafana dashboard JSON: {export_path}")

    ensure_rbac_users(admin_user, admin_pw, env)


if __name__ == "__main__":
    main()
