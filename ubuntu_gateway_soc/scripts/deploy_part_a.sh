#!/usr/bin/env bash
# Lab 7 Part A - Deploy Monitoring Stack, oneM2M nginx mTLS Proxy, ACLs & UFW
set -euo pipefail

LAB7=/home/ubuntura/Documents/IoT/Lab7

echo "[1/7] Stopping legacy host node-red on port 1880 (if running)..."
pkill -f "node-red" 2>/dev/null || true
sleep 1

echo "[2/7] Generating strong secrets in stack/.env (chmod 600, gitignored)..."
if [ ! -f "$LAB7/stack/.env" ]; then
  INFLUX_PW="GasSecInflux!$(openssl rand -hex 6)"
  INFLUX_TOK="$(openssl rand -hex 32)"
  GRAFANA_PW="GasSecGrafana!$(openssl rand -hex 6)"
  cat > "$LAB7/stack/.env" <<EOF
INFLUX_PASSWORD=${INFLUX_PW}
INFLUX_TOKEN=${INFLUX_TOK}
GRAFANA_PASSWORD=${GRAFANA_PW}
EOF
  chown ubuntura:ubuntura "$LAB7/stack/.env"
  chmod 600 "$LAB7/stack/.env"
fi

echo "[3/7] Deploying local oneM2M Mobius-compatible IN-CSE (127.0.0.1:7579)..."
mkdir -p /opt/onem2m
cp "$LAB7/configs/onem2m/mobius_cse.py" /opt/onem2m/mobius_cse.py
chmod 755 /opt/onem2m/mobius_cse.py
chown -R ubuntura:ubuntura /opt/onem2m
cp "$LAB7/configs/onem2m/mobius-cse.service" /etc/systemd/system/mobius-cse.service
systemctl daemon-reload
systemctl enable --now mobius-cse.service

echo "[4/7] Deploying nginx mTLS reverse proxy for oneM2M (port 8443)..."
mkdir -p /etc/nginx/certs
cp "$LAB7/pki/ca.crt" /etc/nginx/certs/ca.crt
cp "$LAB7/pki/services/onem2m.crt" /etc/nginx/certs/onem2m.crt
cp "$LAB7/pki/services/onem2m.key" /etc/nginx/certs/onem2m.key
cp "$LAB7/pki/crl.pem" /etc/nginx/certs/crl.pem
chmod 644 /etc/nginx/certs/ca.crt /etc/nginx/certs/onem2m.crt /etc/nginx/certs/crl.pem
chmod 600 /etc/nginx/certs/onem2m.key
rm -f /etc/nginx/sites-enabled/default
cp "$LAB7/configs/nginx/onem2m.conf" /etc/nginx/sites-available/onem2m.conf
ln -sf /etc/nginx/sites-available/onem2m.conf /etc/nginx/sites-enabled/onem2m.conf
nginx -t
systemctl enable --now nginx
systemctl reload nginx

echo "[5/7] Setting POSIX ACLs on /var/log/nginx/onem2m.json for Node-RED UID 1000..."
touch /var/log/nginx/onem2m.json
chown www-data:adm /var/log/nginx/onem2m.json
chmod 640 /var/log/nginx/onem2m.json
setfacl -m u:1000:rx /var/log/nginx
setfacl -m u:1000:r /var/log/nginx/onem2m.json

echo "[6/7] Applying UFW admin-subnet restrictions (ports 1880, 3000, 8443)..."
ufw allow from 192.168.135.0/24 to any port 1880 proto tcp comment "Admin Node-RED (Lab 7)"
ufw allow from 192.168.135.0/24 to any port 3000 proto tcp comment "Admin Grafana (Lab 7)"
ufw allow from 192.168.135.0/24 to any port 8443 proto tcp comment "oneM2M mTLS nginx (Lab 7)"
ufw reload

echo "[7/7] Starting Docker monitoring stack (InfluxDB 2.7, Node-RED 4.0, Grafana 11.2.0)..."
cd "$LAB7/stack"
docker compose up -d
docker compose ps
df -h /
