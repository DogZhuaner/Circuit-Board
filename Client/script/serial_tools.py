import time
import threading
from functools import wraps


capture_lock = threading.RLock()


def serialized_capture(function):
    """Keep a hardware snapshot and its scoring/recording in acquisition order."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        with capture_lock:
            return function(*args, **kwargs)
    return wrapped


def load_pyserial():
    try:
        import serial
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "未安装 pyserial，无法访问 STM32 串口。请在当前运行 local_gateway.py 的 Python 环境执行："
            "python -m pip install pyserial==3.5"
        ) from exc

    if not hasattr(serial, "Serial"):
        serial_file = getattr(serial, "__file__", "unknown")
        raise RuntimeError(
            "当前导入的 serial 包不是 pyserial，缺少 serial.Serial。"
            f"导入位置：{serial_file}。请执行："
            "python -m pip uninstall -y serial && python -m pip install --force-reinstall pyserial==3.5"
        )

    return serial

MATRIX_FRAME_SIZE = 5007


def receive_timeouts(size, baudrate, timeout):
    """Allow a slow first response, then budget for 8N1 wire time and pauses."""
    margin = float(timeout)
    return max(10.0, margin), margin + size * 10 / int(baudrate)


class STM32Tool:
    ACK_OK = bytes([0xF5, 0xF6, 0x02, 0x01, 0x01, 0xF7, 0xF8])

    def __init__(self, port='COM4', baudrate=38400, timeout=3):
        # 初始化串口设置
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser = None
        self.last_query_status = ""

    def open_serial_connection(self):
        """打开串口连接"""
        serial = load_pyserial()
        self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
        self.ser.setRTS(True)  # 设置RTS为True
        self.ser.setDTR(False)  # 设置DTR为False

    def close_serial_connection(self):
        """关闭串口连接"""
        if self.ser:
            self.ser.close()

    def _exchange(self, command_id, size):
        first_timeout, frame_timeout = receive_timeouts(size, self.baudrate, self.timeout)
        started = time.monotonic()
        try:
            self.open_serial_connection()
            self.ser.timeout = first_timeout
            self.ser.write(bytes((0xF1, 0xF2, command_id, 0x01, 0x01, 0xF3, 0xF4)))
            data = bytearray(self.ser.read(1))
            if data:
                deadline = time.monotonic() + frame_timeout
                while len(data) < size:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    self.ser.timeout = remaining
                    chunk = self.ser.read(size - len(data))
                    if not chunk:
                        break
                    data.extend(chunk)
            print(f"STM32 command {command_id:#04x}: received {len(data)}/{size} bytes "
                  f"in {time.monotonic() - started:.2f}s")
            return data
        finally:
            self.close_serial_connection()

    def start_detection_mode(self):
        return self._exchange(0x02, len(self.ACK_OK)) == self.ACK_OK

    def stop_detection_mode(self):
        return self._exchange(0x03, len(self.ACK_OK)) == self.ACK_OK

    def read_initial_matrix(self):
        # The board acknowledges start before it can accept the first matrix request.
        time.sleep(2.0)
        return self.query_and_parse()

    def query_and_parse(self):
        self.last_query_status = "started"
        frame = self._exchange(0x01, MATRIX_FRAME_SIZE)
        if len(frame) != MATRIX_FRAME_SIZE:
            self.last_query_status = "bad_length" if frame else "no_data"
            return []
        data = frame[3:-4]
        # 解析数据为200x200矩阵
        rows = 200
        cols = 200
        matrix = []

        # 每个字节代表8个管脚的状态
        for i in range(rows):
            row = []
            for j in range(cols // 8):  # 每8个bit代表一列
                byte_data = data[i * (cols // 8) + j]
                row.extend([((byte_data >> bit) & 1) for bit in range(7, -1, -1)])  # 按位解析
            matrix.append(row)

        # 查找值为1的位置并返回行列号列表，只输出 i < j 的位置
        connections = []
        for i in range(rows):
            for j in range(i + 1, cols):  # 只遍历上三角部分
                if matrix[i][j] == 1:
                    connections.append((i + 1, j + 1))  # 输出行列号，i+1 和 j+1 使其从 1 开始
        self.last_query_status = "ok"
        return connections
