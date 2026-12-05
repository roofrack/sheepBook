#!/usr/bin/env bash

# Setup a hotspot for archlinux laptop to serve python flask app locally so I can connect with iphone.
# (ok to disable ufw if not connected to upstream internet)
# Reason might want this is to have the laptop closer to where you are reading
# tags with the Galligher HR4 as it reads the tag straight into the app.

# --- Configuration ---
IFACE="wlp1s0" # Run 'nmcli device' to verify your Wi-Fi interface name
SSID="ArchFlask"
PASS="password1234" # Must be at least 8 characters
# ---------------------

cleanup() {
  echo -e "\nStopping hotspot and re-enabling UFW..."
  nmcli device disconnect "$IFACE" >/dev/null 2>&1
  sudo ufw enable
  echo "Done. Firewall is active again."
}

# Run cleanup automatically when the script exits or receives Ctrl+C
trap cleanup EXIT

echo "Disabling UFW..."
sudo ufw disable

echo "Starting hotspot '$SSID' on $IFACE..."
nmcli device wifi hotspot ifname "$IFACE" ssid "$SSID" password "$PASS"

echo "----------------------------------------"
echo "Hotspot active! Connect iPhone to: $SSID"
echo "Flask URL: http://10.42.0.1:5000"
echo "Press [Enter] or [Ctrl+C] to stop and re-enable UFW."
echo "----------------------------------------"

read -r
