---
name: circuit-board-student
description: 通过 SSH 为指定 Windows 学生机复现 Circuit-Board 实训环境，可安装学生端、本地网关、视觉训练工具、Ollama、海康 MVS 与串口驱动，或只检查状态、导出 test 环境清单和续查中断的部署。适用于新机部署及缺项补齐。
---

# Circuit-Board 学生机部署

用本目录的 `scripts/deploy.py` 统一执行。一次只处理用户指定的一台电脑。用户已明确要求部署并给出目标时直接运行，不重复确认。仅咨询、预检或导出库名时，用默认只读模式。不要猜测上次的 IP、账号或密码。

## 执行

以下命令在技能目录运行。将 `USER@HOST` 换成目标 SSH 用户和地址。可加 `--port 端口` 或 `--expect 计算机名`。使用带终端的会话，优先使用 SSH 密钥。首次连接核实主机指纹。使用密码时只在 SSH 密码提示处输入，不写入命令、文件和报告。

```bash
python3 -B scripts/deploy.py USER@HOST --apply
```

| 目的 | 参数 |
|---|---|
| 检查状态、拉取库名和版本，学生机不落文件 | 仅传 USER@HOST |
| 安装缺项并验收，全部符合时只导出清单 | USER@HOST --apply |
| 已配好，单独跑临时功能测试 | USER@HOST --verify |
| 网络断开后查询原任务，绝不重新启动安装 | USER@HOST --resume 终端打印的20位标识 |
| 仅在 Mac 校验学生端、MVS 和串口驱动包 | --local |
| 仅在 Mac 预下载四个厂商安装包，约 6.3 GB | --prepare |

Mac 用户也可双击 `~/Documents/CircuitBoard-部署包/一键部署.command`，输入 `USER@HOST` 后执行同一个 `--apply`。未开启 SSH 时先在目标 Windows 安装并启动 OpenSSH Server，允许当前管理网络访问对应端口。网络不可达、主机密钥异常、认证失败时停止，不探测其他地址。

## 前提与介质

- 管理机具备 Python 3.9+、OpenSSH、scp、curl。目标为 Windows x64，已用同一管理员账号登录桌面，PowerShell 5.1、任务计划程序及 NVIDIA 显卡驱动可用。以 RTX 3060 和 CUDA 11.8 为基线，新架构显卡先确认兼容性。为全新部署预留至少 30 GB。
- 默认使用 `~/Documents/CircuitBoard-部署包`，可传 `--kit 路径`。迁移到另一台 Mac 时复制 Skill 和介质目录。三个私有文件名为 `CircuitBoardStudentSetup.exe`、`MVS_Win_STD_5.1.2_261127.zip`、`Prolific.zip`。最后一个为两套 PL2303 驱动的完整签名文件。不要替换为型号不明的驱动。包内文件、下载地址和校验值见 `assets/sources.json`。只在用户明确指定更换版本后更新对应基线。
- 缺少厂商安装包时按需从原厂下载至管理机并缓存。Windows 端仍需联网访问 conda-forge、PyPI、PyTorch cu118 和 Ollama 模型仓库。下载失败时保留已校验缓存，避免临时改版本、换成 CPU 版或绕过签名验证。
- 学生端 EXE 已内置独立运行环境、模型、x64 相机运行库和安装依赖。默认业务服务器为 `http://39.106.181.48:7001`，初始串口为 COM4。尊重现有配置。若明确要求不同服务地址，先核对安装包及目标配置。无需在学生机部署 Server。控制端核对本机网关和服务器连通性时分别报告，不能因本地端口可用就宣布登录成功。

## 最终状态

1. 学生端安装程序使用 `--quiet`。检查网关自动服务、6001 状态接口、桌面入口和当前用户登录启动。使用 [CUDA 11.8 组件安装](https://docs.nvidia.com/cuda/archive/11.8.0/cuda-installation-guide-microsoft-windows/index.html)，不替换显卡显示驱动。
2. Miniconda 安装于用户目录，使用 `assets/conda-win64.txt` 和 `assets/test.csv` 复现 Python 3.12.16、Tk、PySide6、PyQt5、Albumentations、LabelImg、PyTorch 2.7.1+cu118、torchvision 0.22.1+cu118 和 ultralytics-opencv-headless。保留额外用户包。遇到冲突先报告，不降级已有环境。
3. 只使用 PyCharm Community 2025.2.6.5，按已有 Python 解释器绑定 `%USERPROFILE%\Miniconda3\envs\test\python.exe`。目标项目为 `%USERPROFILE%\PycharmProjects\test`，放入 `augment.py` 和空的“原始数据”目录。保留已存在的数据。无需新建其他环境、尝试试用版、切换 Conda 版本、恢复三个已移除的赛题，或为验收放入真实赛题。首次打开 IDE 如需接受许可由用户处理。
4. LabelImg 使用同一环境和桌面快捷方式，补齐 PyQt 整数坐标兼容并默认 YOLO。设置 Conda、Ollama 和 nvcc 的命令路径。保留 qwen2.5:0.5b，禁用 Ollama 用户登录自启。安装两套串口驱动和 MVS 5.1.2 标准版，含开发库、USB3 和 GigE 驱动。网卡可能短时重连。
5. 验收使用登录会话中新建的 CMD，检查 PATH、激活环境、依赖、标注、增强、CUDA 张量、合成样本训练 1 epoch 及权重。单独检查 Qwen 回复和 MVS 设备枚举。报告模拟训练与实机结果。枚举 0 台不能证明采集正常，驱动入库不能证明串口通信正常。若用户要求真实桌面界面、相机采集、服务器登录或接线测试，再按设备条件另行验证。

## 续查与交付

脚本仅为当前任务注册一次性 `CBDeploy-标识` 任务，任务和临时文件在已知终态后清理。若连接中断，先用 `--resume`，勿直接并发重装。超时或启动失败时只检查对应任务和用户目录中的同名文件夹，确认所有安装进程已经结束后再清理本次创建的文件。避免删除用户项目、已安装软件、其他计划任务或系统日志。需要重启时不自行重启机器。

报告默认在 `~/Documents/CircuitBoard-部署包/reports` 中按主机和时间分目录保存，可用 `--reports` 指定。向用户提供库名 TXT、版本 CSV 和未验证项目。区分本次安装、已有组件、已跳过、待解决和实际设备验证结果。
