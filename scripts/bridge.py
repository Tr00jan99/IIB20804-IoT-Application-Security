import os
import sys
import json
import requests
import paho.mqtt.client as mqtt

# Ensure scripts dir is in sys.path
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from net_utils import get_device_ip, print_network_banner

# ANSI Colors
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_GREEN = "\033[92m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

# Auto-detect device network IP
HOST_IP = sys.argv[1] if len(sys.argv) > 1 else get_device_ip()
CSE = "http://127.0.0.1:7579/Mobius"   # Local oneM2M IN-CSE endpoint

def post_cin(device, payload):
    # Insecure baseline: Forged Originator allowed without authentication
    headers = {
        "X-M2M-Origin": "C" + device,
        "X-M2M-RI": f"rq-{device}",
        "X-M2M-RVI": "3",
        "Content-Type": "application/json;ty=4",
        "Accept": "application/json"
    }
    try:
        r = requests.post(f"{CSE}/{device}/telemetry", headers=headers,
                          json={"m2m:cin": {"con": payload}}, timeout=5)
        rsc = r.headers.get("X-M2M-RSC", str(r.status_code))
        
        temp = payload.get("temp") if isinstance(payload, dict) else None
        status = str(payload.get("status", "")).upper() if isinstance(payload, dict) else ""
        
        # Check if malicious / injected reading
        if (temp is not None and (temp >= 50.0 or temp <= 0.0)) or "HIJACK" in status or "HACK" in status:
            print(f"{C_RED}{C_BOLD}[Bridge - ATTACK INJECTED] Forwarded Spoofed Value -> Device: {device} | Temp: {temp} C | RSC: {rsc} (Accepted into Mobius!){C_RESET}", flush=True)
        else:
            print(f"[Bridge] Forwarded -> Device: {device} | Temp: {temp} C | HTTP: {r.status_code} | X-M2M-RSC: {rsc}", flush=True)
            
    except Exception as e:
        print(f"[Bridge Error] Failed to reach Mobius: {e}", flush=True)

def on_message(client, userdata, msg):
    try:
        device = msg.topic.split("/")[1]
        payload = json.loads(msg.payload)
        post_cin(device, payload)
    except Exception as e:
        print(f"[Bridge Parse Error] {e}", flush=True)

if __name__ == "__main__":
    print_network_banner("Tier 2: MQTT-to-Mobius HTTP Bridge")
    
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="bridge")
    c.on_message = on_message
    c.connect("127.0.0.1", 1883)
    c.subscribe("campus/+/telemetry")
    print(f"[Bridge] Subscribed to campus/+/telemetry on broker. Forwarding to Mobius...\n", flush=True)
    c.loop_forever()
