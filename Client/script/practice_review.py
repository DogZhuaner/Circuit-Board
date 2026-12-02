"""Local practice archives and the gateway's offline review window."""
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, render_template, request, send_file, url_for
from jinja2 import ChoiceLoader, FileSystemLoader


def student_key(meta):
    identity = str(meta.get("student_no") or "").strip()
    return hashlib.sha256(("id:" + identity if identity else "name:" + display_name(meta)).encode()).hexdigest()


def display_name(meta):
    return str(meta.get("student_name") or meta.get("student_no") or "未登记姓名")


def safe_component(value):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value)).strip(" .")[:48] or "未命名"


def practice(row):
    meta = row["metadata"]
    return row["status"] in ("completed", "interrupted") and not meta.get("test_id") and not meta.get("test_name")


def local_time(row):
    return datetime.fromisoformat(row["started_at"]).astimezone()


def rule_title(meta):
    return str(meta.get("rule_filename") or "未记录规则").removesuffix(".json")


def archive_path(root, row):
    meta = row["metadata"]
    folder = f'{safe_component(display_name(meta))}（{safe_component(meta.get("student_no") or "无学号")}）-{student_key(meta)[:12]}'
    filename = f'{local_time(row):%Y-%m-%d_%H-%M-%S} {safe_component(rule_title(meta))} {row["id"]}.json'
    return root / folder / filename


def archive_practice(store, row):
    if not practice(row):
        return
    path = archive_path(store.practice_root, row)
    if path.is_file():
        return
    record = store.read(row["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
            temp = Path(out.name)
            json.dump(record, out, ensure_ascii=False, separators=(",", ":"))
        os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def archive_finished(store, recording_id):
    with store.connection() as db:
        row = db.execute("SELECT id, metadata, started_at, status FROM recordings WHERE id=?", (recording_id,)).fetchone()
    if row:
        archive_practice(store, dict(dict(row), metadata=json.loads(row["metadata"])))


def practice_rows(store):
    offset = 0
    while True:
        rows = store.list_recordings(200, offset)
        for row in rows:
            if practice(row):
                archive_practice(store, row)
                yield row
        if len(rows) < 200:
            return
        offset += len(rows)


def make_review_app(get_store):
    app_root = Path(__file__).resolve().parents[1]
    assets = app_root / "review_assets"
    if not assets.is_dir():
        assets = app_root.parent / "Server"
    app = Flask("practice_review", static_folder=str(assets / "static"), static_url_path="/static")
    app.jinja_loader = ChoiceLoader([FileSystemLoader(Path(__file__).parent), FileSystemLoader(assets / "templates")])

    if assets.name == "Server":
        @app.get("/static/js/rule-wire-layout.js")
        def wire_layout():
            return send_file(assets / "teacher_webui/static/js/rule-wire-layout.js")

    @app.before_request
    def local_only():
        if request.remote_addr not in ("127.0.0.1", "::1") or request.host.split(":")[0] != "127.0.0.1":
            abort(403)

    @app.after_request
    def private(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.get("/")
    def students():
        groups = {}
        for row in practice_rows(get_store()):
            meta = row["metadata"]
            key = student_key(meta)
            group = groups.setdefault(key, dict(name=display_name(meta), number=meta.get("student_no", ""), count=0, key=key))
            group["count"] += 1
        return render_template("practice_library.html", groups=groups.values(), student=None)

    @app.get("/students/<key>")
    def history(key):
        rows = [row for row in practice_rows(get_store()) if student_key(row["metadata"]) == key]
        if not rows:
            abort(404)
        for row in rows:
            row.update(time=local_time(row).strftime("%Y-%m-%d %H:%M:%S"), title=rule_title(row["metadata"]))
        return render_template("practice_library.html", rows=rows, student=display_name(rows[0]["metadata"]))

    @app.get("/play/<recording_id>")
    def play(recording_id):
        store = get_store()
        try:
            record = store.read(recording_id)
        except KeyError:
            abort(404)
        if not practice(record):
            abort(404)
        meta = record["metadata"]
        raw = meta.get("rule_snapshot")
        if isinstance(raw, dict):
            raw = raw.get("data") if isinstance(raw.get("data"), list) else raw.get("items")
        rules = None
        if isinstance(raw, list):
            rules = []
            for rule in raw:
                nodes = rule.get("nodes") if isinstance(rule, dict) else None
                if isinstance(nodes, list):
                    rules.extend(dict(nodes=[str(a).strip(), str(b).strip()], score=rule.get("score", 0))
                                 for a, b in zip(nodes, nodes[1:]))
        return render_template("review.html", practice_mode=True, name=rule_title(meta), record=record,
                               review_rules=rules, scores_url=url_for("history", key=student_key(meta)))

    return app
