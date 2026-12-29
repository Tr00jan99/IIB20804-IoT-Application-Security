#!/usr/bin/env bash
# Lab 7 Part A (Steps 4 & 6) - Secure Node-RED adminAuth & Install InfluxDB/Tail Palette Nodes
set -euo pipefail

LAB7=/home/ubuntura/Documents/IoT/Lab7
cd "$LAB7/stack"

# Source admin password from .env (reuse GRAFANA_PASSWORD or dedicated NODERED_PASSWORD)
set -a
source "$LAB7/stack/.env"
set +a

if [ -z "${NODERED_PASSWORD:-}" ]; then
  NODERED_PASSWORD="GasSecNodeRed!$(openssl rand -hex 6)"
  echo "NODERED_PASSWORD=${NODERED_PASSWORD}" >> "$LAB7/stack/.env"
fi

echo "[1/3] Installing node-red-contrib-influxdb and node-red-node-tail inside grp3-nodered..."
docker exec grp3-nodered bash -c "cd /data && npm install --no-audit --no-fund node-red-contrib-influxdb node-red-node-tail"

echo "[2/3] Generating bcrypt password hash and enabling adminAuth in /data/settings.js..."
HASH="$(docker exec grp3-nodered node -e "const b=require('bcryptjs'); console.log(b.hashSync(process.argv[1], 8));" "$NODERED_PASSWORD")"

docker exec -e NR_HASH="$HASH" grp3-nodered node -e '
const fs = require("fs");
const p = "/data/settings.js";
let s = fs.readFileSync(p, "utf8");
const hash = process.env.NR_HASH;
if (!s.includes("username: \"secadmin\"")) {
  const authBlock = `
    adminAuth: {
        type: "credentials",
        users: [{
            username: "secadmin",
            password: "${hash}",
            permissions: "*"
        }]
    },`;
  s = s.replace(/module\.exports\s*=\s*\{/, "module.exports = {" + authBlock);
  fs.writeFileSync(p, s, "utf8");
  console.log("adminAuth injected into /data/settings.js");
} else {
  console.log("adminAuth already configured");
}
'

echo "[3/3] Restarting grp3-nodered and verifying authentication enforcement..."
docker restart grp3-nodered
for i in $(seq 1 20); do
  code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:1880/flows || true)"
  if [ "$code" = "401" ]; then
    echo "Verified: unauthenticated GET /flows returns HTTP 401 Unauthorized (adminAuth active)"
    break
  fi
  sleep 1
done
