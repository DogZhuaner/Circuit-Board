"""Collect the shared offline player for a Windows gateway build."""
import sys
from pathlib import Path
from shutil import copy2, copytree


def stage(server, dest):
    for folder in ("templates/wiring_panel", "static/review-3d"):
        copytree(server / folder, dest / folder, dirs_exist_ok=True)
    for filename in ("templates/review.html", "static/js/wiring-review.js",
                     "static/js/vue.global.js", "static/css/bootstrap.min.css"):
        target = dest / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        copy2(server / filename, target)
    copy2(server / "teacher_webui/static/js/rule-wire-layout.js", dest / "static/js")


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
