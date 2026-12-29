#!/usr/bin/env python3
"""macOS / Linux controller for a single Windows OpenSSH student workstation."""

import argparse
import base64
import csv
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess as sp
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
SOURCES = json.loads((ASSETS / "sources.json").read_text())
with (ASSETS / "test.csv").open(encoding="utf-8-sig") as stream:
    LOCK = list(csv.reader(stream))[1:]
DEFAULT_KIT = Path.home() / "Documents" / "CircuitBoard-部署包"


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for block in iter(lambda: f.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def key(name):
    return re.sub("[-_.]+", "-", name).lower()


def inspect(state):
    """Build a non-destructive plan, preserving extra packages."""
    steps = [k for k, value in state["checks"].items() if not value]
    conflicts = []
    if state["missingPaths"]:
        steps.append("path")
    if not all(state[x] for x in ("admin", "interactive", "win64")):
        conflicts.append("需要已登录 Windows 桌面的同一管理员用户及 x64 系统")
    if not any(re.fullmatch(r".+,\s*\d+\.\d+\s*", g or "") for g in state["gpu"]):
        conflicts.append("未识别可供 nvidia-smi 使用的 GPU，请先检查 NVIDIA 驱动")
    for component, flag in [
        ("client", "clientFolder"),
        ("mvs", "mvsPartial"),
        ("project", "ideActive"),
    ]:
        if component in steps and state[flag]:
            conflicts.append(component + " 已存在但检查未通过，或 PyCharm 正在使用配置")
    if state["scriptHash"] and state["scriptHash"].lower() != digest(
        ASSETS / "augment.py"
    ):
        conflicts.append("项目 augment.py 已有改动，保留现场")
    if state["existingTest"] and not (state["test"]["python"] or "").startswith(
        "3.12."
    ):
        conflicts.append("已有 test 环境未使用 Python 3.12，保留现场")
    packages = {key(p["name"]): p["version"] for p in state["test"]["packages"]}
    if any(
        x in packages
        for x in (
            "opencv-python",
            "opencv-contrib-python",
            "opencv-contrib-python-headless",
            "ultralytics",
        )
    ):
        conflicts.append("已有其他 OpenCV 或 Ultralytics 发行包，禁止并装覆盖")
    missing = []
    for name, version, _, source, _build in LOCK:
        if source != "pypi":
            continue
        got = packages.get(key(name))
        if got is None:
            missing.append(name)
        elif got != version:
            conflicts.append(f"{name} 已有 {got}，基线 {version}，不自动换版本")
    if missing:
        steps.append("packages")
    return steps, conflicts


def prepare(kit, steps, fetch):
    files = []
    for name, src in SOURCES.items():
        if name in steps and not src["url"] and not (kit / src["file"]).is_file():
            raise FileNotFoundError(f"缺少本机介质 {kit / src['file']}")
    for name, src in SOURCES.items():
        if name not in steps:
            continue
        path = kit / src["file"]
        if not path.exists() and src["url"] and fetch:
            kit.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(".download")
            print("从厂商下载", path.name, flush=True)
            sp.run(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "--proto-redir",
                    "=https",
                    "-fL",
                    "--retry",
                    "2",
                    "--connect-timeout",
                    "25",
                    "--max-time",
                    "3600",
                    "--output",
                    str(part),
                    src["url"],
                ],
                check=True,
            )
            if src["sha256"] and digest(part) != src["sha256"]:
                raise ValueError(f"下载文件校验失败 {part}")
            part.replace(path)
        if not path.is_file():
            raise FileNotFoundError(f"缺少安装包 {path}")
        if src["sha256"] and digest(path) != src["sha256"]:
            raise ValueError(f"与核准安装包不一致，停止 {path}")
        if name == "client":
            with zipfile.ZipFile(path) as z:
                cfg = next(
                    n
                    for n in z.namelist()
                    if n.replace(chr(92), "/") == "defaults/local_gateway_config.json"
                )
                print(
                    "学生端默认服务器",
                    json.loads(z.read(cfg).decode("utf-8-sig"))["server_base"],
                )
        files.append(path)
    return files


def inventory(state, parent):
    # Write only local reports. Keep previous snapshots.
    name = re.sub("[^A-Za-z0-9_.-]", "_", state["hostName"])
    dest = parent / (
        name + "-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    )
    dest.mkdir(parents=True, exist_ok=False)
    pips = {key(p["name"]): p for p in state["test"]["packages"]}
    native = {key(p["name"]): p for p in state["test"]["native"]}
    rows = []
    for tag in sorted(pips.keys() | native.keys()):
        p = pips.get(tag, native.get(tag))
        c = native.get(tag, {})
        rows.append(
            [
                p["name"],
                p["version"],
                "Python 包" if tag in pips else "环境组件",
                "conda" if c else "pip",
                c.get("build", ""),
            ]
        )
    for file, names in [
        ("test-Python库名.txt", [pips[k]["name"] for k in sorted(pips)]),
        ("test-全部包名.txt", [r[0] for r in rows]),
    ]:
        (dest / file).write_text("".join(n + "\n" for n in names), encoding="utf-8")
    with (dest / "test-完整版本清单.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as out:
        csv.writer(out).writerows([["包名", "版本", "类型", "来源", "构建标识"]] + rows)
    (dest / "audit.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Python 包 {len(pips)}，全部 {len(rows)}，报告 {dest}")


class Remote:
    def __init__(self, target, port, socket):
        self.target = target
        self.options = [
            "-o",
            f"Port={port}",
            "-o",
            f"ControlPath={socket}",
            "-o",
            "ConnectTimeout=10",
            "-o",
            "ServerAliveInterval=10",
            "-o",
            "ServerAliveCountMax=3",
            "-o",
            "StrictHostKeyChecking=ask",
            "-o",
            "NumberOfPasswordPrompts=1",
        ]
        self.ssh = ["ssh", *self.options, "-o", "BatchMode=yes", target]

    def connect(self):
        sp.run(["ssh", *self.options, "-M", "-N", "-f", self.target], check=True)

    def close(self):
        sp.run(["ssh", *self.options, "-O", "exit", self.target], stderr=sp.DEVNULL)

    def ps(self, code, timeout=80):
        cmd = (
            "powershell.exe -NoLogo -NoProfile -NonInteractive -Command "
            '"& ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString('
            '[Convert]::FromBase64String([Console]::In.ReadToEnd()))))"'
        )
        src = (
            "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8\n"
            + code
        )
        task = sp.run(
            [*self.ssh, cmd],
            input=base64.b64encode(src.encode()),
            stdout=sp.PIPE,
            timeout=timeout,
            check=True,
        )
        return task.stdout.decode("utf-8-sig").strip()

    def audit(self):
        state = json.loads(
            self.ps(
                "\n".join(
                    (HERE / f).read_text(encoding="utf-8")
                    for f in ["common.ps1", "audit.ps1"]
                )
            )
        )
        print(
            "目标",
            state["hostName"],
            state["userName"],
            state["profile"],
            "GPU",
            state["gpu"],
            "可用 GB",
            state["freeGB"],
            "服务器",
            state["server"],
        )
        return state

    def put(self, paths, token):
        sp.run(
            [
                "scp",
                *self.options,
                "-o",
                "BatchMode=yes",
                *map(str, paths),
                self.target + ":CBDeploy-" + token + "/",
            ],
            check=True,
            timeout=5400,
        )


def identity(state):
    return (state["hostName"], state["userName"], state["profile"])


def stage(remote, state, steps, kit, verify):
    if any(x in steps for x in ("cuda", "packages")) and state["freeGB"] < 30:
        raise RuntimeError("安装空间不足，建议 C 盘预留 30 GB")
    sources = prepare(kit, steps, True)
    token = secrets.token_hex(10)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        for name in (
            "common.ps1",
            "install.ps1",
            "verify.cmd",
            "verify.py",
            "project.py",
            "labelimg_fix.py",
        ):
            data = (HERE / name).read_text(encoding="utf-8")
            (path / name).write_bytes(
                data.replace("\n", "\r\n").encode(
                    "utf-8-sig" if name.endswith(".ps1") else "utf-8"
                )
            )
        shutil.copyfile(ASSETS / "augment.py", path / "augment.py")
        shutil.copyfile(ASSETS / "conda-win64.txt", path / "conda-win64.txt")
        pins = [n + "==" + v for n, v, _, source, _ in LOCK if source == "pypi"]
        (path / "requirements.txt").write_text("\n".join(pins) + "\n")
        sources += sorted(path.iterdir())
        plan = dict(
            steps=steps,
            hostName=state["hostName"],
            userName=state["userName"],
            verifyOnly=verify,
            hashes={p.name: digest(p) for p in sources},
        )
        config = path / "plan.json"
        config.write_text(json.dumps(plan), encoding="utf-8")
        fresh = remote.audit()
        if identity(fresh) != identity(state) or inspect(fresh) != inspect(state):
            raise RuntimeError("目标身份或待执行计划发生变化，请重新检查")
        remote.ps(
            """
if((Get-Location).Path -ne $env:USERPROFILE){throw 'Unexpected SSH working directory'}
if(Get-ScheduledTask -TaskName 'CBDeploy-*' -ErrorAction SilentlyContinue){throw 'Inspect previous CBDeploy task first'}
New-Item -ItemType Directory -Path "$env:USERPROFILE\\CBDeploy-TOKEN"|Out-Null
""".replace("TOKEN", token)
        )
        print("任务标识", token, "，断线后可用 --resume", token, flush=True)
        try:
            remote.put([*sources, config], token)
        except Exception:
            print(
                "传输未完成，尚未启动安装。仅检查本次 CBDeploy-" + token + " 目录。",
                file=sys.stderr,
            )
            raise
        remote.ps(
            r"""
$name='CBDeploy-TOKEN'
$dir=Join-Path $env:USERPROFILE $name
if((Get-FileHash "$dir\plan.json").Hash -ne 'PLANHASH'){throw 'Damaged manifest'}
$plan=Get-Content "$dir\plan.json" -Raw -Encoding UTF8|ConvertFrom-Json
foreach($file in 'install.ps1','common.ps1'){
 if((Get-FileHash "$dir\$file").Hash -ne $plan.hashes.$file){throw 'Damaged script'}
}
$who=[Security.Principal.WindowsIdentity]::GetCurrent().Name
$p=New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Highest
$a=New-ScheduledTaskAction -Execute "$env:windir\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument ('-WindowStyle Hidden -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "'+$dir+'\install.ps1"') -WorkingDirectory $dir
Register-ScheduledTask -TaskName $name -Action $a -Principal $p|Out-Null
Start-ScheduledTask $name
""".replace("TOKEN", token).replace("PLANHASH", digest(config))
        )
    return token


def monitor(remote, token, expected):
    if not re.fullmatch("[a-f0-9]{20}", token):
        raise ValueError("任务标识不正确")
    context = r"""
$name='CBDeploy-TOKEN'
$dir=Join-Path $env:USERPROFILE $name
if((Get-Item -LiteralPath $dir).Attributes -band 1024){throw 'Unexpected reparse point'}
$task=Get-ScheduledTask -TaskName $name
if($task.Actions.WorkingDirectory -ne $dir){throw 'Unknown task'}
""".replace("TOKEN", token)
    poll = (
        context
        + r"""
$msg=@()
if(Test-Path "$dir\progress.txt"){$msg=@(Get-Content "$dir\progress.txt" -Encoding UTF8)}
$status='BUSY'
if($task.State -ne 'Running'){
 $status=if(Test-Path "$dir\status.txt"){Get-Content "$dir\status.txt"}else{'IDLE'}
}
[pscustomobject]@{status=$status;msg=$msg}|ConvertTo-Json -Compress
"""
    )
    offset = 0
    start = time.monotonic()
    retries = 0
    while time.monotonic() - start < 10800:
        try:
            result = json.loads(remote.ps(poll))
        except (sp.CalledProcessError, sp.TimeoutExpired) as exc:
            if getattr(exc, "returncode", 255) != 255 or retries >= 2:
                raise
            retries += 1
            print("连接中断，等网卡恢复后只查询同一任务。", flush=True)
            time.sleep(15)
            remote.close()
            remote.connect()
            if identity(remote.audit()) != expected:
                raise RuntimeError("重连后的目标身份不一致")
            continue
        for line in result["msg"][offset:]:
            print(line, flush=True)
        offset = len(result["msg"])
        if result["status"] in ("OK", "FAILED"):
            remote.ps(
                context
                + r"""
if($task.State -eq 'Running'){throw 'Task still running'}
Unregister-ScheduledTask -TaskName $name -Confirm:$false
Remove-Item -LiteralPath $dir -Recurse -Force
"""
            )
            return result["status"] == "OK"
        if result["status"] == "IDLE" and time.monotonic() - start > 45:
            raise RuntimeError("任务未能启动或被中断，请检查 " + token)
        time.sleep(6)
    raise RuntimeError(
        "超过三小时，保留任务状态。使用 --resume " + token + " 检查，勿重复启动"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", nargs="?", help="user@hostname or user@IPv4")
    p.add_argument("--port", type=int, default=22)
    p.add_argument("--expect", help="Expected Windows computer name")
    p.add_argument("--kit", type=Path, default=DEFAULT_KIT)
    p.add_argument("--reports", type=Path, default=DEFAULT_KIT / "reports")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--apply", action="store_true", help="Install missing components and validate"
    )
    mode.add_argument(
        "--verify",
        action="store_true",
        help="Temporary desktop and GPU tests, no installation",
    )
    mode.add_argument(
        "--resume", metavar="TOKEN", help="Poll a previously launched installation"
    )
    mode.add_argument(
        "--prepare", action="store_true", help="Cache installers on this Mac only"
    )
    mode.add_argument(
        "--local", action="store_true", help="Check private assets locally"
    )
    args = p.parse_args()
    if args.prepare or args.local:
        files = prepare(
            args.kit,
            SOURCES if args.prepare else ["client", "serial", "mvs"],
            args.prepare,
        )
        print("本机安装介质", len(files), "份，目录", args.kit)
        return 0
    if (
        not args.target
        or not re.fullmatch(
            r"[a-zA-Z0-9_][\w.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*", args.target
        )
        or not 0 < args.port < 65536
    ):
        p.error("需要单个 SSH 用户名和地址，例如 user@192.0.2.10")
    with tempfile.TemporaryDirectory(prefix="cb-", dir="/tmp") as tmp:
        remote = Remote(args.target, args.port, tmp + "/sock")
        remote.connect()
        try:
            state = remote.audit()
            if args.expect and args.expect.casefold() != state["hostName"].casefold():
                raise RuntimeError("目标计算机名不匹配")
            steps, blocks = inspect(state)
            print("待补齐", steps, "需处理", blocks, flush=True)
            if not (args.apply or args.verify or args.resume):
                inventory(state, args.reports)
                return 0
            if not args.resume:
                if args.apply and not steps and not blocks:
                    print("已符合基线，跳过安装。需要运行功能测试时使用 --verify。")
                    inventory(state, args.reports)
                    return 0
                if blocks or (args.verify and any(s != "inputs" for s in steps)):
                    raise RuntimeError("本次检查未通过，未执行安装")
                token = stage(
                    remote, state, [] if args.verify else steps, args.kit, args.verify
                )
            else:
                token = args.resume
            ok = monitor(remote, token, identity(state))
            after = remote.audit()
            inventory(after, args.reports)
            left, issues = inspect(after)
            if args.verify:
                left = [name for name in left if name != "inputs"]
            if not ok or left or issues:
                raise RuntimeError(f"未通过全部验收，待处理 {left} {issues}")
            print("部署验收通过。模拟训练只验证工作流，硬件实测另计。")
        finally:
            remote.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, sp.SubprocessError) as exc:
        sys.exit(str(exc))
