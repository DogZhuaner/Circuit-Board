"""Create per-user Ubuntu desktop entries without changing global associations."""
from pathlib import Path
import os
import shutil
import subprocess


def install(desktop, source):
    folder = desktop / "服务启动"
    folder.mkdir(mode=0o700)
    scripts = folder / "脚本"
    scripts.mkdir(mode=0o700)
    manager = Path.home() / "Circuit-Board/manage.sh"
    shutil.copyfile(source / "manage.sh", manager)
    manager.chmod(0o700)
    shutil.copyfile(source / "启动说明.txt", folder / "00 启动说明.txt")
    shortcuts = [("一键启动", "start", "media-playback-start"), ("检查服务", "status", "utilities-system-monitor"),
                 ("打开平台", "open", "web-browser"), ("查看日志", "logs", "utilities-terminal"),
                 ("重启 Server", "restart", "view-refresh")]
    bus = Path("/run/user") / str(os.getuid()) / "bus"
    env = dict(os.environ, XDG_RUNTIME_DIR=str(bus.parent), DBUS_SESSION_BUS_ADDRESS=f"unix:path={bus}")
    for i, (title, action, icon) in enumerate(shortcuts, 1):
        script = scripts / f"{title}.sh"
        script.write_text(f'#!/bin/bash\nexec "$HOME/Circuit-Board/manage.sh" {action}\n')
        script.chmod(0o700)
        entry = folder / f"{i:02} {title}.desktop"
        cmd = ("xdg-open http://127.0.0.1:7001/" if action == "open" else
               f"gnome-terminal -- {manager} {action} terminal")
        entry.write_text(f"[Desktop Entry]\nType=Application\nName={i:02} {title}\nIcon={icon}\nExec={cmd}\nTerminal=false\n")
        entry.chmod(0o700)
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate", entry], check=True)
        if bus.exists() and shutil.which("gio"):
            subprocess.run(["gio", "set", entry, "metadata::trusted", "true"], env=env, check=False)
    print(f"桌面工具已生成 {folder}")


if __name__ == "__main__":
    source = Path(__file__).resolve().parent
    path = Path.home()
    if shutil.which("xdg-user-dir"):
        path = Path(subprocess.check_output(["xdg-user-dir", "DESKTOP"], text=True).strip())
    if path.is_dir() and path.parent == Path.home() and not path.is_symlink() and not (path / "服务启动").exists():
        install(path, source)
    else:
        print("未检测到独立桌面或已有同名目录，保留现状。可使用 ~/Circuit-Board/manage.sh。")
