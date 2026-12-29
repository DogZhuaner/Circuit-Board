# 客户端（本地）代码说明

该目录用于部署到学生本机，负责接线检测相关的本地硬件和实时能力：

- YOLO检测启动/停止：`/api/yolo/start`、`/api/yolo/stop`
- STM32 串口通信：`/api/stm/start`、`/api/stm/stop`、`/api/stm/query`
- 接线状态读取：`/api/get_air_switch_status`、`/api/get_score_and_contact`、`/api/get_current_score`
- 结果上报预留：`/api/report/wiring_result`、`/api/report/exam_result`
- 客户端内已包含运行依赖目录：`script/`、`tools/`、`weights/`、`data/`、`image/`、`global_config.py`

人脸识别不走本地网关。学生浏览器应把照片上传到服务端 `/recognize_face`，由服务端转发到 `FACE_RECOGNITION_BASE`。

## Windows 服务版

在 Windows 10/11 x64 学生机上运行安装程序（本次发布名为 `CircuitBoardStudentSetup.exe`），确认管理员授权。安装程序包含独立的 Python 运行环境、项目依赖、模型、海康 x64 相机运行库、Visual C++ 和 WebView2 离线安装程序。安装时会创建 `C:\Client` 下的初始配置和数据目录，保留已有的同名文件。业务登录仍需连接服务器。相机及电路盘需接入对应硬件，USB 设备可能需要配套驱动。

安装包不含考试签名密钥、已选考试或学生记录。正式考试前由管理员通过受控渠道单独部署与服务器匹配的 `C:\Client\exam-score.key`，只给 SYSTEM、管理员及 LocalService 读取权限。

安装后，Windows 在开机时自动启动 `CircuitBoardGateway` 服务，以 LocalService 身份监听 `127.0.0.1:6001`。桌面和开始菜单的“接线检测本地网关”可查看服务状态、启停服务和打开日志。关闭控制窗口后服务继续运行。请在检测结束后停止服务。日志位于 `C:\ProgramData\CircuitBoardGateway\logs`。在“设置 → 应用”中卸载“接线实训学生端及本地网关”可移除服务和软件，客户端数据继续保存在 `C:\Client`。

安装账号登录 Windows 后会通过个人启动文件夹中的快捷方式自动打开学生端。删除该启动文件夹内的“接线实训学生端”快捷方式可以取消窗口自启，保留网关服务。学生可双击“接线实训学生端”，或从网关“运行概览”中点击“打开学生端”直接全屏进入，按 Esc 可退出全屏。窗口使用 Windows 的 Microsoft Edge WebView2 Runtime，在本机显示所配置业务服务器的学生登录和选考入口。支持窗口最大化、工具栏放大和缩小、点击百分比恢复 100%、F11 切换全屏、Esc 退出全屏。连接失败时可在网关中修改服务器地址，再点“重新连接”。学生端需要业务服务器在线，局域网摄像头网页登录应使用受信任的 HTTPS 地址。

桌面窗口的“通信设置”支持填写服务器地址和端口、验证业务健康接口、从当前地址和 Windows 邻居缓存中查找服务器，并刷新可用 COM 口、选择波特率。点击“保存通信设置”写入本机配置。已有检测会话沿用原设置。

“工业相机 → 打开相机调试窗口”可枚举海康 GigE/USB 设备，按序列号选择相机、预览图像、读取支持的曝光与增益范围，并用本机模型对当前帧运行检测。保存后，正式检测会使用所选设备、参数和置信度。相机为独占采集，请先结束预览，再开始正式检测。

在 Windows 构建机上准备独立的 Python 3.11 x64 环境，安装 requirements.txt 和匹配的 PyTorch、torchvision。本次构建使用 CPU 版 torch 2.6.0 和 torchvision 0.21.0。请把微软签名的 x64 Visual C++ 和 WebView2 独立安装包分别命名为 vc_redist.x64.exe 和 webview2.exe，与海康 MVS SDK 的 Win64_x64 运行库目录及 Licenses 目录放入同一个构建依赖目录。构建脚本从本地配置提取服务器地址和串口参数，并从同级的 Server 目录提取回顾页面。可通过 -WebViewSdkPackage 指定已下载的 WebView2 SDK 1.0.2903.40。

在 Client 目录中运行以下 PowerShell 命令。

```powershell
.\windows\Build-Gateway.ps1 -Python .\.venv\Scripts\python.exe -Prerequisites C:\Build\prerequisites -Output .\CircuitBoardStudentSetup.exe
```

## 启动顺序

1. 启动本地网关（YOLO/STM/接线状态）：

```bash
python -m pip install -r requirements.txt
python local_gateway.py
```

启动后先确认本地网关可访问：

```bash
curl http://127.0.0.1:6001/health
```

如果学生端点击“开始接线检测”时出现 `Connection refused`，说明浏览器访问不到
`127.0.0.1:6001`，通常是本地网关没有启动、启动后立即退出，或依赖/串口配置不正确。

2. 学生端页面由服务器统一提供（访问 `server/app.py` 的 `/student/`）。

## 本地配置文件

默认读取同目录下的 `local_gateway_config.json`。部署到学生电脑后，优先修改这里的服务端地址：

```json
{
  "server_base": "http://服务器IP:7001",
  "cors_origins": "*",
  "student_no": "",
  "test_id": "",
  "test_name": "",
  "rule_filename": "",
  "local_rule_path": "./data/rules/current_rule.json",
  "stm_port": "COM4",
  "stm_baud": 38400,
  "stm_timeout": 3
}
```

配置优先级：环境变量 > `local_gateway_config.json` > 程序默认值。

## 关键环境变量

- `LOCAL_GATEWAY_CONFIG`：指定配置文件路径，默认 `local_gateway_config.json`
- `AUTH_SERVICE_BASE`：服务器认证地址，默认 `http://127.0.0.1:7001`
- `SERVER_BASE`：服务端基础地址，默认沿用 `AUTH_SERVICE_BASE` 或 `http://127.0.0.1:7001`
- `CLIENT_HOST`、`CLIENT_PORT`：本地网关监听地址，默认 `127.0.0.1:6001`
- `LOCAL_GATEWAY_CORS_ORIGINS`：允许访问本地网关的浏览器来源，默认 `*`
- `STUDENT_NO`、`TEST_ID`、`TEST_NAME`、`RULE_FILENAME`：多学生/多考试上下文，可由环境变量或 `/api/yolo/start` 请求体传入
- `LOCAL_RULE_PATH`：当前评判规则保存路径，默认 `data/rules/current_rule.json`
- `STM_PORT`、`STM_BAUD`、`STM_TIMEOUT`：串口配置

规则同步时，服务端学生页面通常不需要传 `save_path`；本地网关默认保存到相对路径 `./data/rules/current_rule.json`。如果确实要传 `save_path`，优先使用相对路径，不要硬编码 `C:\VideoClient\...` 这类绝对路径。

## 学生页面轮询约定

学生页面不要在加载后立即轮询本地网关。点击“开始接线检测”后，先调用：

```http
POST http://127.0.0.1:6001/api/yolo/start
```

请求体必须带浏览器生成的 `session_id`。只有响应 `success=true` 后才启动轮询：

```text
GET /api/get_air_switch_status?session_id=...
GET /api/get_current_score?session_id=...
GET /api/get_score_and_contact?session_id=...
```

轮询频率：

- 空气开关状态：`/api/get_air_switch_status`，每 `2500ms` 一次。
- 实时分数：`/api/get_current_score`，建议随接线查询每 `5000ms` 一次。
- 接线事件：`/api/get_score_and_contact`，每 `5000ms` 一次。

点击“停止检测”并且 `POST /api/yolo/stop` 成功后，页面必须 `clearInterval` 清理全部轮询。页面关闭或刷新前也应清理轮询。

## 注意

该目录现在是自包含客户端包，部署时只需拷贝 `client/` 整个目录。

## 接线过程记录与导出

通过现有 `POST /api/yolo/start` 开始检测时，网关自动创建独立的 `recording_id` 并在响应中返回。初次有效采集作为 `initial_state`，此后每次有效采集保存完整状态，并逐条记录新增 `add` 和撤线 `remove`。同一次采集发现多条变化时，将该批新增、撤线混合随机排序一次，再追加到已有序列末尾。读取、导出均使用已保存的顺序。

记录写入发生在采集处理阶段，页面关闭或停止轮询不会丢弃已经保存的事件。检测期间调用 `/api/stm/query` 也会保存有效采集结果。停止检测时，等待检测线程退出，再尝试采集最后状态并关闭硬件检测。最后采集失败或发生过存储异常时，会话标为 `interrupted`，已保存数据仍可读取。

从项目源码运行网关时，首次打开记录库会创建 `database/wiring_history.sqlite3`（相对于项目根目录）。如果旧版源码已在 `Client/data/recordings/` 保存同名记录库，且新位置尚无数据库，网关会继续使用旧库，以便读取已有接线记录和待提交的考试。独立安装的 Windows 网关默认使用客户端数据目录下的 `data/recordings/wiring_history.sqlite3`。

可用环境变量 `WIRING_RECORDINGS_DB` 或本地配置项 `recordings_db` 指定其他位置，环境变量优先。相对路径按客户端数据目录解析，源码运行时通常是 `Client/`。网关按单进程运行，每台实训机同时录制一个会话。重启后第一次打开记录库时，将未结束会话标为 `interrupted`，新一轮检测另建记录。

### 读取接口

| 方法与路径 | 返回内容 |
| --- | --- |
| `GET /api/recordings?limit=50&offset=0` | 按开始时间倒序的记录列表、当前录制 ID 和存储错误 |
| `GET /api/recordings/<recording_id>?after_seq=0&limit=500` | 元数据、初始与最新状态、事件增量、相关采集批次 |
| `GET /api/recordings/<recording_id>/export` | 完整 JSON 文件下载，录制中也能导出一致性快照 |
| `GET /api/yolo/status` | 当前 `recording_id` 和 `recording_error` |

`limit` 在列表接口中范围为 1–200，在事件读取接口中范围为 1–2000。`after_seq` 与 `offset` 为非负整数。未知记录返回 404，无效分页参数返回 400。

### 服务端动画与未来云同步的数据约定

导出结构包含 `schema_version=1`、`recording_id`、`metadata`、`initial_state`、`latest_state`、`events` 和 `batches`。元数据保存学生、考试、浏览器会话、规则副本与端子编号映射。端子显示坐标和画板布局由后续服务端播放器配置。

每条事件保存以下字段。

| 字段 | 含义 |
| --- | --- |
| `event_id` | `recording_id:seq`，供上传接收端去重 |
| `seq` | 会话内连续步骤序号，回放的排序依据 |
| `batch_id`、`index_in_batch` | 采集批次及保存时确定的批内顺序 |
| `timestamp` | 带 UTC 时区的记录时间 |
| `elapsed_ms` | 自本次录制开始的单调时钟毫秒数 |
| `operation` | `add` 或 `remove` |
| `terminals` | 归一化的两个端子名，忽略端子对方向 |
| `order_in_batch` | 多事件批为 `randomized`，单事件批为 `single` |

同批事件具有相同的采集时间，服务端动画可按 `seq` 逐步播放，并为每一步设置显示时长。批次保存该次有效采集后的完整端子对、事件数量和 `score_after_batch`。评分对应完整批次，播放器应在该批步骤执行完毕后更新分数。

从 `initial_state.pairs` 开始，按顺序应用 `add` 与 `remove` 即可重建接线状态。首次读取从 `after_seq=0` 开始，以后使用响应的 `next_after_seq` 继续查询，`has_more=true` 时继续取下一页。同一批事件可以跨页，消费者按 `seq` 累积处理。`latest_state` 表示读取时最新完整状态，可能晚于当前分页末尾。

后续上传可复用该结构，并在云端按 `recording_id` 与 `event_id` 去重。当前版本交付本地持久化、读取和导出接口，服务端播放器与云端上传将在后续接入。

记录反映 STM32 有效采集报告的接线对变化，`capture_semantics` 为 `stm32_reported_pairs`。同一批中的先后顺序为随机生成。两次采集之间发生且恢复原状的操作，仍受硬件采样能力限制。

### 验证

```bash
python -m unittest discover -s Client/tests -v
```

### 考试自动校时

安装考试规则和开始考试检测时，网关向通信设置中的业务服务器请求一次带随机数的签名时间。网关使用该时间校验规则，并为安装回执计时；学生机的 Windows 系统时间可独立设置。规则凭据和回执的有效期均为 180 秒。服务端需提供 `POST /api/exam/clock`，且双方考试签名密钥一致。校时失败时，选考页会显示连接、接口或签名错误，重试时会重新校时。

### 考试成绩提交

考试页面在确认提交时结束本次检测，从网关的已完成记录取得签名成绩凭据，再由服务端按学号和考试 ID 保存。最终硬件读取失败或记录中断时需要重新检测，练习无需设置密钥。

部署到其他学生机时，将该网关的环境变量 `EXAM_SCORE_KEY` 或 `Client/exam-score.key` 配置为与服务端 `Server/config.env` 中 `EXAM_SCORE_KEY` 相同的密钥。密钥文件通过私下部署分发。更新后重启服务端和网关。
