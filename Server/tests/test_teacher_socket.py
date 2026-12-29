import json
import re
import sys
import unittest
from pathlib import Path

from werkzeug.test import Client
from werkzeug.wrappers import Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_unified_app
from teacher_webui.app import app as teacher_app, socketio


class TeacherSocketTests(unittest.TestCase):
    def setUp(self):
        self.teacher = teacher_app.test_client()
        with self.teacher.session_transaction() as session:
            session.update(teacher_id="42", teacher_name="Teacher")

    def test_standalone_path(self):
        page = self.teacher.get("/")
        self.assertIn('path: "/socket.io"', page.get_data(as_text=True))

    def test_mounted_page_socket_handshake(self):
        client = Client(create_unified_app(), Response)
        key = teacher_app.config["SESSION_COOKIE_NAME"]
        client.set_cookie(key, self.teacher.get_cookie(key).value)
        page = client.get("/teacher/").get_data(as_text=True)
        path = re.search(r'path:\s*"([^"]*/socket\.io)"', page)
        self.assertIsNotNone(path)
        self.assertEqual(path[1], "/teacher/socket.io")
        self.assertEqual(socketio.async_mode, "threading")

        endpoint = path[1] + "/?EIO=4&transport=polling"
        handshake = client.get(endpoint)
        self.assertEqual(handshake.status_code, 200)
        opened = json.loads(handshake.get_data(as_text=True)[1:])
        self.assertIn("websocket", opened["upgrades"])
        channel = endpoint + "&sid=" + opened["sid"]
        try:
            # Socket.IO CONNECT over Engine.IO polling, before the WebSocket upgrade.
            self.assertEqual(client.post(channel, data="40").status_code, 200)
            reply = client.get(channel).get_data(as_text=True)
            self.assertIn('"connection_established"', reply)
        finally:
            client.post(channel, data="41\x1e1")
