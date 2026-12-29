"""Newline-delimited events for the browser's streaming POST requests."""
import json
from collections.abc import Iterator
from contextlib import closing

from flask import Response, current_app, request

from tools.model_client import ProviderError


def wants_stream() -> bool:
    return request.accept_mimetypes.best == "application/x-ndjson"


def stream_response(chunks: Iterator, **metadata) -> Response:
    logger = current_app.logger

    def encode(event):
        return json.dumps(event, ensure_ascii=False) + "\n"

    def generate():
        try:
            with closing(chunks):
                for chunk in chunks:
                    yield encode({"delta": chunk} if isinstance(chunk, str) else chunk)
            yield encode({"done": True, **metadata})
        except ProviderError as exc:
            yield encode({"error": str(exc)})
        except Exception:
            logger.exception("模型生成失败")
            yield encode({"error": "生成失败，请重试。"})

    return Response(generate(), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
