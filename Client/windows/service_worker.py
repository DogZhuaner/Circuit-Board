"""Entry point for the Windows service's isolated interpreter."""
import logging
import os
from pathlib import Path
import runpy
import sys
from logging.handlers import RotatingFileHandler


class LogStream:
    def __init__(self, level):
        self.level = level

    def write(self, message):
        if message.strip():
            logging.getLogger("gateway").log(self.level, "%s", message.rstrip())
        return len(message)

    def flush(self):
        pass

    def isatty(self):
        return False


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    home = Path((root / "client-home.txt").read_text(encoding="utf-8-sig").strip())
    state = Path(os.environ["ProgramData"]) / "CircuitBoardGateway"
    logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(
        state / "logs" / "gateway.log", maxBytes=2_000_000, backupCount=4, encoding="utf-8"
    )], format="%(asctime)s %(levelname)s %(message)s")
    sys.stdout, sys.stderr = LogStream(logging.INFO), LogStream(logging.ERROR)
    try:
        os.environ["CIRCUIT_CLIENT_HOME"] = str(home)
        os.environ["CLIENT_HOST"] = "127.0.0.1"
        os.environ["CLIENT_PORT"] = "6001"
        os.environ["YOLO_CONFIG_DIR"] = str(state / "vision")
        os.chdir(home)
        sys.path.insert(0, str(root / "app"))
        runpy.run_module("local_gateway", run_name="__main__")
    except BaseException:
        logging.exception("Gateway worker exited")
        raise
