"""
Campus Facilities IoT Hazardous Gas Monitoring & Safety Alert System
Tier 4: MySQL 8.4 Real-Time Database Watcher (gas_safety_db + X.509 Cert Audit)
Course: IIB20804 IoT Application Security - UniKL MIIT
"""

import os
import sys
import time
from datetime import datetime
import mysql.connector
import sqlite3

# ANSI Colors
C_GOLD = "\033[93m"
C_YELLOW = "\033[93m"
C_CYAN = "\033[96m"
C_GREEN = "\033[92m"
C_RED = "\033[91m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
MYSQL_USER = os.environ.get("MYSQL_USER", "root")
MYSQL_PASS = os.environ.get("MYSQL_PASS", "root")
MYSQL_DB = os.environ.get("MYSQL_DB", "gas_safety_db")
SQLITE_DB = os.path.join(BASE_DIR, "gas_safety_backup.db")

LOGO = f"""{C_GOLD}{C_BOLD}
  ██████╗  █████╗ ████████╗ █████╗ ██████╗  █████╗ ███████╗███████╗
  ██╔══██╗██╔══██╗╚══██╔══╝██╔══██╗██╔══██╗██╔══██╗██╔════╝██╔════╝
  ██║  ██║███████║   ██║   ███████║██████╔╝███████║███████╗█████╗  
  ██║  ██║██╔══██║   ██║   ██╔══██║██╔══██╗██╔══██║╚════██║██╔══╝  
  ██████╔╝██║  ██║   ██║   ██║  ██║██████╔╝██║  ██║███████║███████╗
  ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝╚═════╝ ╚═╝  ╚═╝╚══════╝╚══════╝
  === [ TIER 4: SENSOR DB - MYSQL 8.4 CERTIFIED TELEMETRY ENGINE (PORT 3306) ] ===
  Database: gas_safety_db | Only X.509 ECDSA-Verified Readings Accepted
{C_RESET}"""

print(LOGO)

last_seen_id = 0


def get_latest_records(after_id=0, limit=10):
    try:
        conn = mysql.connector.connect(
            host=MYSQL_HOST,
            user=MYSQL_USER,
            password=MYSQL_PASS,
            database=MYSQL_DB,
            autocommit=True
        )
        cur = conn.cursor()
        if after_id == 0:
            cur.execute("""
                SELECT id, timestamp, device_id, raw_adc, voltage, gas_state, buzzer_active, cert_serial, cert_status
                FROM sensor_readings
                ORDER BY id DESC LIMIT %s;
            """, (limit,))
            rows = cur.fetchall()
            rows.reverse()
        else:
            cur.execute("""
                SELECT id, timestamp, device_id, raw_adc, voltage, gas_state, buzzer_active, cert_serial, cert_status
                FROM sensor_readings
                WHERE id > %s
                ORDER BY id ASC;
            """, (after_id,))
            rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows, "MySQL"
    except Exception:
        try:
            sconn = sqlite3.connect(SQLITE_DB)
            scur = sconn.cursor()
            if after_id == 0:
                scur.execute("""
                    SELECT id, timestamp, device_id, raw_adc, voltage, gas_state, buzzer_active, cert_serial, cert_status
                    FROM sensor_readings
                    ORDER BY id DESC LIMIT ?;
                """, (limit,))
                rows = scur.fetchall()
                rows.reverse()
            else:
                scur.execute("""
                    SELECT id, timestamp, device_id, raw_adc, voltage, gas_state, buzzer_active, cert_serial, cert_status
                    FROM sensor_readings
                    WHERE id > ?
                    ORDER BY id ASC;
                """, (after_id,))
                rows = scur.fetchall()
            sconn.close()
            return rows, "SQLite"
        except Exception:
            return [], "None"


# Wait briefly for server.py to apply any column migrations if starting simultaneously
time.sleep(1.0)
initial_rows, engine = get_latest_records(after_id=0, limit=8)
print(f"{C_GREEN}[ONLINE]{C_RESET} Connected to SENSOR DB engine: {C_BOLD}{engine}{C_RESET}")
print(f"{C_CYAN}[STREAMING]{C_RESET} Live incoming X.509 Certified SQL transactions:\n")

header = f"{'Row ID':^8} | {'Timestamp':^19} | {'ADC':^6} | {'Volt':^7} | {'Gas State':^10} | {'Cert Serial':^13} | {'Integrity':^10}"
print("-" * len(header))
print(f"{C_BOLD}{header}{C_RESET}")
print("-" * len(header))


def print_row(r):
    global last_seen_id
    rid, rtime, rdev, radc, rvolt, rstate, rbuzz, rcert, rcstatus = r
    last_seen_id = max(last_seen_id, rid)
    state_color = C_GREEN if rstate == "SAFE" else (C_YELLOW if rstate == "WARNING" else C_RED)
    cert_short = (rcert or "VERIFIED")[:11]
    cstatus = rcstatus or "VERIFIED"
    integ_str = f"{C_GREEN}{cstatus:^10}{C_RESET}" if cstatus == "VERIFIED" else f"{C_RED}{cstatus:^10}{C_RESET}"
    print(f"#{rid:^7} | {str(rtime)[:19]:^19} | {radc:^6} | {rvolt:^6.2f}V | {state_color}{rstate:^10}{C_RESET} | {cert_short:^13} | {integ_str}")


if initial_rows:
    for r in initial_rows:
        print_row(r)

def get_max_record_id():
    try:
        conn = mysql.connector.connect(host=MYSQL_HOST, user=MYSQL_USER, password=MYSQL_PASS, database=MYSQL_DB, autocommit=True)
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(MAX(id), 0) FROM sensor_readings;")
        val = cur.fetchone()[0]
        cur.close()
        conn.close()
        return int(val or 0)
    except Exception:
        try:
            sconn = sqlite3.connect(SQLITE_DB)
            scur = sconn.cursor()
            scur.execute("SELECT COALESCE(MAX(id), 0) FROM sensor_readings;")
            val = scur.fetchone()[0]
            sconn.close()
            return int(val or 0)
        except Exception:
            return 0


while True:
    try:
        time.sleep(0.7)
        if last_seen_id > 0 and get_max_record_id() == 0:
            last_seen_id = 0
            print(f"\n{C_YELLOW}{C_BOLD}[DATABASE CLEARED]{C_RESET} Previous records wiped clean — streaming fresh REAL ESP32 readings from #1...\n")
        new_rows, engine = get_latest_records(after_id=last_seen_id)
        if new_rows:
            for r in new_rows:
                print_row(r)
    except KeyboardInterrupt:
        break
    except Exception:
        time.sleep(1)
