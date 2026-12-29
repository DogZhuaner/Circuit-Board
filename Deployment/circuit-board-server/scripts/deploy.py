#!/usr/bin/env python3
"""Local packaging, SSH audit, fresh installation and verification."""
import argparse
from contextlib import contextmanager
import ipaddress
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile

from check import both
from database import Source, require, safe_file

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"


def server_files(repo):
    server = repo / "Server"
    tracked = subprocess.check_output(["git", "-C", str(repo), "ls-files", "-z", "--", "Server"])
    allowed = {".py", ".js", ".css", ".html", ".json", ".png", ".glb", ".woff", ".woff2", ".LICENSE"}
    files = []
    for item in tracked.decode().strip("\0").split("\0"):
        if not item:
            continue
        rel = Path(item).relative_to("Server")
        if any(p.startswith(".") or p in {"data", "certs", "logs", "backups", "__pycache__"}
               for p in rel.parts) and str(rel) != "data/label.csv":
            continue
        if str(rel) in {"data/label.csv", "requirements.txt"} or rel.name == "SKILL.md" or rel.suffix in allowed:
            files.append(rel.as_posix())
    for f in ("app.py", "requirements.txt", "data/label.csv", "tools/config.py", "teacher_webui/app.py",
              "student_webui/app.py", "templates/login.html", "tests/test_teacher_socket.py"):
        require(f in files, f"Server 版本缺少 {f}")
    for f in files:
        safe_file(server, f)
    return files


def package(args, tmp):
    repo = args.repo.resolve()
    source = repo / "Server"
    files = server_files(repo)
    if args.database:
        files.extend(Source(args.socket, args.mysql_user).export(tmp, source, args.database == "copy"))
    if args.rules:
        for f in sorted((source / "data/rules").glob("*.json")):
            files.append(f.relative_to(source).as_posix())
        if (source / "data/rules/.practice-default").exists():
            files.append("data/rules/.practice-default")
    if args.exam_key:
        key = args.exam_key.read_text().strip()
        require(len(key) >= 16 and key.isprintable() and key == key.strip("'\""),
                "签名密钥应为至少 16 个可打印字符的单行文本")
        (tmp / "exam.key").write_text(key)
    out = tmp / "install.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        for f in sorted(set(files)):
            tar.add(safe_file(source, f), "Server/" + f, recursive=False)
        for f in ("install.sh", "audit.sh", "database.py", "check.py", "setup.py", "desktop.py"):
            tar.add(HERE / f, f)
        for f in ("circuit-board.service", "manage.sh", "启动说明.txt"):
            tar.add(ASSETS / f, f)
        for f in ("exam.key", "multivideo.sql", "manifest.json"):
            if (tmp / f).exists():
                tar.add(tmp / f, f)
    print(f"本机打包检查通过，Server 文件 {len(set(files))} 个，{out.stat().st_size:,} 字节", flush=True)
    return out


@contextmanager
def session(args, tmp):
    ssh = ["ssh", "-S", str(tmp / "ssh"), "-p", str(args.port), "-o", "ConnectTimeout=10",
           "-o", "StrictHostKeyChecking=ask", "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes"]
    subprocess.run([*ssh, "-MNf", "-o", "ControlPersist=15m", args.target], check=True)

    def remote(command, *, tty=False, **kwargs):
        return subprocess.run([*ssh, "-o", "BatchMode=yes", "-tt" if tty else "-T", args.target,
                               command], check=True, **kwargs)
    try:
        yield remote
    finally:
        subprocess.run([*ssh, "-O", "exit", args.target], check=False)


def verify(remote, address, tmp):
    code = (HERE / "check.py").read_text()
    remote("set -e; cd ~/Circuit-Board/Server; "
           "test \"$(systemctl show -p User --value circuit-board)\" = \"$(id -un)\"; "
           "test \"$(systemctl show -p User --value mysql)\" = mysql; "
           "python3 -B -c " + shlex.quote(code) + "; "
           "cd tests; ../../.venv/bin/python -B -m unittest -v test_teacher_socket.TeacherSocketTests.test_mounted_page_socket_handshake")
    cert = tmp / "server.crt"
    cert.write_bytes(remote("cat ~/Circuit-Board/Server/certs/server.crt", stdout=subprocess.PIPE).stdout)
    both(address, cert)
    print(f"管理机验证通过 http://{address}:7001/  https://{address}:7443/")


def parse(argv=None):
    p = argparse.ArgumentParser(description="Circuit-Board Ubuntu Server，默认只读审计")
    p.add_argument("target", nargs="?", help="USER@HOST")
    p.add_argument("--port", type=int, default=22)
    p.add_argument("--address", help="供学生机访问且配置在目标网卡上的 IPv4，默认 SSH 连接的服务端地址")
    p.add_argument("--repo", type=Path, default=Path.cwd(), help="Circuit-Board 仓库根目录")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--local", action="store_true", help="仅本机试打包，退出时清理")
    modes.add_argument("--verify", action="store_true", help="校验服务、证书及 Socket.IO")
    modes.add_argument("--apply", action="store_true", help="全新 Ubuntu 主机安装")
    p.add_argument("--database", choices=["empty", "copy"], help="从本机 MySQL 导出空结构或完整项目库")
    p.add_argument("--mysql-user", default="root", help="本机通过 socket 访问的 MySQL 用户")
    p.add_argument("--socket", default="/tmp/mysql.sock", help="管理机 MySQL Unix socket")
    p.add_argument("--rules", action="store_true", help="额外迁移本地规则库和默认练习选择")
    p.add_argument("--exam-key", type=Path, help="已有的考试签名密钥文件，省略则生成新密钥")
    p.add_argument("--no-desktop", action="store_true")
    a = p.parse_args(argv)
    if a.local:
        if a.target:
            p.error("--local 不需要远程目标")
    elif not re.fullmatch(r"[a-z_][a-z0-9_-]*@[A-Za-z0-9][A-Za-z0-9.-]*", a.target or ""):
        p.error("请指定 USER@HOST")
    if not 1 <= a.port <= 65535:
        p.error("无效的 SSH 端口")
    if a.apply and not a.database:
        p.error("--apply 需明确指定 --database empty 或 copy")
    if not (a.local or a.apply) and (a.database or a.exam_key or a.rules or a.no_desktop):
        p.error("检查模式不使用迁移参数")
    return a


def main():
    a = parse()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="cb-", dir="/tmp") as name:
        tmp = Path(name)
        if a.local:
            package(a, tmp)
            return
        with session(a, tmp) as remote:
            remote("bash -s --" + (" new" if a.apply else ""), input=(HERE / "audit.sh").read_bytes())
            if not (a.apply or a.verify):
                return
            host = a.address or remote("printf '%s' \"$SSH_CONNECTION\"", stdout=subprocess.PIPE,
                                       text=True).stdout.split()[2]
            address = str(ipaddress.IPv4Address(host))
            remote(f"ip -4 -o addr show scope global | grep -Fq 'inet {address}/'")
            if a.apply:
                bundle = package(a, tmp)
                stage = remote("umask 077; mktemp -d /tmp/cb-install.XXXXXXXXXX",
                               stdout=subprocess.PIPE, text=True).stdout.strip()
                require(re.fullmatch(r"/tmp/cb-install\.[a-zA-Z0-9]{10}", stage), "远程暂存目录异常")
                print("临时目录", stage, flush=True)
                try:
                    with bundle.open("rb") as stream:
                        remote(f"tar -xzf - -C {stage} --no-same-owner", stdin=stream)
                    desktop = "skip" if a.no_desktop else "desktop"
                    remote(f"bash {stage}/install.sh {address} {desktop}", tty=True)
                finally:
                    remote(f"python3 -c 'import shutil; shutil.rmtree(\"{stage}\")'")
            verify(remote, address, tmp)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"操作未完成：{error}")
