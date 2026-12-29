# Circuit-Board 部署

## Ubuntu 服务器部署

[使用说明](circuit-board-server/SKILL.md) · [验收与恢复](circuit-board-server/references/operations.md) · [macOS 一键部署](circuit-board-server/scripts/一键部署.command)

适用于全新 Ubuntu 24.04 x86_64 主机。普通 SSH 用户运行 Server，MySQL 使用系统专用用户。新装包含独立 Python 环境、HTTPS、数据库导入、初始备份、开机自启、桌面「服务启动」工具和双端口验收。

从仓库根目录安装到个人技能目录。已有同名目录时先比较内容，保留个人修改。

```bash
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
test -e "$skills_dir/circuit-board-server" || cp -R Deployment/circuit-board-server "$skills_dir/"
```

新会话中输入 `使用 $circuit-board-server 检查 circuit@192.0.2.10`，将示例地址换成实际地址。也可从仓库根目录直接运行。

```bash
deploy=Deployment/circuit-board-server/scripts/deploy.py
python3 -B "$deploy" --local
python3 -B "$deploy" circuit@192.0.2.10
python3 -B "$deploy" circuit@192.0.2.10 --verify
```

默认只读检查。`--verify` 验收已部署服务。新装需显式指定 `--apply --database empty`（无账号的空库）或 `--apply --database copy`（含账号、成绩和关联回顾）。两种方式均需管理机提供匹配的 MySQL 8 项目库，仓库不含数据库备份。另加 `--rules` 可迁移自定义规则。已有部署或 MySQL 环境会阻止新装。

## Windows 学生机部署

[使用说明](circuit-board-student/SKILL.md) · [安装介质清单](circuit-board-student/assets/sources.json) · [环境版本清单](circuit-board-student/assets/test.csv)

管理机通过 SSH 为指定的 Windows 学生机配置实训客户端、视觉训练环境、Ollama 和硬件驱动。

### 在 Codex 中使用

从仓库根目录运行以下命令，将 Skill 安装到个人技能目录。已有同名 Skill 时，先比较两个目录的内容，保留本地修改。

```bash
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
test -e "$skills_dir/circuit-board-student" || cp -R Deployment/circuit-board-student "$skills_dir/"
```

在新会话中输入 `使用 $circuit-board-student 检查 user@目标地址`。需要安装时，将“检查”改为“部署”。

### 直接运行

目标机需已开启 SSH，使用登录 Windows 桌面的管理员账户。首次连接时核实主机指纹。将下面的示例地址换成实际地址。

```bash
cd Deployment/circuit-board-student
python3 -B scripts/deploy.py user@192.0.2.10
```

默认只检查状态并将报告保存到管理机。安装前把以下文件放入管理机的 `~/Documents/CircuitBoard-部署包/`，或使用 `--kit` 指定介质目录。

- `CircuitBoardStudentSetup.exe`，学生端及本地网关
- `MVS_Win_STD_5.1.2_261127.zip`，海康 MVS
- `Prolific.zip`，USB 转 RS232 驱动

```bash
python3 -B scripts/deploy.py --local
python3 -B scripts/deploy.py user@192.0.2.10 --apply
```

macOS 也可双击 [一键部署.command](circuit-board-student/scripts/一键部署.command)。输入目标后会开始安装。厂商安装程序按需下载，目标机需联网获取 Python 依赖和模型。已知安装包、凭据及机器报告均不随仓库分发。

海康网卡驱动安装期间可能断网。恢复后使用 `--resume 任务标识` 查询原任务，避免重复安装。
