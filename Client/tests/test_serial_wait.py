import unittest
from unittest.mock import Mock, patch

from script.serial_tools import MATRIX_FRAME_SIZE, STM32Tool


class ReceiveTests(unittest.TestCase):
    def exchange(self, method, arrivals, baud=38400):
        tool = STM32Tool(baudrate=baud)
        port = Mock()
        now = 0.0
        queue = list(arrivals)

        def read(size):
            nonlocal now
            deadline = now + port.timeout
            if not queue or queue[0][0] > deadline:
                now = deadline
                return b""
            arrival, data = queue.pop(0)
            now = max(now, arrival)
            if len(data) > size:
                queue.insert(0, (arrival, data[size:]))
            return data[:size]

        port.read.side_effect = read
        with patch.object(tool, 'open_serial_connection', lambda: setattr(tool, 'ser', port)), \
             patch('script.serial_tools.time.monotonic', lambda: now):
            result = getattr(tool, method)()
        port.close.assert_called_once()
        return result, tool.last_query_status, now

    def test_late_fragmented_matrix(self):
        frame = bytearray(MATRIX_FRAME_SIZE)
        frame[3] = 0x40
        result, status, _ = self.exchange('query_and_parse',
            [(8, frame[:400]), (10, frame[400:3000]), (14, frame[3000:])], baud=9600)
        self.assertEqual((result, status), ([(1, 2)], 'ok'))

    def test_no_first_byte(self):
        self.assertEqual(self.exchange('query_and_parse', []), ([], 'no_data', 10))

    def test_partial_frame_has_bounded_deadline(self):
        result, status, elapsed = self.exchange('query_and_parse', [(9, b'x'), (11, b'y'), (20, b'z')])
        self.assertEqual((result, status), ([], 'bad_length'))
        self.assertLess(elapsed, 14)

    def test_late_ack(self):
        ack = STM32Tool.ACK_OK
        for method in ('start_detection_mode', 'stop_detection_mode'):
            self.assertTrue(self.exchange(method, [(9, ack[:1]), (11, ack[1:])])[0])

    def test_first_query_waits_before_sending(self):
        tool = STM32Tool()
        with patch('script.serial_tools.time.sleep') as wait:
            def reply():
                wait.assert_called_once_with(2.0)
                return [(1, 2)]
            with patch.object(tool, 'query_and_parse', side_effect=reply):
                self.assertEqual(tool.read_initial_matrix(), [(1, 2)])
