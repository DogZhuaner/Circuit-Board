import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import app
from db import MySQLConnector
from tools import config
from tools.connector import MySQLConnector as TeachingConnector


class DatabaseSettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.path = Path(tmp) / 'config.env.db-host'
        self.enterContext(patch.object(config, 'DB_HOST_FILE', self.path))
        self.enterContext(patch.dict(config.DB_CONFIG, host='127.0.0.1'))
        self.client = app.test_client()

    def test_read_save_and_reopen_without_mysql(self):
        with patch('mysql.connector.connect', side_effect=AssertionError('settings contacted MySQL')):
            self.assertEqual(self.client.get('/').status_code, 200)
            self.assertEqual(self.client.get('/api/settings/database').json['host'], '127.0.0.1')
            result = self.client.put('/api/settings/database', json={'host': ' 2001:db8::1 '})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(app.test_client().get('/api/settings/database').json['host'], '2001:db8::1')
            for connector in (MySQLConnector, TeachingConnector):
                self.assertEqual(connector().config['host'], '2001:db8::1')
            self.assertEqual(self.client.put('/api/settings/database', json={'host': 'not-an-ip'}).status_code, 400)
            self.assertEqual(self.path.read_text().strip(), '2001:db8::1')

    def test_only_local_or_authorized_remote_can_save(self):
        path = '/api/settings/database'
        payload = {'host': '127.0.0.2'}
        self.assertEqual(self.client.put(path, json=payload, headers={'Origin': 'https://other.example'}).status_code, 403)
        remote = {'REMOTE_ADDR': '192.0.2.11'}
        with patch('app.DB_SETTINGS_KEY', 'test-key'):
            self.assertEqual(self.client.put(path, json=payload, environ_overrides=remote).status_code, 403)
            self.assertFalse(self.path.exists())
            result = self.client.put(path, json={**payload, 'key': 'test-key'}, environ_overrides=remote)
            self.assertEqual(result.status_code, 200)


if __name__ == '__main__':
    unittest.main()
