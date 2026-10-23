import os
import sys
import time
import subprocess

# Ensure scripts dir is in sys.path
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from net_utils import get_device_ip, print_network_banner

SENSOR_SIM_PATH = os.path.join(SCRIPTS_DIR, "sensor_sim.py")

# Auto-detect IP (or accept CLI argument if specified)
TARGET_IP = sys.argv[1] if len(sys.argv) > 1 else get_device_ip()

print_network_banner("Tier 1: Dual Sensor Simulators (sensor01 & sensor02)")

# Launch sensor01 and sensor02 with unbuffered output (-u) targeting the detected IP
p1 = subprocess.Popen([sys.executable, "-u", SENSOR_SIM_PATH, "sensor01", TARGET_IP])
time.sleep(1)
p2 = subprocess.Popen([sys.executable, "-u", SENSOR_SIM_PATH, "sensor02", TARGET_IP])

try:
    p1.wait()
    p2.wait()
except KeyboardInterrupt:
    print("\n[Sensors] Terminating simulation...", flush=True)
    p1.terminate()
    p2.terminate()
