#!/bin/sh
# 发布 RSI × kp-transport 汇报站点到局域网。
# 用法: ./serve.sh [端口] [绑定地址]   (默认 30001 0.0.0.0)
PORT="${1:-30001}"
BIND="${2:-0.0.0.0}"
case "$PORT" in
  ''|*[!0-9]*) echo "端口必须是 1..65535 的整数" >&2; exit 2;;
esac
[ "$PORT" -ge 1 ] && [ "$PORT" -le 65535 ] || { echo "端口 $PORT 超出 1..65535" >&2; exit 2; }
DIR="$(cd "$(dirname "$0")" && pwd)/out"
[ -f "$DIR/index.html" ] || python3 "$(dirname "$0")/build.py" >/dev/null 2>&1
echo "serving $DIR on http://$BIND:$PORT/"
exec python3 -m http.server "$PORT" --bind "$BIND" --directory "$DIR"
