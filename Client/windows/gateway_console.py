"""Interactive Windows desktop console. All device configuration stays on this PC."""
import ctypes
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from PyQt5 import QtCore as C, QtGui as G, QtWidgets as W
import requests
from serial.tools.list_ports import comports

ROOT = Path(__file__).resolve().parent
HOME = Path((ROOT / 'client-home.txt').read_text(encoding='utf-8-sig').strip())
CONFIG = HOME / 'local_gateway_config.json'
sys.path.insert(0, str(ROOT / 'app'))
os.environ['CIRCUIT_CLIENT_HOME'] = str(HOME)
POOL = ThreadPoolExecutor(max_workers=4)
SERVICE = 'CircuitBoardGateway'
STYLE = """
QWidget{font-family:'Microsoft YaHei UI','Segoe UI';font-size:10pt;color:#1d3542}
QWidget#shell,QDialog{background:#edf3f5} QFrame#side{background:#172e3a}
QLabel#brand{color:white;font-size:18pt;font-weight:600} QLabel#sideText{color:#a3bec5}
QPushButton#nav{color:#d9e6eb;background:transparent;border:0;text-align:left;padding:11px 14px}
QPushButton#nav:checked{background:#294d59;color:#9aefe0;border-left:3px solid #59d3bd}
QLabel#title{font-size:21pt;color:#163645;font-weight:600} QLabel#sub{color:#516c79}
QFrame#card{background:white;border:1px solid #d6e2e6;border-radius:10px}
QLabel#section{font-size:13pt;font-weight:600;color:#183e4b}
QPushButton{background:#fff;border:1px solid #c8d9dd;border-radius:5px;padding:7px 14px}
QPushButton:hover{background:#e6f3f1;border-color:#72a9a4}
QPushButton#primary{background:#126c66;color:white;border:1px solid #126c66;font-weight:600}
QPushButton#primary:hover{background:#105c57} QPushButton:disabled{color:#80929a;background:#e6edf0}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox{background:#fbfdfe;border:1px solid #bbced4;border-radius:5px;padding:6px;min-height:21px}
QLabel#pill{background:#dff4eb;color:#196044;border-radius:5px;padding:5px 9px}
QLabel#monitor{background:#162934;color:#c2d6dc;border-radius:7px}
QCheckBox{spacing:8px}
"""


def label(text, name=None):
    w = W.QLabel(text)
    w.setTextFormat(C.Qt.PlainText)
    if name:
        w.setObjectName(name)
    w.setWordWrap(True)
    return w


def button(text, slot, primary=False):
    b = W.QPushButton(text)
    if primary:
        b.setObjectName('primary')
    b.clicked.connect(slot)
    return b


def row(*items):
    layout = W.QHBoxLayout()
    layout.setSpacing(10)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


def card(layout, name):
    box = W.QFrame()
    box.setObjectName('card')
    layout.addWidget(box)
    body = W.QVBoxLayout(box)
    body.setContentsMargins(22, 18, 22, 18)
    body.setSpacing(12)
    body.addWidget(label(name, 'section'))
    return body


def read_config():
    settings = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    if not isinstance(settings, dict):
        raise ValueError('配置内容无效')
    return settings


def save_config(**fields):
    lock = C.QLockFile(str(CONFIG) + '.lock')
    if not lock.tryLock(800):
        raise RuntimeError('其他窗口正在保存，请稍后重试。')
    try:
        cfg = read_config()
        cfg.update(fields)
        with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False, mode='w', encoding='utf-8') as stream:
            path = Path(stream.name)
            try:
                json.dump(cfg, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            except BaseException:
                stream.close()
                path.unlink(missing_ok=True)
                raise
        try:
            os.replace(path, CONFIG)
        finally:
            path.unlink(missing_ok=True)
    finally:
        lock.unlock()


def request_json(url, timeout):
    with requests.Session() as session:
        session.trust_env = False
        response = session.get(url, timeout=timeout, allow_redirects=False)
        response.raise_for_status()
        return response.json()


def check_server(base):
    reply = request_json(base + '/api/auth/health', (1, 2))
    if reply.get('service') != 'server' or reply.get('success') is not True:
        raise ValueError('该地址未返回业务服务器的健康状态')
    return base


def discover(base, saved):
    parsed = urlsplit(base)
    ips = {parsed.hostname, urlsplit(saved).hostname}
    output = subprocess.check_output(['arp', '-a'], creationflags=subprocess.CREATE_NO_WINDOW)
    for addr in re.findall(rb'(?m)^\s*(\d+\.\d+\.\d+\.\d+)\s+[0-9a-fA-F-]{17}\s', output):
        ip = ipaddress.IPv4Address(addr.decode())
        if ip.is_private and not ip.is_multicast and not ip.is_reserved:
            ips.add(str(ip))
    urls = {base, saved}
    for ip in ips:
        if ip:
            urls.add(f'{parsed.scheme}://{ip}:{parsed.port or (443 if parsed.scheme == "https" else 80)}')
    def probe(url):
        try:
            return check_server(url)
        except (requests.RequestException, ValueError, AttributeError):
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        return sorted(x for x in pool.map(probe, sorted(urls)[:128]) if x)


def service_state():
    result = subprocess.run(['sc.exe', 'query', SERVICE], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    match = re.search(rb':\s*([1-7])\s+(?:STOPPED|START_PENDING|STOP_PENDING|RUNNING|CONTINUE_PENDING|PAUSE_PENDING|PAUSED)', result.stdout)
    if match:
        return int(match[1])
    # sc.exe localizes its state labels on some Windows installations.
    from ctypes import wintypes
    api = ctypes.WinDLL('advapi32', use_last_error=True)
    api.OpenSCManagerW.argtypes = [wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD]
    api.OpenSCManagerW.restype = wintypes.HANDLE
    api.OpenServiceW.argtypes = [wintypes.HANDLE,wintypes.LPCWSTR,wintypes.DWORD]
    api.OpenServiceW.restype = wintypes.HANDLE
    api.CloseServiceHandle.argtypes = [wintypes.HANDLE]
    api.QueryServiceStatus.argtypes = [wintypes.HANDLE,ctypes.c_void_p]
    scm = api.OpenSCManagerW(None,None,1)
    if not scm:
        return 0
    try:
        svc = api.OpenServiceW(scm,SERVICE,4)
        if not svc:
            return 0
        try:
            data = (wintypes.DWORD*7)()
            return int(data[1]) if api.QueryServiceStatus(svc,ctypes.byref(data)) else 0
        finally:
            api.CloseServiceHandle(svc)
    finally:
        api.CloseServiceHandle(scm)


class CameraStream(C.QThread):
    message = C.pyqtSignal(str)
    limits = C.pyqtSignal(dict)
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.latest = None
        self.snapshot = None
        self.test = threading.Event()
        self.apply_values = None

    def run(self):
        try:
            import cv2
            from script.hik_camera import open_camera, read_frame, get_limits, set_parameter
            with open_camera(self.settings) as device:
                self.limits.emit(get_limits(device))
                model = None
                last_frame = time.monotonic()
                self.message.emit('相机已连接，正在等待画面。')
                while not self.isInterruptionRequested():
                    if self.apply_values is not None:
                        values, self.apply_values = self.apply_values, None
                        try:
                            for name, value in values.items():
                                set_parameter(device, name, value)
                            self.message.emit('参数已应用到当前相机。')
                        except (ValueError, RuntimeError) as exc:
                            self.message.emit(str(exc))
                    frame = read_frame(device)
                    if frame is None:
                        if time.monotonic() - last_frame > 6:
                            raise RuntimeError('连续 6 秒未取得图像，请检查相机连接和触发模式。')
                        continue
                    last_frame = time.monotonic()
                    if self.test.is_set():
                        self.test.clear()
                        from ultralytics import YOLO
                        if model is None:
                            model = YOLO(str(HOME / 'weights' / 'hand_and_switch.pt'))
                        result = model.predict(frame, conf=self.confidence, verbose=False)[0]
                        self.snapshot = self.image(result.plot())
                        self.message.emit(f'单帧检测完成，识别到 {len(result.boxes)} 个目标。')
                    self.latest = self.image(cv2.resize(frame, (min(800, frame.shape[1]), max(1,round(frame.shape[0]*min(800,frame.shape[1])/frame.shape[1])))))
                    self.msleep(35)
        except Exception as exc:
            self.message.emit(str(exc))

    @staticmethod
    def image(bgr):
        import cv2
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        return G.QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], G.QImage.Format_RGB888).copy()


class CameraDialog(W.QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.stream = win, None
        self.cfg = read_config().get('camera', {})
        self.setWindowTitle('相机调试 · 接线本地网关')
        self.resize(850, 650)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(22,18,22,18)
        layout.addWidget(label('相机调试', 'title'))
        self.cameras = W.QComboBox()
        self.refresh = button('刷新设备', self.enumerate)
        self.preview = button('开始预览', self.toggle, True)
        layout.addLayout(row(self.cameras,self.refresh,self.preview))
        self.view = label('选择海康相机后开始预览', 'monitor')
        self.view.setAlignment(C.Qt.AlignCenter)
        self.view.setMinimumSize(320,200)
        self.view.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Expanding)
        layout.addWidget(self.view,1)
        self.params = {}
        controls = W.QGridLayout()
        for i,(node,title,suffix) in enumerate([('ExposureTime','曝光时间',' μs'),('Gain','增益',' dB')]):
            active = W.QCheckBox(title)
            active.setChecked(node in self.cfg)
            value = W.QDoubleSpinBox()
            value.setRange(0,10000000)
            value.setDecimals(2)
            value.setSuffix(suffix)
            value.setValue(self.cfg.get(node, 5000 if i==0 else 0))
            value.setEnabled(active.isChecked())
            active.toggled.connect(value.setEnabled)
            self.params[node] = active,value
            controls.addWidget(active,0,2*i)
            controls.addWidget(value,0,2*i+1)
        layout.addLayout(controls)
        self.threshold = W.QDoubleSpinBox()
        self.threshold.setRange(0.01,1); self.threshold.setSingleStep(.05)
        self.threshold.setValue(self.cfg.get('confidence',.6))
        self.apply = button('应用到预览',self.apply_preview)
        self.detect = button('单帧检测',self.detect_frame)
        self.save = button('保存检测设置',self.persist,True)
        layout.addLayout(row(label('置信度'),self.threshold,self.apply,self.detect,None,self.save))
        self.msg = label('', 'sub');layout.addWidget(self.msg)
        self.timer = C.QTimer(self);self.timer.timeout.connect(self.render);self.timer.start(120)
        self.enumerate()

    def enumerate(self):
        self.cameras.clear()
        self.preview.setEnabled(False);self.save.setEnabled(False)
        self.refresh.setEnabled(False);self.msg.setText('正在枚举 GigE / USB 相机…')
        def scan():
            from script.hik_camera import enumerate_cameras
            return enumerate_cameras()
        def complete(items):
            for serial,model,bus in items:
                self.cameras.addItem(f'{model}   ·   {bus}   ·   {serial}',serial)
            index = self.cameras.findData(self.cfg.get('serial',''))
            if index >= 0:
                self.cameras.setCurrentIndex(index)
            self.msg.setText(f'发现 {len(items)} 台相机。' if items else '未发现海康相机。请连接设备后刷新。')
            self.preview.setEnabled(bool(items));self.save.setEnabled(bool(items))
        self.win.async_call(scan,complete,self.msg,self.refresh)

    def settings(self):
        result={'serial':self.cameras.currentData(),'confidence':self.threshold.value()}
        result.update({key:v.value() for key,(c,v) in self.params.items() if c.isChecked()})
        return result

    def toggle(self):
        if self.stream and self.stream.isRunning():
            self.preview.setEnabled(False);self.stream.requestInterruption();return
        self.view.setText('正在打开相机…')
        self.stream=CameraStream(self.settings())
        self.stream.message.connect(self.msg.setText)
        self.stream.limits.connect(self.sync_limits)
        self.stream.finished.connect(self.ended)
        self.preview.setText('停止预览');self.refresh.setEnabled(False);self.cameras.setEnabled(False)
        self.stream.start()

    def sync_limits(self, limits):
        for node,(check,spin) in self.params.items():
            check.setEnabled(node in limits)
            if node in limits:
                lower,upper,current=limits[node]
                spin.setRange(lower,upper)
                if not check.isChecked():
                    spin.setValue(current)
            else:
                check.setChecked(False)

    def apply_preview(self):
        if self.stream:
            self.stream.apply_values={key:v.value() for key,(c,v) in self.params.items() if c.isChecked()}

    def detect_frame(self):
        if self.stream:
            self.stream.confidence=self.threshold.value()
            self.stream.test.set()
            self.msg.setText('正在使用本机模型检测当前帧…')

    def render(self):
        streaming=bool(self.stream and self.stream.isRunning() and self.stream.latest is not None)
        self.apply.setEnabled(streaming);self.detect.setEnabled(streaming)
        if not streaming:
            return
        image=self.stream.latest
        self.view.setPixmap(G.QPixmap.fromImage(image).scaled(self.view.size(),C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation))
        if self.stream.snapshot is not None:
            image,self.stream.snapshot=self.stream.snapshot,None
            dialog=W.QDialog(self);dialog.setWindowTitle('单帧检测结果')
            layout=W.QVBoxLayout(dialog);picture=W.QLabel()
            picture.setPixmap(G.QPixmap.fromImage(image).scaled(760,530,C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation))
            layout.addWidget(picture);dialog.exec_()

    def ended(self):
        self.preview.setText('开始预览');self.preview.setEnabled(True)
        self.refresh.setEnabled(True);self.cameras.setEnabled(True)
        self.view.setText('预览已停止')

    def persist(self):
        try:
            save_config(camera=self.settings())
            self.msg.setText('已保存，下次接线检测将使用这些参数。')
        except Exception as exc:
            self.msg.setText(str(exc))

    def done(self, code):
        if self.stream and self.stream.isRunning():
            self.stream.requestInterruption()
            self.msg.setText('正在释放相机，完成后自动关闭。')
            if not getattr(self,'closing',False):
                self.closing=True
                self.stream.finished.connect(lambda: super(CameraDialog,self).done(code))
            return
        super().done(code)


class Console(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('shell')
        self.setWindowTitle('接线检测 · 本地网关')
        self.resize(900,615);self.setMinimumSize(780,540)
        self.jobs=[]
        layout=W.QHBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        side=W.QFrame();side.setObjectName('side');side.setFixedWidth(182)
        nav=W.QVBoxLayout(side);nav.setContentsMargins(16,30,16,22);nav.setSpacing(9)
        nav.addWidget(label('接线检测','brand'));nav.addWidget(label('本地网关','sideText'));nav.addSpacing(27)
        self.stack=W.QStackedWidget()
        self.tabs=W.QButtonGroup(self)
        for i,name in enumerate(['运行概览','通信设置','工业相机']):
            b=W.QPushButton(name);b.setObjectName('nav');b.setCheckable(True)
            self.tabs.addButton(b,i);nav.addWidget(b)
            b.clicked.connect(lambda _,idx=i:self.stack.setCurrentIndex(idx))
            if i==0:b.setChecked(True)
        nav.addStretch();nav.addWidget(label('本机  ·  Windows','sideText'))
        layout.addWidget(side);layout.addWidget(self.stack,1)
        cfg=read_config()
        dash=self.page('运行概览','管理本机的接线检测服务和设备。')
        service=card(dash,'网关服务')
        self.status=label('正在读取服务状态','pill')
        service.addLayout(row(self.status,None,label('127.0.0.1:6001','sub')))
        self.start=button('启动服务',lambda:self.control('--start'),True)
        self.stop=button('停止服务',lambda:self.control('--stop'))
        service.addLayout(row(button('打开学生端',self.open_student,True),self.start,self.stop,None,button('打开日志',lambda:os.startfile(str(Path(os.environ['ProgramData'])/'CircuitBoardGateway'/'logs')))))
        service.addLayout(row(button('回顾练习', lambda: self.open_student('--practice-review')), None))
        summary=card(dash,'当前配置')
        self.summary=label('');summary.addWidget(self.summary)
        dash.addStretch()
        comm=self.page('通信设置','设置业务服务器及 STM32 使用的串口。')
        net=card(comm,'业务服务器')
        self.scheme=W.QComboBox();self.scheme.addItems(['http','https'])
        parsed=urlsplit(cfg['server_base']);self.scheme.setCurrentText(parsed.scheme)
        self.host=W.QLineEdit(parsed.hostname or '');self.host.setPlaceholderText('服务器 IP 或主机名')
        self.port=W.QSpinBox();self.port.setRange(1,65535);self.port.setValue(parsed.port or (443 if parsed.scheme=='https' else 80))
        net.addLayout(row(self.scheme,self.host,label('端口'),self.port))
        self.test=button('测试连接',self.test_server);self.find=button('自动检测',self.find_server)
        self.net_msg=label('自动检测会验证当前地址和本机已发现的局域网邻居。','sub')
        net.addLayout(row(self.test,self.find,None));net.addWidget(self.net_msg)
        serial=card(comm,'STM32 串口')
        self.com=W.QComboBox();self.com.setMinimumWidth(180)
        self.baud=W.QComboBox();self.baud.setEditable(True)
        self.baud.addItems(['9600','19200','38400','57600','115200','230400'])
        self.baud.setCurrentText(str(cfg.get('stm_baud',38400)))
        serial.addLayout(row(self.com,label('波特率'),self.baud,button('刷新串口',self.refresh_ports)))
        self.port_msg=label('','sub');serial.addWidget(self.port_msg)
        self.saved=label('','sub');comm.addLayout(row(self.saved,None,button('保存通信设置',self.persist,True)))
        diagnostics = card(comm, '串口测试')
        self.serial_actions = W.QWidget()
        actions = row(*(button(title, lambda checked=False, key=key: self.test_serial(key))
                        for title, key in [('开启检测', 'start'), ('读取结果', 'read'), ('关闭检测', 'stop')]), None)
        self.serial_actions.setLayout(actions)
        diagnostics.addWidget(self.serial_actions)
        self.serial_msg = label('使用上方选择的串口和波特率。', 'sub')
        diagnostics.addWidget(self.serial_msg)
        self.serial_result = W.QPlainTextEdit()
        self.serial_result.setReadOnly(True)
        self.serial_result.setPlaceholderText('读取后显示引脚编号和对应端子。')
        diagnostics.addWidget(self.serial_result)
        comm.addStretch()
        cam=self.page('工业相机','通过海康机器人 MVS SDK 枚举设备、预览画面并验证检测效果。')
        device=card(cam,'相机调试')
        device.addWidget(label('支持 GigE 和 USB 工业相机。调试时请先结束正在进行的接线检测。','sub'))
        device.addLayout(row(button('打开相机调试窗口',self.camera,True),None))
        cam.addStretch()
        self.refresh_ports();self.update_summary()
        self.clock=C.QTimer(self);self.clock.timeout.connect(self.poll);self.clock.start(120)
        self.next_status=0
        self.poll()

    def page(self,title,subtitle):
        viewport=W.QScrollArea();viewport.setWidgetResizable(True);viewport.setFrameShape(W.QFrame.NoFrame)
        widget=W.QWidget();widget.setObjectName('shell');body=W.QVBoxLayout(widget)
        body.setContentsMargins(28,23,28,20);body.setSpacing(12)
        body.addWidget(label(title,'title'));body.addWidget(label(subtitle,'sub'))
        viewport.setWidget(widget);self.stack.addWidget(viewport)
        return body

    def async_call(self,task,callback,msg=None,btn=None):
        if btn:btn.setEnabled(False)
        self.jobs.append((POOL.submit(task),callback,msg,btn))

    def poll(self):
        for item in self.jobs[:]:
            future,fn,msg,btn=item
            if future.done():
                self.jobs.remove(item)
                try:
                    fn(future.result())
                except Exception as exc:
                    if msg:msg.setText(str(exc))
                finally:
                    if btn:btn.setEnabled(True)
        if time.monotonic()>=self.next_status:
            self.next_status=float('inf')
            self.async_call(service_state,self.show_state)

    def show_state(self,state):
        name={1:'已停止',2:'启动中',3:'停止中',4:'运行中'}.get(state,'状态未知')
        self.status.setText(name);self.start.setEnabled(state==1);self.stop.setEnabled(state==4)
        self.next_status=time.monotonic()+2

    def open_student(self, mode='--fullscreen'):
        try:
            review = mode == '--practice-review'
            executable = 'CircuitBoardReview.exe' if review else 'CircuitBoardStudent.exe'
            subprocess.Popen([str(ROOT / executable), '--practice-review' if review else '--fullscreen'], cwd=ROOT)
        except OSError as exc:
            W.QMessageBox.warning(self, '无法打开学生端', str(exc))

    def control(self,cmd):
        if cmd=='--stop' and W.QMessageBox.question(self,'停止服务','停止会中断当前接线检测，确定继续？')!=W.QMessageBox.Yes:
            return
        ctypes.windll.shell32.ShellExecuteW(None,'runas',str(ROOT/'CircuitBoardGateway.exe'),cmd,None,1)

    def refresh_ports(self):
        last=self.com.currentData() or read_config().get('stm_port','COM4')
        ports=sorted(comports());self.com.clear()
        for p in ports:self.com.addItem(f'{p.device}   ·   {p.description}',p.device)
        idx=self.com.findData(last)
        if idx<0:
            self.com.addItem(f'{last}   ·   未连接',last)
            idx=self.com.count()-1
        self.com.setCurrentIndex(idx);self.port_msg.setText(f'Windows 当前枚举到 {len(ports)} 个串口。')

    def test_serial(self, action):
        port = self.com.currentData()
        try:
            baud = int(self.baud.currentText())
            if baud <= 0:
                raise ValueError()
        except ValueError:
            self.serial_msg.setText('请输入有效的正整数波特率。')
            return
        context = f'{port} · {baud} bps'
        self.serial_msg.setText(context + '　等待设备响应…')
        self.serial_result.clear()

        def execute():
            from script.serial_tools import MATRIX_FRAME_SIZE, receive_timeouts
            timeout = os.getenv('STM_TIMEOUT') or read_config().get('stm_timeout', 3)
            size = MATRIX_FRAME_SIZE if action == 'read' else 7
            response_timeout = sum(receive_timeouts(size, baud, timeout)) + 8
            with requests.Session() as session:
                session.trust_env = False
                response = session.post('http://127.0.0.1:6001/api/diagnostics/serial/' + action,
                                        json={'port': port, 'baudrate': baud}, timeout=(2, response_timeout))
                data = response.json()
                if not response.ok:
                    raise ValueError(context + '　' + data.get('message', '网关请求失败'))
                return data

        def complete(data):
            self.serial_msg.setText(context + '　' + data['message'])
            lines = [f'引脚 {a} ↔ {b}' for a, b in data.get('pairs', [])]
            names = data.get('names', [])
            if names:
                lines.extend(['', '接通的端子'] + [f'{a} ↔ {b}' for a, b in names])
            if 'test_score' in data:
                lines.append(f"长动规则测试分：{data['test_score']}")
            if data.get('detail'):
                lines.append(data['detail'])
            self.serial_result.setPlainText('\n'.join(lines))

        self.async_call(execute, complete, self.serial_msg, self.serial_actions)

    def base(self):
        host=self.host.text().strip()
        if not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?',host):
            raise ValueError('请输入 IPv4 地址或主机名。')
        if re.fullmatch(r'[\d.]+',host):ipaddress.IPv4Address(host)
        return f'{self.scheme.currentText()}://{host}:{self.port.value()}'

    def test_server(self):
        try:base=self.base()
        except ValueError as exc:self.net_msg.setText(str(exc));return
        self.net_msg.setText('正在验证业务服务…')
        self.async_call(lambda:check_server(base),lambda url:self.net_msg.setText('已连接业务服务器  '+url),self.net_msg,self.test)

    def find_server(self):
        try:base=self.base()
        except ValueError as exc:self.net_msg.setText(str(exc));return
        saved=read_config()['server_base'];self.net_msg.setText('正在验证局域网候选地址…')
        def found(urls):
            if not urls:
                self.net_msg.setText('未发现可用业务服务器，可手动输入 IP 后测试。');return
            url=urls[0]
            if len(urls)>1:
                url,ok=W.QInputDialog.getItem(self,'发现业务服务器','选择地址',urls,0,False)
                if not ok:return
            parsed=urlsplit(url);self.host.setText(parsed.hostname);self.scheme.setCurrentText(parsed.scheme)
            self.port.setValue(parsed.port or (443 if parsed.scheme=='https' else 80))
            self.net_msg.setText('已验证并填入地址，点击保存后生效。')
        self.async_call(lambda:discover(base,saved),found,self.net_msg,self.find)

    def persist(self):
        try:
            base=self.base();baud=int(self.baud.currentText())
            if not 1<=baud<=4000000:raise ValueError('请输入有效波特率。')
            save_config(server_base=base,stm_port=self.com.currentData(),stm_baud=baud)
            self.saved.setText('已保存，当前检测结束后生效。');self.update_summary()
        except Exception as exc:self.saved.setText(str(exc))

    def update_summary(self):
        cfg=read_config()
        self.summary.setText(f"业务服务器    {cfg.get('server_base','')}\n\nSTM32 串口    {cfg.get('stm_port','COM4')}   /   {cfg.get('stm_baud',38400)} bps")

    def camera(self):
        CameraDialog(self).exec_()


if __name__=='__main__':
    W.QApplication.setAttribute(C.Qt.AA_EnableHighDpiScaling)
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CircuitBoard.LocalGateway")
    app=W.QApplication(sys.argv)
    app.setWindowIcon(G.QIcon(str(ROOT / 'logo.ico')))
    app.setStyle('Fusion');app.setStyleSheet(STYLE)
    window=Console();window.show();sys.exit(app.exec_())
