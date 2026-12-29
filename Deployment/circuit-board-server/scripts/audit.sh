#!/bin/bash
set -eu
. /etc/os-release
echo "系统 $PRETTY_NAME / $(uname -m)  主机 $(hostname)  用户 $(id -un)"
echo "登录地址 ${SSH_CONNECTION:-本机}"
date '+系统时间 %F %T %Z %z'
df -h "$HOME" /var
python3 --version
ip -4 -o addr show scope global
for service in mysql circuit-board; do
    systemctl show "$service" -p Id -p User -p UnitFileState -p ActiveState -p LoadState || true
done
ss -lnt | awk 'NR==1 || $4 ~ /:(7001|7443|3306|33060)$/'
if [[ -e "$HOME/Circuit-Board" ]]; then echo "已有项目目录"; fi
if [[ -e "$HOME/Circuit-Board/Server/config.env.db-host" ]]; then echo "发现数据库地址覆盖文件"; fi
if [[ ${1:-} == new ]]; then
    [[ $ID == ubuntu && $VERSION_ID == 24.04 && $(uname -m) == x86_64 ]] || { echo '自动安装仅适配 Ubuntu 24.04 x86_64'; exit 1; }
    [[ $EUID -ne 0 && $USER == "$(id -un)" && $USER =~ ^[a-z_][a-z0-9_-]*$ && $HOME == "/home/$USER" ]] || { echo '需要标准主目录的普通 SSH 用户'; exit 1; }
    command -v sudo >/dev/null
    [[ ! -e "$HOME/Circuit-Board" && ! -L "$HOME/Circuit-Board" &&
       ! -e /etc/systemd/system/circuit-board.service &&
       $(systemctl show circuit-board.service -p LoadState --value) == not-found ]] || { echo '已有项目或服务，停止新装'; exit 1; }
    if ss -lntH | awk '$4 ~ /:(7001|7443)$/ {hit=1} END {exit !hit}'; then echo '服务端口已占用'; exit 1; fi
    if [[ -e /var/lib/mysql || -e /etc/mysql ||
          $(systemctl show mysql.service -p LoadState --value) != not-found ]] || ss -lntH | awk '$4 ~ /:(3306|33060)$/ {hit=1} END {exit !hit}'; then
        echo '检测到已有数据库环境，停止新装，请先核对数据库及备份。'
        exit 1
    fi
fi
