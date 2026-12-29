#!/bin/zsh
set -eu
cd "$(dirname "$0")"
runner="$PWD/deploy.py"
if [[ ! -f "$runner" ]]; then
    runner="$HOME/.codex/skills/circuit-board-student/scripts/deploy.py"
fi
if [[ ! -f "$runner" ]]; then
    echo "找不到部署脚本，请先将 circuit-board-student 安装到 ~/.codex/skills。"
    exit 1
fi
echo "将为一台 Windows 学生机补齐实训软件、驱动和 test 环境。安装网卡驱动可能短暂断网。"
echo "默认学生端服务器为 http://39.106.181.48:7001。输入 user@IP 后回车开始，留空退出。"
read -r target
[[ -n "$target" ]] || exit 0
exec /usr/bin/python3 -B "$runner" "$target" --apply
