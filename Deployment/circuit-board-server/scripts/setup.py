"""Generate per-machine secrets and files. Run as the deployment user."""
import ipaddress
import os
from pathlib import Path
import secrets
import subprocess
import sys


def setup(folder, host):
    host = str(ipaddress.IPv4Address(host))
    base = Path.home() / "Circuit-Board"
    server = base / "Server"
    cert = server / "certs"
    cert.mkdir(mode=0o700)
    for name in ("faces", "rules", "model_settings", "recordings", "review_rules"):
        (server / "data" / name).mkdir(exist_ok=True, mode=0o700)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:3072", "-nodes", "-days", "365",
                    "-keyout", str(cert / "server.key"), "-out", str(cert / "server.crt"),
                    "-subj", "/CN=" + host, "-addext", f"subjectAltName=IP:{host},IP:127.0.0.1,DNS:localhost",
                    "-addext", "basicConstraints=critical,CA:FALSE",
                    "-addext", "extendedKeyUsage=serverAuth"], check=True, stderr=subprocess.DEVNULL)
    key = folder / "exam.key"
    password = secrets.token_hex(32)
    config = dict(SERVER_HOST="0.0.0.0", SERVER_PORT=7001, SERVER_HTTPS_PORT=7443,
                  SERVER_SSL_CERT="certs/server.crt", SERVER_SSL_KEY="certs/server.key",
                  DB_HOST="127.0.0.1", DB_PORT=3306, DB_NAME="multivideo", DB_USER="admin",
                  # Let Connector/Python negotiate the plugin declared by the MySQL account.
                  DB_PASSWORD=password, DB_AUTH_PLUGIN="",
                  STUDENT_WEB_SECRET_KEY=secrets.token_hex(32), TEACHER_WEB_SECRET_KEY=secrets.token_hex(32),
                  FACE_LIBRARY_DIR=server / "data/faces", LOCAL_CLIENT_BASE="http://127.0.0.1:6001",
                  EXAM_SCORE_KEY=key.read_text().strip() if key.exists() else secrets.token_hex(32))
    with (server / "config.env").open("x") as out:
        out.writelines(f"{k}={v}\n" for k, v in config.items())
    unit = (folder / "circuit-board.service").read_text()
    unit = unit.replace("@HOME@", str(base.parent)).replace("@USER@", os.environ["USER"])
    (folder / "generated.service").write_text(unit)
    return password


if __name__ == "__main__":
    os.umask(0o077)
    password = setup(Path(__file__).resolve().parent, sys.argv[1])
    sql = ("CREATE DATABASE multivideo CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;\n"
           f"CREATE USER 'admin'@'localhost' IDENTIFIED WITH caching_sha2_password BY '{password}';\n"
           "GRANT SELECT, INSERT, UPDATE, DELETE ON multivideo.* TO 'admin'@'localhost';\n")
    proc = subprocess.run(["sudo", "mysql", "--no-defaults", "--protocol=SOCKET"],
                          input=sql, text=True, stderr=subprocess.PIPE)
    if proc.returncode:
        sys.exit("创建数据库或应用账号失败，请检查本机 MySQL 权限、账号冲突及密码策略。")
