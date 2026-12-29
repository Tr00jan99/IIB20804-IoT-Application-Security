"""
Campus Facilities IoT Hazardous Gas Monitoring & Safety Alert System
Database Viewer Utility (MySQL gas_safety_db on localhost:3306)
Course: IIB20804 IoT Application Security - UniKL MIIT
"""

import sys
import os
import mysql.connector
import sqlite3

# Color codes
C_CYAN = "\033[96m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_BOLD = "\033[1m"
C_RESET = "\033[0m"

MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
MYSQL_USER = os.environ.get("MYSQL_USER", "root")
MYSQL_PASS = os.environ.get("MYSQL_PASS", "root")
MYSQL_DB = os.environ.get("MYSQL_DB", "gas_safety_db")
SQLITE_DB = "gas_safety_backup.db"

print(f"{C_CYAN}{C_BOLD}")
print("=" * 86)
print("  DATABASE VIEWER: CAMPUS FACILITIES IOT GAS SAFETY SYSTEM")
print("  Pangkalan Data: MySQL 8.4 (gas_safety_db) @ localhost:3306")
print("=" * 86)
print(f"{C_RESET}")

rows = []
total_count = 0
db_engine = "MySQL"

# Try MySQL first
try:
    conn = mysql.connector.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASS,
        database=MYSQL_DB
    )
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM sensor_readings;")
    total_count = cur.fetchone()[0]

    cur.execute("""
        SELECT id, timestamp, device_id, raw_adc, voltage, gas_state, buzzer_active
        FROM sensor_readings
        ORDER BY id DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    print(f"{C_GREEN}[STATUS: ONLINE]{C_RESET} Berjaya bersambung ke MySQL 8.4 (gas_safety_db).")
except Exception as e:
    db_engine = "SQLite (Backup)"
    print(f"{C_YELLOW}[MYSQL NOTICE]{C_RESET} {e}")
    print(f"{C_CYAN}[FALLBACK]{C_RESET} Membaca dari pangkalan data sandaran SQLite (gas_safety_backup.db)...")
    try:
        sconn = sqlite3.connect(SQLITE_DB)
        scur = sconn.cursor()
        scur.execute("SELECT COUNT(*) FROM sensor_readings;")
        total_count = scur.fetchone()[0]

        scur.execute("""
            SELECT id, timestamp, device_id, raw_adc, voltage, gas_state, buzzer_active
            FROM sensor_readings
            ORDER BY id DESC;
        """)
        rows = scur.fetchall()
        sconn.close()
    except Exception as se:
        print(f"{C_RED}[ERROR]{C_RESET} Gagal membaca database: {se}")

print(f"\n{C_BOLD}Statistik Pangkalan Data ({db_engine}):{C_RESET}")
print(f"  Jumlah Keseluruhan Rekod : {C_CYAN}{total_count}{C_RESET} rekod telemetry (TIADA HAD / UNLIMITED)")
print(f"  Paparan Terkini           : Semua {total_count} rekod penuh\n")

if not rows:
    print(f"{C_YELLOW}Pangkalan data masih kosong. Sila hidupkan START_SYSTEM.bat untuk mula merakam.{C_RESET}")
else:
    header = f"{'ID':^6} | {'Timestamp':^19} | {'Device':^12} | {'Raw ADC':^9} | {'Voltan':^8} | {'Status Gas':^10} | {'Web Alert':^9}"
    print("-" * len(header))
    print(f"{C_BOLD}{header}{C_RESET}")
    print("-" * len(header))

    for r in rows:
        rid, rtime, rdev, radc, rvolt, rstate, rbuzz = r
        state_color = C_GREEN if rstate == "SAFE" else (C_YELLOW if rstate == "WARNING" else C_RED)
        buzz_str = f"{C_RED}SIREN ON{C_RESET}" if rbuzz else "STANDBY"
        
        print(f"{rid:^6} | {str(rtime)[:19]:^19} | {rdev:^12} | {radc:^9} | {rvolt:^7.2f}V | {state_color}{rstate:^10}{C_RESET} | {buzz_str:^9}")

    print("-" * len(header))

print(f"\n{C_CYAN}[TIPS]: Rekod ini juga dipaparkan secara langsung pada Web Dashboard (http://localhost:5000){C_RESET}")
print("Boleh tekan Enter untuk tutup tetingkap ini.")
input()
