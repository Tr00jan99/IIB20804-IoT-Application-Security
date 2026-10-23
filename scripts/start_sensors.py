import os
import sys
import time
import socket
import subprocess

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
SENSOR_SIM_PATH = os.path.join(SCRIPTS_DIR, "sensor_sim.py")

try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    local_ip = s.getsockname()[0]
    s.close()
except Exception:
    local_ip = "127.0.0.1"

print("="*75, flush=True)
print("   TIER 1: SENSOR TELEMETRY SIMULATORS (sensor01 & sensor02)", flush=True)
print(f"   Target Broker: {local_ip}:1883 | Topics: campus/<device>/telemetry", flush=True)
print("="*75, flush=True)
print(flush=True)

# Launch sensor01 and sensor02 with unbuffered output (-u) using exact script path
p1 = subprocess.Popen([sys.executable, "-u", SENSOR_SIM_PATH, "sensor01", "127.0.0.1"])
time.sleep(1)
p2 = subprocess.Popen([sys.executable, "-u", SENSOR_SIM_PATH, "sensor02", "127.0.0.1"])

try:
    p1.wait()
    p2.wait()
except KeyboardInterrupt:
    print("\n[Sensors] Terminating simulation...", flush=True)
    p1.terminate()
    p2.terminate()
