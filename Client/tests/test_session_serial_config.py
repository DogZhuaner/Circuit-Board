import json
import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import local_gateway as gateway


class SessionSerialTests(unittest.TestCase):
    def test_both_start_routes_read_latest_saved_settings(self):
        with ExitStack() as stack:
            path = Path(stack.enter_context(tempfile.TemporaryDirectory())) / 'config.json'
            stack.enter_context(patch.object(gateway, 'CONFIG_PATH', path))
            stack.enter_context(patch.dict(os.environ, STM_PORT='COM1', STM_BAUD='9600'))
            for name in ('update_active_rule_path', 'update_runtime_context', 'synchronize_exam_clock'):
                stack.enter_context(patch.object(gateway, name))
            stack.enter_context(patch.object(gateway, 'local_rule_selection', return_value={'filename':'rule.json'}))
            stack.enter_context(patch.object(gateway, 'unpack_exam_rule', return_value={'filename':'rule.json','close_submission':True}))
            stack.enter_context(patch.object(gateway, 'matches_exam', return_value=True))
            start = stack.enter_context(patch.object(gateway.STM32Tool, 'start_detection_mode', autospec=True, return_value=False))
            for endpoint, port, baud in [('/api/yolo/start','COM3',38400),('/api/exam/start','COM8',115200)]:
                path.write_text(json.dumps(dict(stm_port=port, stm_baud=baud, stm_timeout=6)), encoding='utf-8-sig')
                response = gateway.app.test_client().post(endpoint, json=dict(port='COM2', baudrate=19200, exit_token='a'*32))
                self.assertEqual(response.status_code, 500)
                tool = start.call_args.args[0]
                self.assertEqual((tool.port, tool.baudrate, tool.timeout), (port, baud, 6))
                self.assertIn(port, response.json['message'])
