#!/data/data/com.termux/files/usr/bin/sh
# Termux 中继桥启动器：把手机变成「现场局域网 ⇄ Tailscale」的桥
#
# 场景：白板 / 同事电脑 / 打印机宿主插 U 盘跑 START_RELAY.bat，
#       填入本手机的 WiFi 局域网 IP；手机再用 Tailscale 与个人电脑直通。
# 白板不需要装 Tailscale，手机也不需要 root。
#
# 首次准备：pkg install python && tailscale up
# 用法：sh start-relay-termux.sh [token]
set -eu
TOKEN="${1:-CHANGE_ME_INTERNAL_TOKEN}"
DIR="$(cd "$(dirname "$0")" && pwd)"
export HERMES_USB_BRIDGE_TOKEN="$TOKEN"
export HERMES_USB_BRIDGE_PORT="${HERMES_USB_BRIDGE_PORT:-18080}"
export HERMES_BRIDGE_LOGFILE="${HERMES_BRIDGE_LOGFILE:-$DIR/events.log}"

echo "=== Hermes USB Bridge Relay (Termux) ==="
echo "Token: $TOKEN"
echo "LAN IP : $(ip -4 -o addr show wlan0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 || echo '?')"
echo "Tailscale IP: $(tailscale ip -4 2>/dev/null || echo 'not connected')"
echo "Listening on 0.0.0.0:$HERMES_USB_BRIDGE_PORT"
echo "U盘端 START_RELAY.bat 填上面的 LAN IP；控制端 /exec 填 Tailscale IP"
echo "Keep Termux awake (wake-lock) while repairing."
echo "=========================================="
exec python3 "$DIR/../server/bridge_server.py"
