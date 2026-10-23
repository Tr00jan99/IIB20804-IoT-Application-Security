import json
import random
import socket
import sys
import time
import paho.mqtt.client as mqtt

# ANSI Colors
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_GREEN = "\033[92m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

DEVICE = sys.argv[1] if len(sys.argv) > 1 else "sensor01"
BROKER = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"

# Hijack state
compromised_temp = None
compromised_until = 0

def on_external_message(client, userdata, msg):
    global compromised_temp, compromised_until
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        temp = data.get("temp")
        status = str(data.get("status", "")).upper()
        attacker = data.get("attacker")
        
        # Detect if an attacker injected an anomalous value or exploit payload
        if (temp is not None and (temp >= 50.0 or temp <= 0.0)) or \
           any(keyword in status for keyword in ["HACKED", "EXPLOITED", "INJECTED", "PWNED", "ATTACK"]) or \
           attacker is not None:
            
            compromised_temp = float(temp) if temp is not None else 99.9
            compromised_until = time.time() + 45 # Lock corrupted state for 45 seconds!
            
            print(f"\n{C_RED}{C_BOLD}[{DEVICE}] 🚨 ALERT: ROGUE DATA INJECTION DETECTED!{C_RESET}", flush=True)
            print(f"{C_YELLOW}   Injected Payload: {data}{C_RESET}", flush=True)
            print(f"{C_RED}   Sensor value has been HIJACKED to: {compromised_temp} C for 45s!{C_RESET}\n", flush=True)
    except Exception:
        pass

# Setup MQTT Client
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{DEVICE}_sim")
c.on_message = on_external_message
c.connect(BROKER, 1883)
c.subscribe(f"campus/{DEVICE}/telemetry") # Listen to our own topic to detect rogue peer injections
c.loop_start()

print(f"{C_GREEN}[{DEVICE}] Simulator active on broker {BROKER}:1883.{C_RESET}", flush=True)
print(f"[{DEVICE}] Publishing to 'campus/{DEVICE}/telemetry' every 5s...", flush=True)

try:
    while True:
        now = time.time()
        
        if now < compromised_until and compromised_temp is not None:
            # COMPROMISED STATE: Output the attacker's injected temperature!
            remaining = int(compromised_until - now)
            reading = {
                "device": DEVICE,
                "temp": compromised_temp,
                "hum": 0,
                "status": "HIJACKED_BY_ATTACKER",
                "ts": int(now)
            }
            topic = f"campus/{DEVICE}/telemetry"
            # Publish hijacked state
            c.publish(topic, json.dumps(reading), qos=1)
            print(f"{C_RED}{C_BOLD}[{DEVICE} - COMPROMISED ({remaining}s left)] PUBLISH -> Temp: {compromised_temp} C | Status: HIJACKED{C_RESET}", flush=True)
        else:
            # NORMAL LEGITIMATE STATE
            reading = {
                "device": DEVICE,
                "temp": round(random.uniform(24.0, 31.5), 1),
                "hum": random.randint(55, 78),
                "status": "NORMAL",
                "ts": int(now)
            }
            topic = f"campus/{DEVICE}/telemetry"
            c.publish(topic, json.dumps(reading), qos=1)
            print(f"[{DEVICE}] PUBLISH -> Temp: {reading['temp']} C | Hum: {reading['hum']}% | Status: NORMAL", flush=True)
            
        time.sleep(5)
except KeyboardInterrupt:
    print(f"\n[{DEVICE}] Stopping simulator...", flush=True)
    c.loop_stop()
    c.disconnect()
