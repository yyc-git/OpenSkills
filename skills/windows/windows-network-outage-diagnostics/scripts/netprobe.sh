#!/bin/bash
# 本机断网四路采样器 —— 用于「一会儿能上一会儿不能」类间歇故障取证
# 用法: bash netprobe.sh <输出文件> [时长秒=240] [代理端口=7890] [代理主机=127.0.0.1]
# 输出每行: 时间 | CN_proxy=code/time | FO_proxy=code/time | CN_direct=code/time | port=UP|DOWN
# 判读: port=DOWN => 代理内核已退出; 仅 FO_proxy 失败 => 节点/规则问题; CN_direct 也失败 => 底层网络断

OUT="${1:?用法: netprobe.sh <输出文件> [时长秒] [端口] [主机]}"
DURATION="${2:-240}"
PORT="${3:-7890}"
HOST="${4:-127.0.0.1}"
END=$((SECONDS + DURATION))

: > "$OUT"
while [ $SECONDS -lt $END ]; do
  TS=$(date '+%H:%M:%S')
  CN=$(curl -s -o /dev/null -w "%{http_code}/%{time_total}" -m 6 -x "http://$HOST:$PORT" https://www.baidu.com 2>/dev/null)
  FO=$(curl -s -o /dev/null -w "%{http_code}/%{time_total}" -m 8 -x "http://$HOST:$PORT" https://www.gstatic.com/generate_204 2>/dev/null)
  DI=$(curl -s -o /dev/null -w "%{http_code}/%{time_total}" -m 6 --noproxy '*' https://www.baidu.com 2>/dev/null)
  if (echo > /dev/tcp/$HOST/$PORT) >/dev/null 2>&1; then PORT_STATE=UP; else PORT_STATE=DOWN; fi
  echo "$TS | CN_proxy=${CN:-ERR} | FO_proxy=${FO:-ERR} | CN_direct=${DI:-ERR} | port=$PORT_STATE" >> "$OUT"
  sleep 2
done
echo "DONE" >> "$OUT"
