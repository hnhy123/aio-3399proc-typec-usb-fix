#!/usr/bin/env bash
# Install the patched Type-C DTB onto an AIO-3399ProC running Armbian.
# Usage: ./install_dtb.sh <board-ip> <root-password>
# Re-run after a kernel upgrade (the new dtb directory overwrites this file).
set -euo pipefail

IP="${1:?usage: $0 <board-ip> <root-password>}"
PASS="${2:?usage: $0 <board-ip> <root-password>}"
DTB="$(cd "$(dirname "$0")" && pwd)/rk3399pro-firefly-aioc-vbus.dtb"
DST="/boot/dtb/rockchip/rk3399pro-firefly-aioc.dtb"

command -v sshpass >/dev/null || { echo "need sshpass"; exit 1; }
[ -f "$DTB" ] || { echo "missing $DTB (run: python3 -I make_vbus_dtb.py)"; exit 1; }

echo ">> local DTB"
md5sum "$DTB"

SSH_OPTS=(-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null)

echo ">> uploading"
sshpass -p "$PASS" scp "${SSH_OPTS[@]}" "$DTB" "root@$IP:/root/rk3399pro-firefly-aioc-vbus.dtb"

echo ">> installing (original kept as *.orig-<date>)"
sshpass -p "$PASS" ssh "${SSH_OPTS[@]}" "root@$IP" "
cp -an $DST $DST.orig-\$(date +%Y%m%d) 2>/dev/null || true
cp /root/rk3399pro-firefly-aioc-vbus.dtb $DST && sync && md5sum $DST"

echo ">> done. reboot to apply:"
echo "   sshpass -p '****' ssh root@$IP reboot"
