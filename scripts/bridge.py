import json
import socket
import requests
import paho.mqtt.client as mqtt

# ANSI Colors
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_GREEN = "\033[92m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

# Local host IP for external visibility
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    LOCAL_IP = s.getsockname()[0]
    s.close()
except Exception:
    LOCAL_IP = "127.0.0.1"

CSE = "http://127.0.0.1:7579/Mobius"   # Real oneM2M IN-CSE endpoint (HTTP baseline)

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
    print("="*75, flush=True)
    print("   TIER 2: MQTT-TO-MOBIUS HTTP BRIDGE", flush=True)
    print(f"   Listening on: {LOCAL_IP}:1883 (campus/+/telemetry)", flush=True)
    print(f"   Forwarding to: {CSE}/<device>/telemetry", flush=True)
    print("="*75, flush=True)
    
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="bridge")
    c.on_message = on_message
    c.connect("127.0.0.1", 1883)
    c.subscribe("campus/+/telemetry")
    print("[Bridge] Successfully connected to broker. Awaiting incoming messages...\n", flush=True)
    c.loop_forever()
