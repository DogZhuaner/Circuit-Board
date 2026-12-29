"""Read the local multivideo source and verify the imported database on Ubuntu."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys

TABLES = """class_student exam_class exam_recording exam_result exam_result_summary
exam_test register reviews score session_records student teacher teaching_class test
users wiring_history wiring_records""".split()
TRIGGERS = ["exam_keep_rules_update", "exam_require_rules_insert"]
TRIGGER_SQL = ("SELECT trigger_name,definer FROM information_schema.triggers "
               "WHERE trigger_schema=DATABASE() AND event_object_table='exam_test'")
OFFSET_SQL = "SELECT TIMESTAMPDIFF(MINUTE, UTC_TIMESTAMP(), NOW())"


def check_triggers(rows):
    require(sorted(rows) == [name + "\troot@localhost" for name in TRIGGERS],
            "需有两条考试触发器且定义者为 root@localhost，请核对来源和权限")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def safe_file(root, relative):
    path = root / relative
    require(path.is_file() and path.resolve() == path, f"缺文件或路径含软链接 {relative}")
    return path


class Source:
    def __init__(self, socket, user):
        require(Path(socket).is_socket(), "本机 MySQL socket 不可用，请启动数据库或指定 --socket")
        self.args = ["--no-defaults", "--protocol=SOCKET", "--socket=" + socket,
                     "--user=" + user, "--default-character-set=utf8mb4"]

    def query(self, sql):
        cmd = ["mysql", *self.args, "-BN", "multivideo", "-e", sql]
        return subprocess.check_output(cmd, text=True).splitlines()

    def export(self, directory, source, copy_data):
        names = self.query("SELECT table_name FROM information_schema.tables "
                           "WHERE table_schema=DATABASE() AND engine='InnoDB'")
        require(sorted(names) == sorted(TABLES), "源库表清单与项目不符")
        check_triggers(self.query(TRIGGER_SQL))
        offset = int(self.query(OFFSET_SQL)[0])
        print(f"源 MySQL 相对 UTC 偏移 {offset:+d} 分钟")
        counts = {t: 0 for t in TABLES}
        if copy_data:
            counts = {t: int(self.query(f"SELECT COUNT(*) FROM `{t}`")[0]) for t in TABLES}
        cmd = ["mysqldump", *self.args, "--single-transaction", "--no-tablespaces",
               "--skip-add-drop-table", "--set-gtid-purged=OFF", "--hex-blob", "--triggers"]
        if not copy_data:
            cmd.append("--no-data")
        dump = directory / "multivideo.sql"
        with dump.open("xb") as f:
            # Legacy student/teacher FKs reference the non-unique users.user_no index.
            f.write(b"/*!80400 SET SESSION restrict_fk_on_non_standard_key=OFF */;\n")
            f.flush()
            subprocess.run([*cmd, "multivideo", *TABLES], stdout=f, check=True)
        dump.chmod(0o600)
        tables, triggers = [], []
        with dump.open("rb") as f:
            for line in f:
                if line.startswith(b"CREATE TABLE `"):
                    tables.append(line.split(b"`")[1].decode())
                if line.startswith(b"/*!50003 CREATE*/") and b" TRIGGER " in line:
                    require(b"DEFINER=`root`@`localhost`" in line, "转储触发器定义者异常")
                    triggers.append(line.split(b" TRIGGER ")[1].split()[0].strip(b"`").decode())
        require(sorted(tables) == sorted(TABLES), "转储缺少表定义")
        require(sorted(triggers) == TRIGGERS, "转储缺少预期触发器")
        recordings = []
        if copy_data:
            for line in self.query("SELECT result_id,sha256 FROM exam_recording ORDER BY result_id"):
                number, sha = line.split("\t")
                require(number.isdigit() and re.fullmatch("[0-9a-f]{64}", sha), "归档索引异常")
                rel = f"data/recordings/{sha[:2]}/{sha}.json"
                require(digest(safe_file(source, rel)) == sha, f"接线归档校验失败，成绩编号 {number}")
                recordings.append(rel)
                review = f"data/review_rules/result-{number}.json"
                if (source / review).exists():
                    f = safe_file(source, review)
                    require(json.loads(f.read_text())["archive_sha256"] == sha, "回顾规则与归档不符")
                    recordings.append(review)
        meta = {"counts": counts, "sha256": digest(dump), "offset": offset if copy_data else None,
                "files": {rel: digest(source / rel) for rel in recordings}}
        (directory / "manifest.json").write_text(json.dumps(meta), encoding="utf-8")
        print(f"已生成本机快照，{len(counts)} 表，{sum(counts.values())} 行，关联文件 {len(recordings)} 个")
        return recordings


def verify(folder, before, cmd=None):
    meta = json.loads((folder / "manifest.json").read_text())
    require(digest(folder / "multivideo.sql") == meta["sha256"], "转储文件校验失败")
    offset = meta["offset"]
    if before:
        local = datetime.now().astimezone().utcoffset().total_seconds() // 60
        require(offset is None or local == offset, "源库与目标系统时区偏移不同，迁移前请核对考试时间")
        return
    cmd = cmd or ["sudo", "mysql", "--no-defaults", "--protocol=SOCKET", "-BN", "multivideo"]
    def query(sql):
        return subprocess.check_output([*cmd, "-e", sql], text=True).splitlines()
    actual = int(query(OFFSET_SQL)[0])
    print(f"目标 MySQL 相对 UTC 偏移 {actual:+d} 分钟")
    require(offset is None or actual == offset, "源库与目标库时区偏移不同")
    require(sorted(query("SHOW TABLES")) == sorted(TABLES), "目标库表清单不一致")
    for table in TABLES:
        require(int(query(f"SELECT COUNT(*) FROM `{table}`")[0]) == meta["counts"][table],
                f"目标库行数不一致 {table}")
    check_triggers(query(TRIGGER_SQL))
    root = Path.home() / "Circuit-Board/Server"
    for rel, expected in meta["files"].items():
        require(digest(safe_file(root, rel)) == expected, "迁移文件校验失败")
    for sha in query("SELECT sha256 FROM exam_recording"):
        path = Path.home() / "Circuit-Board/Server" / f"data/recordings/{sha[:2]}/{sha}.json"
        require(digest(path) == sha, "目标归档校验失败")
    print("目标库表名、各表行数、触发器及接线归档校验通过")


if __name__ == "__main__":
    verify(Path(__file__).resolve().parent, sys.argv[1] == "before")
