import psutil
import os

my_pid = os.getpid()
ancestor_pids = {my_pid}
try:
    curr = psutil.Process(my_pid)
    while curr.parent() is not None:
        curr = curr.parent()
        ancestor_pids.add(curr.pid)
except Exception:
    pass

killed = []
for p in psutil.process_iter(['pid', 'name', 'cmdline']):
    try:
        if p.info['pid'] in ancestor_pids:
            continue
        cmd = " ".join(p.info['cmdline'] or []).lower()
        name = (p.info['name'] or "").lower()

        # Kill server, monitor, db watcher, dedicated mTLS mosquitto instance, or stale platformio monitor
        if any(k in cmd for k in ["server.py", "mqtt_monitor.py", "db_watcher.py", "device monitor", "mosquitto_mtls.conf"]):
            p.kill()
            killed.append(p.info['pid'])
    except Exception:
        pass

print(f"Cleaned up {len(killed)} processes: {killed}")
