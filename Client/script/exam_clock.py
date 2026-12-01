"""Obtain an authenticated business-server clock for one exam request."""
import secrets
import time

import requests
from itsdangerous import BadData, TimestampSigner, URLSafeSerializer, URLSafeTimedSerializer


class ServerTimestampSigner(TimestampSigner):
    def __init__(self, *args, server_clock, **kwargs):
        super().__init__(*args, **kwargs)
        self.server_clock = server_clock

    def get_timestamp(self):
        return self.server_clock()


class ExamClock:
    def __init__(self, key, unix_ms, received_at):
        self.key = key
        self.unix_ms = unix_ms
        self.received_at = received_at

    def timestamp(self):
        elapsed = time.monotonic() - self.received_at
        return int(self.unix_ms / 1000 + elapsed)

    def serializer(self, salt):
        return URLSafeTimedSerializer(self.key, salt=salt, signer=ServerTimestampSigner,
                                      signer_kwargs={"server_clock": self.timestamp})

    @classmethod
    def synchronize(cls, base, key):
        if not key:
            raise ValueError("本机网关尚未配置考试成绩签名密钥")
        nonce = secrets.token_hex(24)
        start = time.monotonic()
        try:
            response = requests.post(base.rstrip("/") + "/api/exam/clock", json={"nonce": nonce},
                                     timeout=(2, 3), allow_redirects=False)
            received = time.monotonic()
            if response.status_code == 404:
                raise ValueError("业务服务器缺少考试校时接口，请更新服务端")
            if response.status_code != 200:
                raise ValueError(f"业务服务器校时失败（HTTP {response.status_code}），请检查服务器地址并重试")
            if received - start > 5:
                raise ValueError("业务服务器校时响应过慢，请重试")
            try:
                token = response.json()["proof"]
                sample = URLSafeSerializer(key, salt="gateway-clock-v1").loads(token)
                if sample["nonce"] != nonce or type(sample["unix_ms"]) is not int or sample["unix_ms"] <= 0:
                    raise ValueError
            except (BadData, KeyError, TypeError, ValueError, AttributeError):
                raise ValueError("无法验证服务器校时响应，请检查服务器地址及双方考试签名密钥") from None
        except requests.RequestException:
            raise ValueError("无法连接业务服务器校时，请检查网络和网关中的服务器地址") from None
        # The sample predates reception. Keeping that lower bound also prevents
        # a signed installation receipt from being dated ahead of the server.
        return cls(key, sample["unix_ms"], received)
