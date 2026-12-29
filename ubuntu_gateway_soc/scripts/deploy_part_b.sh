#!/usr/bin/env bash
# Lab 7 Part B - Configure Mosquitto Full Logging + ACLs & Deploy logshipper.service
set -euo pipefail

LAB7=/home/ubuntura/Documents/IoT/Lab7

echo "[1/4] Updating Mosquitto config (log_type all) and RBAC ACLs..."
cp "$LAB7/configs/mosquitto/10-tls-acl.conf" /etc/mosquitto/conf.d/10-tls-acl.conf
cp "$LAB7/configs/mosquitto/aclfile" /etc/mosquitto/aclfile
chown root:mosquitto /etc/mosquitto/aclfile
chmod 640 /etc/mosquitto/aclfile
mkdir -p /var/log/mosquitto
touch /var/log/mosquitto/mosquitto.log
chown mosquitto:mosquitto /var/log/mosquitto/mosquitto.log
chmod 640 /var/log/mosquitto/mosquitto.log
systemctl restart mosquitto
systemctl is-active mosquitto

echo "[2/4] Ensuring /var/log/fail2ban.log exists and is readable by adm..."
touch /var/log/fail2ban.log
chgrp adm /var/log/fail2ban.log || true
chmod 640 /var/log/fail2ban.log || true

echo "[3/4] Provisioning dedicated logshipper user and /opt/logshipper..."
if ! id -u logshipper >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin --groups adm,systemd-journal,mosquitto logshipper
else
  usermod -aG adm,systemd-journal,mosquitto logshipper
fi

mkdir -p /opt/logshipper
cp "$LAB7/configs/logshipper/logshipper.py" /opt/logshipper/logshipper.py
cp "$LAB7/pki/ca.crt" /opt/logshipper/ca.crt
cp "$LAB7/pki/services/logshipper.crt" /opt/logshipper/logshipper.crt
cp "$LAB7/pki/services/logshipper.key" /opt/logshipper/logshipper.key
chown -R logshipper:logshipper /opt/logshipper
chmod 750 /opt/logshipper/logshipper.py
chmod 644 /opt/logshipper/ca.crt /opt/logshipper/logshipper.crt
chmod 600 /opt/logshipper/logshipper.key

echo "[4/4] Installing and starting hardened logshipper.service..."
cp "$LAB7/configs/logshipper/logshipper.service" /etc/systemd/system/logshipper.service
systemctl daemon-reload
systemctl enable --now logshipper.service
sleep 2
systemctl status logshipper.service --no-pager
