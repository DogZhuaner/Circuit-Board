"""Health checks for systemd, the desktop shortcuts and post-install verification."""
import http.client
import json
from pathlib import Path
import ssl
import subprocess
import sys
import time
from urllib.parse import quote


def health(host, port, context=None):
    cls = http.client.HTTPSConnection if context else http.client.HTTPConnection
    connection = cls(host, port, timeout=5, **({"context": context} if context else {}))
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        if response.status != 200 or json.load(response).get("success") is not True:
            raise RuntimeError(f"{port} 健康检查失败，HTTP {response.status}")
    finally:
        connection.close()


def teacher_socket(host, port, context=None):
    def request(method, path, data=None):
        client = (http.client.HTTPSConnection(host, port, timeout=6, context=context) if context
                  else http.client.HTTPConnection(host, port, timeout=6))
        try:
            client.request(method, path, data, {"Content-Type": "text/plain;charset=UTF-8"})
            response = client.getresponse()
            if response.status != 200:
                raise RuntimeError(f"{port} 教师 Socket.IO 路径异常，HTTP {response.status}")
            return response.read().decode()
        finally:
            client.close()

    path = "/teacher/socket.io/?EIO=4&transport=polling"
    opened = request("GET", path)
    if not opened.startswith("0"):
        raise RuntimeError(f"{port} Engine.IO 握手失败")
    session = json.loads(opened[1:])
    channel = path + "&sid=" + quote(session["sid"], safe="")
    try:
        request("POST", channel, "40")
        if '"connection_established"' not in request("GET", channel):
            raise RuntimeError(f"{port} 未收到教师端连接事件")
    finally:
        request("POST", channel, "41\x1e1")


def both(host, cert, sockets=True):
    context = ssl.create_default_context(cafile=str(cert))
    health(host, 7001)
    health(host, 7443, context)
    if sockets:
        teacher_socket(host, 7001)
        teacher_socket(host, 7443, context)
        print("HTTP 和 HTTPS 教师端 Socket.IO 实时轮询握手均已通过。")


if __name__ == "__main__":
    base = Path.home() / "Circuit-Board"
    startup = "--startup" in sys.argv
    deadline = time.monotonic() + (40 if startup else 0)
    while True:
        try:
            both("127.0.0.1", base / "Server/certs/server.crt", sockets=not startup)
            break
        except (OSError, ValueError, RuntimeError, http.client.HTTPException) as error:
            if time.monotonic() >= deadline:
                sys.exit(f"健康检查失败 {error}")
            time.sleep(1)
    print("HTTP 7001 和 HTTPS 7443 均已通过数据库健康检查。")
    if not startup:
        for action in ("is-active", "is-enabled"):
            for unit in ("mysql", "circuit-board"):
                subprocess.run(["systemctl", action, "--quiet", unit], check=True)
        print("MySQL 和 Server 均在运行并已启用开机自启。")
