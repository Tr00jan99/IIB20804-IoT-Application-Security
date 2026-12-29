#!/usr/bin/env python3
"""
Lightweight oneM2M Mobius-compatible IN-CSE Backend for Lab 7 (Group grp3)
Sits behind nginx mTLS reverse proxy (port 8443 -> 127.0.0.1:7579).
Implements:
  - oneM2M ACP enforcement (returns X-M2M-RSC: 4103 on unauthorized operations)
  - AE / container / ACP resource management (gas_node_01, gas_node_02, acp-telemetry)
  - Real oneM2M m2m:sgn HTTP subscription notifications to Node-RED (/onem2m/notify)
"""
import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE_FILE = os.environ.get("ONEM2M_STATE_FILE", "/opt/onem2m/cse_state.json")
NOTIFY_URL = os.environ.get("ONEM2M_NOTIFY_URL", "http://127.0.0.1:1880/onem2m/notify")
LISTEN_HOST = os.environ.get("ONEM2M_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("ONEM2M_PORT", "7579"))

DEFAULT_STATE = {
    "acps": {
        "acp-telemetry": {
            "rn": "acp-telemetry",
            "pv": {
                "acr": [
                    {"acor": ["Cbridge-gas-grp3"], "acop": 63},
                    {"acor": ["Cgas_node_01", "Cgas_node_02"], "acop": 1},
                    {"acor": ["Cdashboard"], "acop": 2},
                ]
            },
            "pvs": {
                "acr": [
                    {"acor": ["Sgrp3admin", "Cadmin"], "acop": 63}
                ]
            },
        }
    },
    "aes": {
        "gas_node_01": {"rn": "gas_node_01", "aei": "Cgas_node_01", "acpi": ["acp-telemetry"], "cin": []},
        "gas_node_02": {"rn": "gas_node_02", "aei": "Cgas_node_02", "acpi": ["acp-telemetry"], "cin": []},
    },
    "subscriptions": {
        "sub-acp-watch": {
            "rn": "sub-acp-watch",
            "target": "/Mobius/acp-telemetry",
            "nu": [NOTIFY_URL],
            "net": [1, 2, 3, 4],
        }
    },
}

LOCK = threading.Lock()


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    save_state(DEFAULT_STATE)
    return json.loads(json.dumps(DEFAULT_STATE))


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


STATE = load_state()


def dispatch_acp_notification(sur: str, net: int, rep: dict):
    payload = {
        "m2m:sgn": {
            "sur": sur,
            "nev": {
                "net": net,
                "rep": rep,
            },
        }
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        NOTIFY_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "X-M2M-Origin": "/Mobius",
            "X-M2M-RI": f"notify-{int(time.time() * 1000)}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            print(f"[mobius-cse] Dispatched ACP notification to {NOTIFY_URL} -> HTTP {resp.status}", flush=True)
    except Exception as exc:
        print(f"[mobius-cse] Notification delivery warning: {exc}", flush=True)


class OneM2MHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[mobius-cse] {self.address_string()} {fmt % args}", flush=True)

    def _send_m2m(self, http_code: int, rsc: str, body: dict):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(http_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-M2M-RSC", rsc)
        self.send_header("X-M2M-RI", self.headers.get("X-M2M-RI", "req-0"))
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def _is_admin(self, origin: str) -> bool:
        return origin in ("Sgrp3admin", "Cadmin")

    def do_GET(self):
        origin = self.headers.get("X-M2M-Origin", "")
        path = self.path.split("?")[0].rstrip("/")
        with LOCK:
            if path == "/Mobius":
                if not origin:
                    return self._send_m2m(403, "4103", {"m2m:dbg": "ACCESS_DENIED: missing X-M2M-Origin"})
                return self._send_m2m(200, "2000", {"m2m:cb": {"rn": "Mobius", "acps": list(STATE["acps"].keys()), "aes": list(STATE["aes"].keys())}})
            if path.startswith("/Mobius/acp"):
                acp_name = path.split("/")[-1]
                if origin not in ("Sgrp3admin", "Cadmin", "Cdashboard", "Cauditor"):
                    return self._send_m2m(403, "4103", {"m2m:dbg": f"ACCESS_DENIED for origin {origin}"})
                if acp_name in STATE["acps"]:
                    return self._send_m2m(200, "2000", {"m2m:acp": STATE["acps"][acp_name]})
                return self._send_m2m(404, "4004", {"m2m:dbg": "NOT_FOUND"})
            if path.startswith("/Mobius/"):
                ae_name = path.split("/")[2]
                if ae_name in STATE["aes"]:
                    if origin not in ("Sgrp3admin", "Cadmin", "Cbridge-gas-grp3", "Cdashboard", f"C{ae_name}"):
                        return self._send_m2m(403, "4103", {"m2m:dbg": f"ACCESS_DENIED: {origin} cannot read {ae_name}"})
                    return self._send_m2m(200, "2000", {"m2m:ae": STATE["aes"][ae_name]})
        return self._send_m2m(404, "4004", {"m2m:dbg": "RESOURCE_NOT_FOUND"})

    def do_POST(self):
        origin = self.headers.get("X-M2M-Origin", "")
        path = self.path.split("?")[0].rstrip("/")
        body = self._read_json()
        with LOCK:
            if path == "/Mobius" and "m2m:ae" in body:
                if not self._is_admin(origin):
                    return self._send_m2m(403, "4103", {"m2m:dbg": "ACCESS_DENIED: admin origin required to register AE"})
                rn = body["m2m:ae"].get("rn", "new_ae")
                STATE["aes"][rn] = {"rn": rn, "aei": f"C{rn}", "acpi": ["acp-telemetry"], "cin": []}
                save_state(STATE)
                return self._send_m2m(201, "2001", {"m2m:ae": STATE["aes"][rn]})
            if path.startswith("/Mobius/"):
                parts = path.split("/")
                ae_name = parts[2]
                if ae_name not in STATE["aes"]:
                    return self._send_m2m(404, "4004", {"m2m:dbg": "AE_NOT_FOUND"})
                allowed = ("Sgrp3admin", "Cadmin", "Cbridge-gas-grp3", f"C{ae_name}")
                if origin not in allowed:
                    return self._send_m2m(403, "4103", {"m2m:dbg": f"ACCESS_DENIED: {origin} cannot CREATE under {ae_name}"})
                cin = body.get("m2m:cin", {"con": body})
                STATE["aes"][ae_name]["cin"].append({"ts": time.time(), "con": cin.get("con")})
                STATE["aes"][ae_name]["cin"] = STATE["aes"][ae_name]["cin"][-50:]
                save_state(STATE)
                return self._send_m2m(201, "2001", {"m2m:cin": cin})
        return self._send_m2m(400, "4000", {"m2m:dbg": "BAD_REQUEST"})

    def do_PUT(self):
        origin = self.headers.get("X-M2M-Origin", "")
        path = self.path.split("?")[0].rstrip("/")
        body = self._read_json()
        with LOCK:
            if "/acp" in path:
                acp_name = path.split("/")[-1]
                if not self._is_admin(origin):
                    return self._send_m2m(403, "4103", {"m2m:dbg": f"ACCESS_DENIED: {origin} cannot modify ACP {acp_name}"})
                if acp_name not in STATE["acps"]:
                    return self._send_m2m(404, "4004", {"m2m:dbg": "ACP_NOT_FOUND"})
                new_acp = body.get("m2m:acp", body)
                if "pv" in new_acp:
                    STATE["acps"][acp_name]["pv"] = new_acp["pv"]
                elif "add_rule" in new_acp:
                    STATE["acps"][acp_name]["pv"]["acr"].append(new_acp["add_rule"])
                save_state(STATE)
                rep = STATE["acps"][acp_name]
                threading.Thread(
                    target=dispatch_acp_notification,
                    args=(f"/Mobius/{acp_name}/sub-acp-watch", 1, rep),
                    daemon=True,
                ).start()
                return self._send_m2m(200, "2004", {"m2m:acp": rep})
        return self._send_m2m(403, "4103", {"m2m:dbg": "ACCESS_DENIED"})

    def do_DELETE(self):
        origin = self.headers.get("X-M2M-Origin", "")
        path = self.path.split("?")[0].rstrip("/")
        with LOCK:
            if not self._is_admin(origin):
                return self._send_m2m(403, "4103", {"m2m:dbg": f"ACCESS_DENIED: {origin} cannot DELETE {path}"})
            if path.startswith("/Mobius/"):
                target = path.split("/")[-1]
                if target in STATE["aes"]:
                    del STATE["aes"][target]
                    # Also remove from acp-telemetry
                    for acr in STATE["acps"]["acp-telemetry"]["pv"]["acr"]:
                        aei = f"C{target}"
                        if aei in acr.get("acor", []):
                            acr["acor"].remove(aei)
                    save_state(STATE)
                    return self._send_m2m(200, "2002", {"m2m:dbg": f"Deleted AE {target} and removed ACP rights"})
                if target in STATE["acps"]:
                    del STATE["acps"][target]
                    save_state(STATE)
                    threading.Thread(
                        target=dispatch_acp_notification,
                        args=(f"/Mobius/{target}/sub-acp-watch", 2, {"deleted": target}),
                        daemon=True,
                    ).start()
                    return self._send_m2m(200, "2002", {"m2m:dbg": f"Deleted ACP {target}"})
        return self._send_m2m(404, "4004", {"m2m:dbg": "RESOURCE_NOT_FOUND"})


if __name__ == "__main__":
    print(f"[mobius-cse] Listening on {LISTEN_HOST}:{LISTEN_PORT} (notify -> {NOTIFY_URL})", flush=True)
    ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), OneM2MHandler).serve_forever()
