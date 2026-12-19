#!/usr/bin/env bash
# 用法: bash find-alert-source.sh <repo-root> <needle>
# 作用: 在 repo 及其所有 git worktree 副本里，找命中 <needle> 的监控日志与通知日志。
#       用于通知/告警溯源：主仓 grep 0 命中时，命中通常在别的 worktree 副本里。
# 例:   bash find-alert-source.sh <repo-root> ses_e1ea24976
set -u
ROOT="${1:?用法: find-alert-source.sh <repo-root> <needle>}"
NEEDLE="${2:?需要 needle，例如 ses_xxx 或 疑似卡死}"

for d in $(git -C "$ROOT" worktree list --porcelain | awk '/^worktree /{print $2}'); do
  hits=""
  if [ -d "$d/.tmp" ]; then
    hits="$(ls -la "$d/.tmp" 2>/dev/null | grep -i "$NEEDLE")"
  fi
  notify="$(grep -n "$NEEDLE" "$d/scripts/.notify.log" 2>/dev/null | tail -3)"
  if [ -n "$hits" ] || [ -n "$notify" ]; then
    echo "=== $d"
    [ -n "$hits" ] && printf '%s\n' "$hits"
    [ -n "$notify" ] && printf '[notify.log] %s\n' "$notify"
  fi
done

echo "--- 扫描完毕（无输出 = 所有副本都没命中，说明 needle 不对或日志已被清理）"
