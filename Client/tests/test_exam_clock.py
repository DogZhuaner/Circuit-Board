import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from itsdangerous import BadData, SignatureExpired, URLSafeSerializer, URLSafeTimedSerializer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from script.exam_clock import ExamClock


class ExamClockTests(unittest.TestCase):
    key = "isolated-test-key"
    base = "http://example.test:7001"
    now = 2_000_000_000

    def synchronize(self, *, stale_nonce=False, signing_key=None):
        def reply(url, json, **kwargs):
            self.assertEqual(url, self.base + "/api/exam/clock")
            data = {"nonce": "old" if stale_nonce else json["nonce"], "unix_ms": self.now * 1000}
            proof = URLSafeSerializer(signing_key or self.key, salt="gateway-clock-v1").dumps(data)
            return Mock(status_code=200, json=lambda: {"proof": proof})
        with patch("script.exam_clock.requests.post", side_effect=reply):
            return ExamClock.synchronize(self.base, self.key)

    def test_fast_and_slow_students_verify_and_return_receipts(self):
        server = URLSafeTimedSerializer(self.key, salt="wiring-exam-rule-v1")
        receipts = URLSafeTimedSerializer(self.key, salt="wiring-rule-installed-v1")
        with patch.object(time, "time", return_value=self.now):
            ticket = server.dumps("sample")
        for skew in (-3600, 3600):
            with self.subTest(skew=skew), patch.object(time, "time", return_value=self.now + skew):
                clock = self.synchronize()
                self.assertEqual(clock.serializer("wiring-exam-rule-v1").loads(ticket, max_age=180), "sample")
                receipt = clock.serializer("wiring-rule-installed-v1").dumps("receipt")
            with patch.object(time, "time", return_value=self.now):
                self.assertEqual(receipts.loads(receipt, max_age=180), "receipt")

    def test_expiry_and_signature_still_enforced(self):
        server = URLSafeTimedSerializer(self.key, salt="wiring-exam-rule-v1")
        with patch.object(time, "time", return_value=self.now - 181):
            expired = server.dumps("sample")
        verifier = self.synchronize().serializer("wiring-exam-rule-v1")
        with self.assertRaises(SignatureExpired):
            verifier.loads(expired, max_age=180)
        with self.assertRaises(BadData):
            verifier.loads("invalid", max_age=180)

    def test_replayed_and_untrusted_time_rejected(self):
        for arguments in ({"stale_nonce": True}, {"signing_key": "wrong-test-key"}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                self.synchronize(**arguments)
