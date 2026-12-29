#!/usr/bin/env bash
# Lab 7 - PKI Extension & OpenSSL CA Database Setup (Group grp3)
# Reuses Lab 4 Campus-GasSafety-CA so existing broker, bridge, gas_node_01, and
# gas_node_02 certificates remain trusted without re-issuing edge credentials.
set -euo pipefail

LAB4_PKI="/home/ubuntura/Documents/IoT/Lab4/pki"
LAB7_DIR="/home/ubuntura/Documents/IoT/Lab7"
PKI_DIR="${LAB7_DIR}/pki"
STACK_PKI="${LAB7_DIR}/stack/pki"
GW_IP="192.168.135.152"
BROKER_HOST="gw.grp3.lab"

mkdir -p "${PKI_DIR}" "${STACK_PKI}" "${LAB7_DIR}/evidence"

# Copy Lab 4 PKI cleanly (preserving ca, broker, bridge, devices)
cp -a "${LAB4_PKI}/ca" "${PKI_DIR}/"
cp -a "${LAB4_PKI}/broker" "${PKI_DIR}/"
cp -a "${LAB4_PKI}/bridge" "${PKI_DIR}/"
cp -a "${LAB4_PKI}/devices" "${PKI_DIR}/"
cp -a "${LAB4_PKI}/ca.crt" "${PKI_DIR}/ca.crt"
cp -a "${LAB4_PKI}/client_ext.cnf" "${PKI_DIR}/client_ext.cnf"
mkdir -p "${PKI_DIR}/services" "${PKI_DIR}/ca/newcerts"

# Configure OpenSSL CA database for CRL generation & revocation drill (Lab 7 Part E)
cat > "${PKI_DIR}/ca.cnf" <<EOF
[ ca ]
default_ca = grp_ca

[ grp_ca ]
dir              = ${PKI_DIR}/ca
database         = \$dir/index.txt
new_certs_dir    = \$dir/newcerts
crlnumber        = \$dir/crlnumber
certificate      = \$dir/ca.crt
private_key      = \$dir/ca.key
serial           = \$dir/ca.srl
default_md       = sha256
default_days     = 825
default_crl_days = 30
policy           = policy_loose
unique_subject   = no
x509_extensions  = client_ext

[ policy_loose ]
countryName             = optional
stateOrProvinceName     = optional
organizationName        = optional
organizationalUnitName  = optional
commonName              = supplied

[ client_ext ]
basicConstraints = CA:FALSE
keyUsage = digitalSignature
extendedKeyUsage = clientAuth
EOF

touch "${PKI_DIR}/ca/index.txt"
if [ ! -f "${PKI_DIR}/ca/crlnumber" ]; then
  echo 1000 > "${PKI_DIR}/ca/crlnumber"
fi

# Generate Lab 7 client certificates (logshipper, dashboard, admin)
for svc in logshipper dashboard admin; do
  if [ ! -f "${PKI_DIR}/services/${svc}.crt" ]; then
    echo "[PKI] Issuing client certificate: CN=${svc}"
    openssl genrsa -out "${PKI_DIR}/services/${svc}.key" 2048 2>/dev/null
    openssl req -new -key "${PKI_DIR}/services/${svc}.key" \
      -subj "/C=MY/ST=KualaLumpur/O=UniKL-MIIT-IoTSec-grp3/CN=${svc}" \
      -out "${PKI_DIR}/services/${svc}.csr"
    openssl x509 -req -in "${PKI_DIR}/services/${svc}.csr" \
      -CA "${PKI_DIR}/ca/ca.crt" -CAkey "${PKI_DIR}/ca/ca.key" -CAcreateserial \
      -out "${PKI_DIR}/services/${svc}.crt" -days 825 -sha256 \
      -extfile "${PKI_DIR}/client_ext.cnf" 2>/dev/null
  fi
done

# Generate nginx oneM2M HTTPS server certificate
cat > "${PKI_DIR}/services/onem2m_ext.cnf" <<EOF
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:${BROKER_HOST},DNS:mobius.grp3.lab,DNS:localhost,IP:${GW_IP},IP:127.0.0.1
EOF

if [ ! -f "${PKI_DIR}/services/onem2m.crt" ]; then
  echo "[PKI] Issuing nginx oneM2M server certificate: CN=mobius.grp3.lab"
  openssl genrsa -out "${PKI_DIR}/services/onem2m.key" 2048 2>/dev/null
  openssl req -new -key "${PKI_DIR}/services/onem2m.key" \
    -subj "/C=MY/ST=KualaLumpur/O=UniKL-MIIT-IoTSec-grp3/CN=mobius.grp3.lab" \
    -out "${PKI_DIR}/services/onem2m.csr"
  openssl x509 -req -in "${PKI_DIR}/services/onem2m.csr" \
    -CA "${PKI_DIR}/ca/ca.crt" -CAkey "${PKI_DIR}/ca/ca.key" -CAcreateserial \
    -out "${PKI_DIR}/services/onem2m.crt" -days 825 -sha256 \
    -extfile "${PKI_DIR}/services/onem2m_ext.cnf" 2>/dev/null
fi

# Generate initial (empty) CRL so Mosquitto & nginx can validate revocation lists immediately
openssl ca -config "${PKI_DIR}/ca.cnf" -gencrl -out "${PKI_DIR}/crl.pem" 2>/dev/null

# Stage dashboard certs for Node-RED container (UID 1000 = ubuntura)
cp "${PKI_DIR}/ca.crt" "${STACK_PKI}/ca.crt"
cp "${PKI_DIR}/services/dashboard.crt" "${STACK_PKI}/dashboard.crt"
cp "${PKI_DIR}/services/dashboard.key" "${STACK_PKI}/dashboard.key"
chmod 644 "${STACK_PKI}/ca.crt" "${STACK_PKI}/dashboard.crt"
chmod 600 "${STACK_PKI}/dashboard.key"

# Generate Certificate Inventory for Grafana & Evidence
{
  echo "=== Campus-GasSafety-CA (grp3) Certificate Inventory ==="
  printf "%-18s %-22s %-26s %s\n" "Entity" "Subject CN" "Expires (UTC)" "Serial"
  printf "%-18s %-22s %-26s %s\n" "------------------" "----------------------" "--------------------------" "--------------------"
  for item in \
    "Root CA:${PKI_DIR}/ca/ca.crt" \
    "MQTT Broker:${PKI_DIR}/broker/broker.crt" \
    "oneM2M nginx:${PKI_DIR}/services/onem2m.crt" \
    "Bridge Service:${PKI_DIR}/bridge/bridge.crt" \
    "Log Shipper:${PKI_DIR}/services/logshipper.crt" \
    "Dashboard (NR):${PKI_DIR}/services/dashboard.crt" \
    "Admin Client:${PKI_DIR}/services/admin.crt" \
    "gas_node_01:${PKI_DIR}/devices/gas_node_01.crt" \
    "gas_node_02:${PKI_DIR}/devices/gas_node_02.crt"; do
    label="${item%%:*}"
    path="${item#*:}"
    cn="$(openssl x509 -in "$path" -noout -subject | sed 's/.*CN = //')"
    exp="$(openssl x509 -in "$path" -noout -enddate | sed 's/notAfter=//')"
    ser="$(openssl x509 -in "$path" -noout -serial | sed 's/serial=//')"
    printf "%-18s %-22s %-26s %s\n" "$label" "$cn" "$exp" "$ser"
  done
} | tee "${LAB7_DIR}/evidence/cert_inventory.txt"
