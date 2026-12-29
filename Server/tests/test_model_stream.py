"""Streaming boundaries: partial text must never count as a complete answer."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.model_client import ModelClient, ProviderError
from tools.model_stream import stream_response


class ModelStreamTests(unittest.TestCase):
    payload = {"model": "demo", "messages": [{"role": "user", "content": "自锁"}]}

    def response(self, lines):
        response = Mock(status_code=200, headers={"Content-Type": "text/event-stream"})
        response.iter_lines.return_value = iter(lines)
        return response

    @patch("tools.model_client.requests.post")
    def test_protocols_emit_only_visible_text(self, post):
        cases = {
            "openai": [
                {"choices": [{"delta": {"reasoning_content": "hidden"}}]},
                {"choices": [{"delta": {"content": "讲解"}}]},
                {"choices": [{"delta": {"content": "。"}, "finish_reason": "stop"}]},
            ],
            "ollama": [
                {"message": {"thinking": "hidden"}, "done": False},
                {"message": {"content": "讲解"}, "done": False},
                {"message": {"content": "。"}, "done": True},
            ],
            "anthropic": [
                {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "hidden"}},
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "讲解"}},
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "。"}},
                {"type": "message_stop"},
            ],
            "gemini": [
                {"candidates": [{"content": {"parts": [{"thought": True, "text": "hidden"}, {"text": "讲解"}]}}]},
                {"candidates": [{"content": {"parts": [{"text": "。"}]}, "finishReason": "STOP"}]},
            ],
        }
        for kind, events in cases.items():
            with self.subTest(kind=kind):
                prefix = b"" if kind == "ollama" else b"data: "
                lines = [prefix + json.dumps(event, ensure_ascii=False).encode() for event in events]
                post.return_value = self.response(lines)
                stream = ModelClient("http://model.test", protocol=kind).stream(self.payload)
                self.assertEqual(next(stream), "讲解")
                post.return_value.close.assert_not_called()
                self.assertEqual(list(stream), ["。"])
                post.return_value.close.assert_called_once()
                self.assertTrue(post.call_args.kwargs["stream"])
                if kind == "gemini":
                    self.assertTrue(post.call_args.args[0].endswith(":streamGenerateContent?alt=sse"))
                else:
                    self.assertTrue(post.call_args.kwargs["json"]["stream"])

    @patch("tools.model_client.requests.post")
    def test_interrupted_stream_has_no_success_marker(self, post):
        first = b'data: {"choices":[{"delta":{"content":"part"}}]}'
        for tail in [[], [b'data: {"error":{}}'], [b'data: invalid'],
                     [b'data: {"choices":[{"finish_reason":"length"}]}']]:
            with self.subTest(tail=tail), Flask(__name__).app_context():
                post.return_value = self.response([first, *tail])
                response = stream_response(ModelClient("http://model.test").stream(self.payload))
                events = [json.loads(line) for line in response.response]
                self.assertEqual(events[0], {"delta": "part"})
                self.assertIn("error", events[-1])
                self.assertFalse(any(event.get("done") for event in events))
                post.return_value.close.assert_called_once()

    @patch("tools.model_client.requests.post")
    def test_disconnect_closes_provider(self, post):
        post.return_value = self.response([b'data: {"choices":[{"delta":{"content":"part"}}]}'])
        with Flask(__name__).app_context():
            response = stream_response(ModelClient("http://model.test").stream(self.payload))
            next(response.response)
            response.close()
            post.return_value.close.assert_called_once()

    @patch("tools.model_client.requests.post")
    def test_empty_response_is_an_error(self, post):
        post.return_value = self.response([b"data: [DONE]"])
        with self.assertRaises(ProviderError):
            list(ModelClient("http://model.test").stream(self.payload))
