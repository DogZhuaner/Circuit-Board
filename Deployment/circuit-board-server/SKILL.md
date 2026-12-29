---
name: circuit-board-server
description: 通过 SSH 预检、部署和验收 Circuit-Board 的 Ubuntu 服务器与 MySQL。适用于全新服务器安装、迁移本机 multivideo 数据与接线归档、配置 systemd 开机启动、HTTPS、桌面服务工具及排查已有部署。Windows 学生机使用 circuit-board-student。
---

# Circuit-Board 服务器部署

以指定的 Ubuntu 主机为目标。用户只询问方案、整理技能、检查状态或更新代码时，不执行新装。默认审计只读。密码仅交给交互式 SSH、sudo 或本机 MySQL 凭据工具，不能放进命令、报告或 Git。首次 SSH 核对主机指纹，地址变更时对照原指纹，主机身份不符即停。

## 运行方式

管理机使用 macOS 或 Linux、Python 3.9+、Git 和 OpenSSH。以下在 Circuit-Board 仓库根目录执行。若仅安装了个人 Skill，将 S 指向个人目录并用 `--repo` 指定仓库。检查代码版本，未提交的已跟踪文件也会进入包。运行命令使用交互终端。

```bash
S=Deployment/circuit-board-server
python3 -B "$S/scripts/deploy.py" --local
python3 -B "$S/scripts/deploy.py" USER@HOST
```

- `--local` 仅试打包，不连接目标。加 `--database empty` 或 `--database copy` 可验证本机快照生成。
- 默认检查系统、用户、端口、目录和服务。可用 `--port` 指定 SSH 端口。
- 新装要求目标为 Ubuntu 24.04 x86_64，普通 sudo 用户，标准 /home/用户名 主目录，已安装 Python 3、tar、iproute2 和 OpenSSH 服务，能访问 apt 与 PyPI。建议固定局域网地址。多网卡使用 `--address` 指定学生机可达的目标 IPv4。
- 发现已有项目、服务、MySQL 安装或端口冲突时，先读 [已有服务器与故障恢复](references/operations.md)。不得删除现有服务来通过新装检查。

## 选择数据来源

新装使用管理机可信且版本匹配的 MySQL 8 项目库。需要 mysql、mysqldump 和可通过 Unix socket 读取表与两条触发器的账号。默认 /tmp/mysql.sock 和 root，其他情况指定 `--socket` 与 `--mysql-user`。若需要密码，在私有终端用 mysql_config_editor 配置本机 client 登录路径。GitHub 仓库没有业务库备份。不要把旧的 video_project.sql 当成当前库，也不把未知 SQL 传给管理员执行。

- 核对源库两条考试触发器定义者均为 `root@localhost`。复制数据时，源库、目标系统和目标库的 UTC 偏移需一致，另行核对时区和计划考试时间。
- 空白考试环境用 `empty`，只迁移结构和触发器，保留源库自增起点。此时没有教师和学生账号。
- 仅在用户明确要迁移业务数据时用 `copy`。暂停源库写入，核对当前数据是否为正式数据。迁移整个 multivideo（含账号和成绩）及关联的接线回顾。自定义 WIRING_ARCHIVE_DIR 先核对实际来源。需要规则库和默认练习选择时才加 `--rules`。已有考试的规则快照在数据库内。
- 不复制本机 config.env、数据库地址覆盖文件、证书私钥、登录别名、学生模型配置、人脸库或旧 CSV。若已有学生网关，使用 `--exam-key /安全路径/密钥文件` 提供相同的单行签名密钥。否则生成新密钥，需另行安全配置学生机。
- 若只有数字列且使用了本机专属登录别名，迁移后须单独处理登录名。按用户指定的账号策略核对 users.login_name、学号和工号。不能默认迁移演示口令、清空历史记录或重建考试班。

## 执行与验收

仅对已授权的新装选择下列一条命令。可加 `--no-desktop` 跳过图形桌面。macOS 也可运行 [一键部署.command](scripts/一键部署.command)。

```bash
python3 -B "$S/scripts/deploy.py" USER@HOST --apply --database empty
python3 -B "$S/scripts/deploy.py" USER@HOST --apply --database copy --rules
```

新装自动执行验收。已有服务器也可以单独验证。

```bash
python3 -B "$S/scripts/deploy.py" USER@HOST --verify
```

部署中断时先检查状态，保留已有文件与数据库，不自动重跑。按 [验收与恢复](references/operations.md) 完成浏览器、角色与考试联调。报告目标、服务用户、自启、数据校验、桌面入口、证书和两端实测结果，区分脚本检查、真实登录、硬件和模型。仅明确要求时重启整机、修改网关、开放端口或发布考试。
