"""
PlatformIO Pre-Build Hook: Ensures X.509 PKI certificates & include/sensor_cert_keys.h
are generated locally before compiling ESP32 firmware (so private keys never need to be stored in Git).
"""
import os

Import("env")  # type: ignore

proj_dir = env.subst("$PROJECT_DIR")  # type: ignore
header_path = os.path.join(proj_dir, "include", "sensor_cert_keys.h")

if not os.path.exists(header_path):
    print("[PKI PRE-BUILD] Generating local X.509 certificates and include/sensor_cert_keys.h...")
    import sys
    sys.path.insert(0, proj_dir)
    import generate_certs
    generate_certs.generate_pki()
