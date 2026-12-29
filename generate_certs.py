"""
Campus Facilities IoT Hazardous Gas Monitoring & Safety Alert System
PKI X.509 Certificate Generator (Root CA, MQTTS Broker Cert, & Sensor Cert)
Course: IIB20804 IoT Application Security - UniKL MIIT

Generates:
  1. certs/ca.crt & certs/ca.key               -> Campus IoT Root Certificate Authority (RSA-2048)
  2. certs/server.crt & certs/server.key       -> Mosquitto MQTTS Broker & Central Server Certificate (SAN: 127.0.0.1, localhost)
  3. certs/gas_sensor01.crt & gas_sensor01.key -> ESP32 Hardware Sensor Node Certificate (ECDSA P-256 / prime256v1)
  4. include/sensor_cert_keys.h                -> C/C++ Header embedding the ECDSA P-256 Private Key & X.509 Serial into ESP32 Flash
"""

import os
import ipaddress
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CERTS_DIR = os.path.join(BASE_DIR, "certs")
INCLUDE_DIR = os.path.join(BASE_DIR, "include")

os.makedirs(CERTS_DIR, exist_ok=True)
os.makedirs(INCLUDE_DIR, exist_ok=True)


def format_serial_hex(serial_int: int) -> str:
    h = f"{serial_int:X}"
    if len(h) % 2 != 0:
        h = "0" + h
    # Take first 8 bytes (16 hex chars) formatted with colons for clean UI display
    short_h = h[:16]
    return ":".join(short_h[i:i+2] for i in range(0, len(short_h), 2))


def generate_pki():
    now = datetime.now(timezone.utc) - timedelta(hours=1)

    # =========================================================================
    # 1. CAMPUS ROOT CERTIFICATE AUTHORITY (RSA-2048)
    # =========================================================================
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_subject = ca_issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "MY"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Kuala Lumpur"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "UniKL MIIT IoT Security Lab"),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "IIB20804 PKI Trust Root"),
        x509.NameAttribute(NameOID.COMMON_NAME, "UniKL-MIIT-Campus-IoT-Root-CA"),
    ])

    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_issuer)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )

    with open(os.path.join(CERTS_DIR, "ca.key"), "wb") as f:
        f.write(ca_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ))
    with open(os.path.join(CERTS_DIR, "ca.crt"), "wb") as f:
        f.write(ca_cert.public_bytes(serialization.Encoding.PEM))

    # =========================================================================
    # 2. SERVER / MOSQUITTO MQTTS BROKER CERTIFICATE (RSA-2048)
    # =========================================================================
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_subject = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "MY"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Kuala Lumpur"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "UniKL MIIT IoT Security Lab"),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Tier 2 & 3 MQTTS Gateway"),
        x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1"),
    ])

    server_cert = (
        x509.CertificateBuilder()
        .subject_name(server_subject)
        .issuer_name(ca_subject)
        .public_key(server_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=825))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH]),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    with open(os.path.join(CERTS_DIR, "server.key"), "wb") as f:
        f.write(server_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ))
    with open(os.path.join(CERTS_DIR, "server.crt"), "wb") as f:
        f.write(server_cert.public_bytes(serialization.Encoding.PEM))

    # =========================================================================
    # 3. ESP32 SENSOR DEVICE X.509 CERTIFICATE (ECDSA P-256 / prime256v1)
    # =========================================================================
    sensor_key = ec.generate_private_key(ec.SECP256R1())
    sensor_serial_int = x509.random_serial_number()
    sensor_serial_str = format_serial_hex(sensor_serial_int)

    sensor_subject = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "MY"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Kuala Lumpur"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "UniKL MIIT IoT Security Lab"),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Tier 1 Edge Sensor Node"),
        x509.NameAttribute(NameOID.COMMON_NAME, "gas_sensor01"),
    ])

    sensor_cert = (
        x509.CertificateBuilder()
        .subject_name(sensor_subject)
        .issuer_name(ca_subject)
        .public_key(sensor_key.public_key())
        .serial_number(sensor_serial_int)
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    sensor_key_pem = sensor_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    sensor_cert_pem = sensor_cert.public_bytes(serialization.Encoding.PEM)

    with open(os.path.join(CERTS_DIR, "gas_sensor01.key"), "wb") as f:
        f.write(sensor_key_pem)
    with open(os.path.join(CERTS_DIR, "gas_sensor01.crt"), "wb") as f:
        f.write(sensor_cert_pem)

    # =========================================================================
    # 4. GENERATE C++ HEADER FOR ESP32 FIRMWARE (include/sensor_cert_keys.h)
    # =========================================================================
    # Extract raw 32-byte ECDSA private scalar for fast mbedTLS ECDSA P-256 signing on ESP32
    priv_num = sensor_key.private_numbers().private_value
    priv_bytes = priv_num.to_bytes(32, byteorder="big")
    c_hex_array = ", ".join(f"0x{b:02X}" for b in priv_bytes)

    cert_pem_text = sensor_cert_pem.decode("utf-8").strip()

    header_content = f"""#ifndef SENSOR_CERT_KEYS_H
#define SENSOR_CERT_KEYS_H

/**
 * AUTO-GENERATED X.509 DEVICE IDENTITY & ECDSA P-256 SIGNING KEY
 * Subject CN : gas_sensor01
 * Issuer CN  : UniKL-MIIT-Campus-IoT-Root-CA
 * Algorithm  : ECDSA-SHA256 (NIST P-256 / secp256r1)
 * Serial No  : {sensor_serial_str}
 */

#define SENSOR_DEVICE_ID    "gas_sensor01"
#define SENSOR_CERT_SERIAL  "{sensor_serial_str}"

// 32-byte ECDSA P-256 Private Key Scalar (provisioned for gas_sensor01.crt)
static const unsigned char SENSOR_ECDSA_PRIV_KEY[32] = {{
    {c_hex_array}
}};

// Embedded X.509 Device Certificate (PEM)
static const char SENSOR_X509_CERT_PEM[] = R"EOF(
{cert_pem_text}
)EOF";

#endif // SENSOR_CERT_KEYS_H
"""

    header_path = os.path.join(INCLUDE_DIR, "sensor_cert_keys.h")
    with open(header_path, "w", encoding="utf-8") as f:
        f.write(header_content)

    # Generate mosquitto_mtls.conf for Tier 2 MQTTS Broker (Port 8885 mTLS + Port 1883 local)
    certs_dir_fwd = CERTS_DIR.replace("\\", "/")
    mosq_conf = f"""# ============================================================================
# Mosquitto MQTTS (Mutual TLS X.509) Configuration - UniKL MIIT IIB20804
# ============================================================================
per_listener_settings true

# Secure MQTTS Listener with Mandatory Client X.509 Certificate Verification (mTLS)
listener 8885 127.0.0.1
cafile {certs_dir_fwd}/ca.crt
certfile {certs_dir_fwd}/server.crt
keyfile {certs_dir_fwd}/server.key
require_certificate true
use_identity_as_username true
tls_version tlsv1.2
allow_anonymous true
"""
    with open(os.path.join(CERTS_DIR, "mosquitto_mtls.conf"), "w", encoding="utf-8") as f:
        f.write(mosq_conf)

    print("[PKI OK] Generated Root CA      : certs/ca.crt")
    print("[PKI OK] Generated Broker Cert  : certs/server.crt")
    print(f"[PKI OK] Generated Sensor Cert  : certs/gas_sensor01.crt (Serial: {sensor_serial_str})")
    print("[PKI OK] Embedded ESP32 Header  : include/sensor_cert_keys.h")
    print("[PKI OK] Mosquitto mTLS Config  : certs/mosquitto_mtls.conf")


if __name__ == "__main__":
    generate_pki()
