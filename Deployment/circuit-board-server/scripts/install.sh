#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
stage=$PWD
base=$HOME/Circuit-Board
trap 'echo "新装中断，检查上方进度与现有目录、数据库、服务。不要直接重跑或删除数据。" >&2' ERR
bash audit.sh new
python3 database.py before
sudo -v
mkdir -m 700 "$base"
mkdir "$base"/{logs,backups}
echo '1/4 安装 Ubuntu 依赖'
sudo apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends mysql-server python3-venv openssl
sudo systemctl enable --now mysql
sql=(sudo mysql --no-defaults --protocol=SOCKET -BN)
conflicts=$("${sql[@]}" -e "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='multivideo' UNION ALL SELECT COUNT(*) FROM mysql.user WHERE user='admin'")
[[ $conflicts == $'0\n0' ]] || { echo '数据库或 admin 账号已存在，未导入'; exit 1; }
[[ $("${sql[@]}" -e 'SELECT @@bind_address') == 127.0.0.1 ]] || { echo '请先核对 MySQL 监听地址'; exit 1; }
echo '2/4 安装独立 Python 环境'
mv Server "$base/"
cp check.py "$base/check-startup.py"
install -m 700 manage.sh "$base/manage.sh"
python3 -m venv "$base/.venv"
py="$base/.venv/bin/python"
"$py" -m pip install --disable-pip-version-check -r "$base/Server/requirements.txt" > "$base/logs/install.log"
"$py" -m pip check
echo '3/4 创建本机应用账号、证书和数据库，校验导入'
python3 setup.py "$1"
if ! sudo mysql --no-defaults --protocol=SOCKET --binary-mode multivideo < multivideo.sql 2>"$base/logs/import.log"; then
    echo '导入失败，检查私有日志 ~/Circuit-Board/logs/import.log。'
    exit 1
fi
python3 database.py after
gzip -c multivideo.sql > "$base/backups/multivideo-initial.sql.gz"
gzip -t "$base/backups/multivideo-initial.sql.gz"
echo '4/4 校验启动配置并启用系统服务'
(cd "$base/Server" && "$py" -B -c 'import app')
sudo install -o root -g root -m 644 "$stage/generated.service" /etc/systemd/system/circuit-board.service
sudo systemctl daemon-reload
sudo systemctl enable --now circuit-board
if [[ $2 == desktop ]]; then python3 desktop.py; fi
python3 check.py
