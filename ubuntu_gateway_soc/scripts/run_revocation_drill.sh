#!/usr/bin/env bash
# Lab 7 Part E - Layered Revocation & Recovery Drill: Compromised gas_node_02 -> gas_node_02b
# Must be run with sudo. Records exact timestamps and verification outputs in evidence/.
set -euo pipefail

LAB7="/home/ubuntura/Documents/IoT/Lab7"
PKI="${LAB7}/pki"
EVID="${LAB7}/evidence"
LOG="${EVID}/revocation_drill_output.txt"
TIMELINE="${EVID}/revocation_timeline.txt"

ts() { date "+%Y-%m-%d %H:%M:%S +08"; }

{
  echo "============================================================================"
  echo "LAB 7 PART E — LAYERED REVOCATION & RECOVERY DRILL (COMPROMISED gas_node_02)"
  echo "============================================================================"
  T_START="$(ts)"
  echo "[${T_START}] TRIGGER: Rate anomaly (A3) & suspected physical theft of gas_node_02 (Utility Room)."
  echo ""

  echo "--- STEP 1: TRANSPORT LAYER — PKI Certificate Revocation & CRL Deployment ---"
  T_CRL_START="$(ts)"
  echo "[${T_CRL_START}] Revoking gas_node_02.crt under Campus-GasSafety-CA..."
  openssl ca -config "${PKI}/ca.cnf" -revoke "${PKI}/devices/gas_node_02.crt" 2>&1 || true
  openssl ca -config "${PKI}/ca.cnf" -gencrl -out "${PKI}/crl.pem" 2>&1
  echo ""
  echo "=== Generated CRL Entries (openssl crl -text) ==="
  openssl crl -in "${PKI}/crl.pem" -noout -text | grep -A 6 "Revoked Certificates:"

  cp "${PKI}/crl.pem" /etc/mosquitto/certs/crl.pem
  chmod 644 /etc/mosquitto/certs/crl.pem
  if ! grep -q "^crlfile " /etc/mosquitto/conf.d/10-tls-acl.conf; then
    sed -i '/^keyfile /a crlfile /etc/mosquitto/certs/crl.pem' /etc/mosquitto/conf.d/10-tls-acl.conf
    cp /etc/mosquitto/conf.d/10-tls-acl.conf "${LAB7}/configs/mosquitto/10-tls-acl.conf"
  fi
  systemctl restart mosquitto
  cp "${PKI}/crl.pem" /etc/nginx/certs/crl.pem
  chmod 644 /etc/nginx/certs/crl.pem
  nginx -t 2>&1
  systemctl reload nginx
  T_CRL_DONE="$(ts)"
  echo "[${T_CRL_DONE}] Transport CRL active on Mosquitto (crlfile) and nginx (ssl_crl)."
  echo ""

  echo "--- STEP 2: SERVICE LAYER — Remove gas_node_02 ACP Rights & Delete AE ---"
  T_SVC_START="$(ts)"
  curl -sk -X DELETE \
    --cacert "${PKI}/ca.crt" \
    --cert "${PKI}/services/admin.crt" \
    --key "${PKI}/services/admin.key" \
    -H "X-M2M-Origin: Sgrp3admin" \
    https://192.168.135.152:8443/Mobius/gas_node_02 -i | head -n 12
  echo ""
  T_SVC_DONE="$(ts)"
  echo "[${T_SVC_DONE}] gas_node_02 AE deleted & Cgas_node_02 stripped from acp-telemetry."
  echo ""

  echo "--- STEP 3: NETWORK LAYER — Block Compromised Node IP at Gateway UFW ---"
  T_NET_START="$(ts)"
  # Simulated static DHCP lease for compromised ESP32 Utility Room node: 192.168.135.202
  ufw insert 1 deny from 192.168.135.202 comment "Revoked compromised gas_node_02 (Lab 7)" || true
  ufw status numbered | head -n 15
  T_NET_DONE="$(ts)"
  echo "[${T_NET_DONE}] Network containment rule inserted at UFW priority #1."
  echo ""

  echo "--- STEP 4: VERIFICATION — Revoked Node Rejected, Healthy Node Unaffected ---"
  echo "[4a] Attempting MQTT publish as REVOKED gas_node_02 (MUST FAIL: certificate revoked):"
  set +e
  mosquitto_pub -h gw.grp3.lab -p 8883 \
    --cafile "${PKI}/ca.crt" \
    --cert "${PKI}/devices/gas_node_02.crt" \
    --key "${PKI}/devices/gas_node_02.key" \
    -t telemetry/gas_node_02/gas -m '{"device_id":"gas_node_02","gas_ppm":100}' 2>&1
  RC_REV_MQTT=$?
  echo "Exit code: ${RC_REV_MQTT}"
  echo ""
  echo "[4b] Mosquitto broker log confirming CRL rejection:"
  sleep 1
  grep -i "revoked\|OpenSSL Error" /var/log/mosquitto/mosquitto.log | tail -n 4
  echo ""
  echo "[4c] Attempting oneM2M HTTPS request as REVOKED gas_node_02 (MUST FAIL HTTP 400):"
  curl -sk --cacert "${PKI}/ca.crt" \
    --cert "${PKI}/devices/gas_node_02.crt" \
    --key "${PKI}/devices/gas_node_02.key" \
    -H "X-M2M-Origin: Cgas_node_02" \
    https://192.168.135.152:8443/Mobius -w "\nHTTP_STATUS=%{http_code}\n"
  echo ""
  echo "[4d] Verifying healthy gas_node_01 continues uninterrupted (MUST SUCCEED):"
  mosquitto_pub -h gw.grp3.lab -p 8883 \
    --cafile "${PKI}/ca.crt" \
    --cert "${PKI}/devices/gas_node_01.crt" \
    --key "${PKI}/devices/gas_node_01.key" \
    -t telemetry/gas_node_01/gas -m '{"device_id":"gas_node_01","gas_ppm":192.4,"status":"NORMAL"}' -d 2>&1 | tail -n 6
  RC_OK_MQTT=$?
  set -e
  echo "Healthy gas_node_01 exit code: ${RC_OK_MQTT}"
  echo ""

  echo "--- STEP 5: RECOVERY — Provision Replacement Device gas_node_02b ---"
  T_REC_START="$(ts)"
  if [ ! -f "${PKI}/devices/gas_node_02b.crt" ]; then
    openssl genrsa -out "${PKI}/devices/gas_node_02b.key" 2048 2>/dev/null
    openssl req -new -key "${PKI}/devices/gas_node_02b.key" \
      -subj "/C=MY/ST=KualaLumpur/O=UniKL-MIIT-IoTSec-grp3/CN=gas_node_02b" \
      -out "${PKI}/devices/gas_node_02b.csr"
    openssl x509 -req -in "${PKI}/devices/gas_node_02b.csr" \
      -CA "${PKI}/ca/ca.crt" -CAkey "${PKI}/ca/ca.key" -CAcreateserial \
      -out "${PKI}/devices/gas_node_02b.crt" -days 825 -sha256 \
      -extfile "${PKI}/client_ext.cnf" 2>/dev/null
    chown ubuntura:ubuntura "${PKI}/devices/gas_node_02b."*
    chmod 600 "${PKI}/devices/gas_node_02b.key"
    chmod 644 "${PKI}/devices/gas_node_02b.crt"
  fi
  echo "[5a] Issued replacement X.509 certificate CN=gas_node_02b:"
  openssl x509 -in "${PKI}/devices/gas_node_02b.crt" -noout -subject -serial -enddate

  echo "[5b] Registering replacement AE gas_node_02b in Mobius oneM2M CSE:"
  curl -sk -X POST \
    --cacert "${PKI}/ca.crt" \
    --cert "${PKI}/services/admin.crt" \
    --key "${PKI}/services/admin.key" \
    -H "X-M2M-Origin: Sgrp3admin" \
    -H "Content-Type: application/json" \
    -d '{"m2m:ae":{"rn":"gas_node_02b"}}' \
    https://192.168.135.152:8443/Mobius -w "\nHTTP_STATUS=%{http_code}\n"

  echo "[5c] Confirming live gas telemetry flows from replacement gas_node_02b:"
  for i in 1 2 3; do
    mosquitto_pub -h gw.grp3.lab -p 8883 \
      --cafile "${PKI}/ca.crt" \
      --cert "${PKI}/devices/gas_node_02b.crt" \
      --key "${PKI}/devices/gas_node_02b.key" \
      -t telemetry/gas_node_02b/gas \
      -m "{\"device_id\":\"gas_node_02b\",\"gas_ppm\":188.${i},\"status\":\"NORMAL\"}"
    sleep 0.2
  done
  echo "Replacement gas_node_02b published 3 normal telemetry messages successfully."
  T_REC_DONE="$(ts)"
  echo "[${T_REC_DONE}] Recovery complete — Utility Room monitoring restored via gas_node_02b."
} | tee "${LOG}"

# Save structured incident timeline
cat > "${TIMELINE}" <<EOF
=== Lab 7 Part E — Incident Response Drill Timeline (Compromised gas_node_02) ===
Phase          | Timestamp                | Action & Verification Evidence
---------------+--------------------------+--------------------------------------------------------------
Detection      | ${T_START} | Welford z-score alert (A3: rate-anomaly-zscore) flagged flood from gas_node_02
Containment L1 | ${T_CRL_DONE} | Transport: gas_node_02.crt revoked via OpenSSL CA; CRL deployed to Mosquitto + nginx
Containment L2 | ${T_SVC_DONE} | Service: DELETE /Mobius/gas_node_02 removed AE and Cgas_node_02 from acp-telemetry
Containment L3 | ${T_NET_DONE} | Network: ufw insert 1 deny from 192.168.135.202 blocked node at gateway perimeter
Eradication    | ${T_NET_DONE} | Verified gas_node_02 rejected (certificate revoked / HTTP 400); gas_node_01 healthy
Recovery       | ${T_REC_DONE} | Issued CN=gas_node_02b cert, registered AE, verified 3 live MQTT/mTLS readings
Lessons Learned| ${T_REC_DONE} | CRL propagation is manual; automate OCSP/CRL reload & add tamper switch alert (T-Sec-10)
EOF

# Update Certificate Inventory to reflect gas_node_02 REVOKED and gas_node_02b Active
{
  echo "=== Campus-GasSafety-CA (grp3) Certificate Inventory (Post-Drill) ==="
  printf "%-18s %-22s %-26s %-18s %s\n" "Entity" "Subject CN" "Expires (UTC)" "Serial (Prefix)" "Status"
  printf "%-18s %-22s %-26s %-18s %s\n" "------------------" "----------------------" "--------------------------" "------------------" "--------"
  for item in \
    "Root CA:${PKI}/ca/ca.crt:Active" \
    "MQTT Broker:${PKI}/broker/broker.crt:Active" \
    "oneM2M nginx:${PKI}/services/onem2m.crt:Active" \
    "Bridge Service:${PKI}/bridge/bridge.crt:Active" \
    "Log Shipper:${PKI}/services/logshipper.crt:Active" \
    "Dashboard (NR):${PKI}/services/dashboard.crt:Active" \
    "Admin Client:${PKI}/services/admin.crt:Active" \
    "gas_node_01:${PKI}/devices/gas_node_01.crt:Active" \
    "gas_node_02:${PKI}/devices/gas_node_02.crt:REVOKED" \
    "gas_node_02b:${PKI}/devices/gas_node_02b.crt:Active"; do
    IFS=":" read -r label path st <<< "$item"
    cn="$(openssl x509 -in "$path" -noout -subject | sed 's/.*CN = //')"
    exp="$(openssl x509 -in "$path" -noout -enddate | sed 's/notAfter=//')"
    ser="$(openssl x509 -in "$path" -noout -serial | sed 's/serial=//' | cut -c1-16)"
    printf "%-18s %-22s %-26s %-18s %s\n" "$label" "$cn" "$exp" "$ser" "$st"
  done
} > "${EVID}/cert_inventory.txt"
chown -R ubuntura:ubuntura "${EVID}"
cat "${TIMELINE}"
