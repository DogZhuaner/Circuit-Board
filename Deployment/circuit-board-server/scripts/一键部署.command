#!/bin/bash
set -e
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
if [[ ! -f "$repo/Server/app.py" ]]; then
    read -r -p "Circuit-Board 仓库绝对路径 " repo
fi
read -r -p "Ubuntu SSH 目标 USER@HOST " target
read -r -p "1 只读检查（默认）  2 验收  3 新装空库  4 新装并迁移本机数据及规则 " mode
args=()
case "$mode" in
    1|'') ;;
    2) args=(--verify) ;;
    3) args=(--apply --database empty) ;;
    4) args=(--apply --database copy --rules) ;;
    *) exit 2 ;;
esac
if [[ $mode == 3 || $mode == 4 ]]; then
    read -r -p "已有考试签名密钥文件路径，直接回车生成新密钥 " key
    if [[ -n $key ]]; then args+=(--exam-key "$key"); fi
fi
exec python3 -B "$here/deploy.py" --repo "$repo" "${args[@]}" "$target"
