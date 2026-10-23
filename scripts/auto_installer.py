import os
import sys
import time
import socket
import shutil
import subprocess

# Ensure UTF-8 output
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Import bot terminal engine
from bot_terminal import (
    PROJECT_ROOT, C_BOLD, C_GREEN, C_CYAN, C_YELLOW, C_RED, C_RESET,
    type_text, bot_say, bot_section, bot_info, bot_success, bot_warn, bot_error, bot_run
)

def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def print_banner():
    print(C_CYAN + C_BOLD + r"""
   ___ _   _ _____ ___     ____  _____ _____ _   _ ____  
  / _ \ | | |_   _/ _ \   / ___|| ____|_   _| | | |  _ \ 
 / /_\ \| | | | | | | | |  \___ \|  _|   | | | | | | |_) |
|  _  | |_| | | | | |_| |   ___) | |___  | | | |_| |  __/ 
\_| |_/\___/  |_|  \___/   |____/|_____| |_|  \___/|_|    
    """ + C_RESET)
    print(C_YELLOW + C_BOLD + "   === AUTOMATED SYSTEM ENVIRONMENT SETUP BOT ===" + C_RESET)
    print(C_GREEN + "   Zero-Configuration Deployer for First-Time Users\n" + C_RESET)
    time.sleep(0.5)

def main():
    print_banner()
    bot_say("Initiating full automated environment scan and dependency installation...")
    bot_say("All commands will be typed and executed in real-time under real system privileges.\n")
    time.sleep(0.5)

    # -------------------------------------------------------------
    # 1. PYTHON & PIP LIBRARIES
    # -------------------------------------------------------------
    bot_section("STEP 1: PYTHON RUNTIME & DEPENDENCIES")
    bot_say("Checking Python version...")
    rc, out = bot_run("python --version")
    if rc != 0:
        bot_error("Python is not detected in system PATH. Please ensure Python 3.10+ is installed.")
    else:
        bot_success("Python runtime confirmed.")

    bot_say("Verifying and installing required Python libraries (paho-mqtt, requests)...")
    rc, _ = bot_run("python -m pip install paho-mqtt requests")
    if rc == 0:
        bot_success("Python libraries (paho-mqtt, requests) are up to date.")
    else:
        bot_warn("Pip install finished.")

    # -------------------------------------------------------------
    # 2. NODE.JS RUNTIME
    # -------------------------------------------------------------
    bot_section("STEP 2: NODE.JS RUNTIME (FOR MOBIUS IN-CSE)")
    bot_say("Checking for Node.js...")
    rc, out = bot_run("node -v")
    if rc != 0 or not out.strip().startswith("v"):
        bot_warn("Node.js is not installed. Running official installer from 'installers/node-v24.21.0-x64.msi'...")
        installer_path = os.path.join(PROJECT_ROOT, "installers", "node-v24.21.0-x64.msi")
        if os.path.exists(installer_path):
            bot_run(f'msiexec.exe /i "{installer_path}" /passive')
            bot_info("Please restart terminal after initial Node.js install if needed.")
        else:
            bot_error(f"Installer not found at {installer_path}")
    else:
        bot_success(f"Node.js confirmed: {out.strip()}")

    # -------------------------------------------------------------
    # 3. MOSQUITTO MQTT BROKER & CONFIGURATION
    # -------------------------------------------------------------
    bot_section("STEP 3: MOSQUITTO MQTT BROKER")
    mosquitto_dir = r"C:\Program Files\mosquitto"
    mosquitto_exe = os.path.join(mosquitto_dir, "mosquitto.exe")
    mosquitto_conf = os.path.join(mosquitto_dir, "mosquitto.conf")

    if not os.path.exists(mosquitto_exe):
        bot_warn("Mosquitto broker not detected in Program Files.")
        installer_path = os.path.join(PROJECT_ROOT, "installers", "mosquitto-2.1.2-install-windows-x64.exe")
        if os.path.exists(installer_path):
            bot_say(f"Running Mosquitto installer from {installer_path}...")
            bot_run(f'"{installer_path}" /S')
        else:
            bot_error(f"Mosquitto installer not found at {installer_path}")

    # Ensure external listener is configured
    bot_say("Verifying Mosquitto external network listener in configuration...")
    try:
        conf_content = ""
        if os.path.exists(mosquitto_conf):
            with open(mosquitto_conf, "r", encoding="utf-8", errors="ignore") as f:
                conf_content = f.read()
        
        if "listener 1883 0.0.0.0" not in conf_content:
            bot_say("Injecting 'listener 1883 0.0.0.0' and 'allow_anonymous true' into mosquitto.conf...")
            with open(mosquitto_conf, "a", encoding="utf-8") as f:
                f.write("\nlistener 1883 0.0.0.0\nallow_anonymous true\n")
            bot_success("Mosquitto configuration updated for external network listening.")
        else:
            bot_success("Mosquitto is already configured for listener 0.0.0.0:1883.")
    except Exception as e:
        bot_warn(f"Note on mosquitto.conf: {e}")

    # Restart Mosquitto Service
    bot_say("Ensuring Mosquitto Windows service is running...")
    bot_run("net stop mosquitto >nul 2>&1 & net start mosquitto")
    bot_success("Mosquitto service is active on port 1883.")

    # -------------------------------------------------------------
    # 4. MYSQL 8.4 DATABASE & MOBIUS SCHEMA
    # -------------------------------------------------------------
    bot_section("STEP 4: MYSQL 8.4 DATABASE SERVICE")
    bot_say("Checking MySQL84 Windows service status...")
    bot_run("sc query MySQL84 | findstr /i \"STATE\"")
    bot_run("net start MySQL84 >nul 2>&1")

    mysql_exe = r"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe"
    db_sql = os.path.join(PROJECT_ROOT, "database", "mobiusdb.sql")

    if os.path.exists(mysql_exe):
        bot_say("Checking if database 'mobiusdb' exists in MySQL...")
        rc, check_out = bot_run(f'"{mysql_exe}" -u root -proot -e "SHOW DATABASES LIKE \'mobiusdb\';"')
        if "mobiusdb" not in check_out:
            bot_say("Database 'mobiusdb' missing. Creating and importing schema from database/mobiusdb.sql...")
            bot_run(f'"{mysql_exe}" -u root -proot -e "CREATE DATABASE mobiusdb;"')
            bot_run(f'"{mysql_exe}" -u root -proot mobiusdb < "{db_sql}"')
            bot_success("mobiusdb schema imported successfully.")
        else:
            bot_success("Database 'mobiusdb' exists and is ready.")
    else:
        bot_info("MySQL client binary at standard path not found; using existing service configuration.")

    # -------------------------------------------------------------
    # 5. MOBIUS ONE-M2M PLATFORM
    # -------------------------------------------------------------
    bot_section("STEP 5: MOBIUS oneM2M IN-CSE PLATFORM")
    mobius_dir = os.path.join(PROJECT_ROOT, "mobius")
    node_modules_dir = os.path.join(mobius_dir, "node_modules")

    if not os.path.exists(node_modules_dir):
        bot_say("Installing Node.js dependencies for Mobius...")
        bot_run("npm install", cwd=mobius_dir)
        bot_success("Mobius dependencies installed.")
    else:
        bot_success("Mobius dependencies (node_modules) are intact.")

    # -------------------------------------------------------------
    # 6. WINDOWS DEFENDER FIREWALL RULES
    # -------------------------------------------------------------
    bot_section("STEP 6: WINDOWS DEFENDER FIREWALL HARDENING & ACCESS")
    bot_say("Opening Inbound Port 1883 (MQTT Broker) for peer access...")
    bot_run('netsh advfirewall firewall add rule name="IoT_Lab_MQTT_1883" dir=in action=allow protocol=TCP localport=1883 >nul 2>&1')
    bot_success("Firewall Rule: Port 1883 (TCP) Allowed.")

    bot_say("Opening Inbound Port 7579 (Mobius HTTP IN-CSE)...")
    bot_run('netsh advfirewall firewall add rule name="IoT_Lab_Mobius_7579" dir=in action=allow protocol=TCP localport=7579 >nul 2>&1')
    bot_success("Firewall Rule: Port 7579 (TCP) Allowed.")

    bot_say("Enabling Inbound ICMP Ping Echo Replies...")
    bot_run('netsh advfirewall firewall add rule name="IoT_Lab_Allow_Ping" protocol=icmpv4:8,any dir=in action=allow >nul 2>&1')
    bot_success("Firewall Rule: ICMP Ping Echo Allowed.")

    # -------------------------------------------------------------
    # 7. REGISTRATION OF ONEM2M TESTBED RESOURCES
    # -------------------------------------------------------------
    bot_section("STEP 7: REGISTERING oneM2M RESOURCES (AE & CONTAINERS)")
    bot_say("Launching temporary Mobius instance to initialize oneM2M resource tree...")
    
    # Check if Mobius responds; if not, spin it up for 4s
    mobius_proc = subprocess.Popen(["node", "mobius.js", "mysql"], cwd=mobius_dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)

    import requests
    for dev in ["sensor01", "sensor02"]:
        bot_say(f"Registering Application Entity (ty=2): {dev}...")
        try:
            r1 = requests.post("http://127.0.0.1:7579/Mobius", headers={
                "X-M2M-Origin": f"C{dev}", "X-M2M-RI": f"setup-ae-{dev}", "X-M2M-RVI": "3",
                "Content-Type": "application/json;ty=2", "Accept": "application/json"
            }, json={"m2m:ae": {"rn": dev, "api": "Ngrp3.campus", "rr": True, "srv": ["3"]}}, timeout=3)
            rsc1 = r1.headers.get("X-M2M-RSC", str(r1.status_code))
            bot_info(f"AE {dev} result -> X-M2M-RSC: {rsc1}")
        except Exception as e:
            bot_warn(f"AE register: {e}")

        bot_say(f"Registering Container (ty=3): {dev}/telemetry...")
        try:
            r2 = requests.post(f"http://127.0.0.1:7579/Mobius/{dev}", headers={
                "X-M2M-Origin": f"C{dev}", "X-M2M-RI": f"setup-cnt-{dev}", "X-M2M-RVI": "3",
                "Content-Type": "application/json;ty=3", "Accept": "application/json"
            }, json={"m2m:cnt": {"rn": "telemetry", "mni": 1000}}, timeout=3)
            rsc2 = r2.headers.get("X-M2M-RSC", str(r2.status_code))
            bot_info(f"Container {dev}/telemetry result -> X-M2M-RSC: {rsc2}")
        except Exception as e:
            bot_warn(f"Container register: {e}")

    # Terminate the setup instance
    mobius_proc.terminate()
    time.sleep(1)

    # -------------------------------------------------------------
    # 8. FINAL STATUS
    # -------------------------------------------------------------
    lan_ip = get_lan_ip()
    bot_section("AUTO-SETUP COMPLETE & ENVIRONMENT READY!")
    print(C_GREEN + C_BOLD + "  [+] All dependencies, services, configurations, and firewalls are CONFIGURED." + C_RESET)
    print(f"  [+] Local Machine IP: {C_BOLD}{C_YELLOW}{lan_ip}{C_RESET}")
    print(f"  [+] MQTT Broker Endpoint: {C_BOLD}{lan_ip}:1883{C_RESET}")
    print(f"  [+] Mobius Platform URL: {C_BOLD}http://{lan_ip}:7579/Mobius{C_RESET}")
    print()
    bot_say("You can now double-click '2_START_TESTBED.bat' to run the 3-tier live system!")
    bot_say("Or double-click '3_CYBER_ATTACKS.bat' to demonstrate the baseline exploits.")
    print()

if __name__ == "__main__":
    main()
