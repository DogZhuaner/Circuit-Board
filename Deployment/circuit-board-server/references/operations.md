# 现场验收与已有环境

## 服务和数据边界

登录用户运行 ~/Circuit-Board/Server/app.py，解释器是 ~/Circuit-Board/.venv/bin/python。sudo 管理 /etc/systemd/system/circuit-board.service。MySQL 由 mysql 用户运行，应用账号 admin@localhost 只有 multivideo 的增删改查权限，与平台教师账号独立。配置和初始备份仅供当前用户读取，不要打印或上传。

MySQL 账号采用 caching_sha2_password，config.env 的 DB_AUTH_PLUGIN 留空，由连接器协商。旧表 student 和 teacher 的外键引用 users.user_no 非唯一索引。转储只在 MySQL 8.4 导入会话内设置 `restrict_fk_on_non_standard_key=OFF`，保留原表结构和全局配置。只使用可信的 MySQL 8.0 或 8.4 项目库。

- 默认审计不执行 sudo。检查绑定地址、系统时区、磁盘和 Ubuntu 版本。确认 3306 和 33060 仅监听回环，7001、7443 只向预期的教学网络开放。网络不可达时核对 IP、路由和防火墙。不要自动改网卡或禁用防火墙。
- `--verify` 核对服务身份、自启、目标机回环和管理机双端口 /health（含数据库查询）、教师端 Socket.IO 挂载路径及轮询握手。证书通过 SSH 读取公钥证书并校验 IP。旧版本若仍使用 eventlet 搭配统一 Werkzeug，先核对线程模式及 /teacher/socket.io/。浏览器另测升级、心跳和断线重连。
- 桌面使用 xdg-user-dir 获取，工具位于「服务启动」。若双击显示文本，右键「脚本」内的同名脚本选择作为程序运行。无桌面时使用 ~/Circuit-Board/manage.sh start、status、restart 或 logs。启动仅补齐未运行的服务。重启会中断连接。
- 当前生成的是一年期自签名证书。更换 IP 时先核对主机身份，检查证书 SAN、学生机 server_base 和桌面说明。按授权换证，保留原密钥与配置，重启并重新校验。不能用跳过证书校验代替验收。

## 业务验证

1. 用已授权测试账号分别访问登录页、学生 /entry、考试列表、/scores 和教师 /teacher/，检查班级、成绩与回顾。空库只测无账号场景，按需求再初始化。避免在正式库创建测试记录。
2. 新装比对转储 SHA-256、表名、逐表行数、触发器名和关联归档摘要。行数不等同逐行校验。重要迁移再按主键排序、统一时区和字符集后做逐表内容摘要比对。备份时同时保存数据库、data/recordings、data/review_rules、规则和受保护配置。初始备份不代表已有周期备份。
3. 核对学生机 server_base 指向本次服务器。127.0.0.1:6001 是每台学生机的本地网关。核对双方签名密钥一致，验证校时、规则下载、实体接线、交卷、离页待交任务与成绩回顾。未实测则列为待联调。不能直接删除学生机的待提交队列。
4. 单独核对人脸库、学生和教师模型、识图凭据及外部规则服务。教师页面的模拟启动响应不证明规则服务已运行。不要复用开发机个人密钥或将未测项报为成功。

## 中断、更新与回退

- SSH 中断后先用只读模式和 `systemctl status circuit-board mysql --no-pager` 查看进度。检查 `journalctl -u circuit-board -u mysql -n 60 --no-pager`、~/Circuit-Board/logs、服务定义及监听。若连接断开导致暂存未删除，核对打印的唯一暂存目录及进程后只清理本次临时文件，避免泄露转储和密钥。
- 已有 MySQL 时确认版本、监听与权限。用本机授权管理身份检查目标库、账号 Host 和插件，检查 config.env.db-host 覆盖及同名环境变量。遇到 1045 先验证应用实际 TCP 身份，不启用旧插件或扩大授权。失败时保留原数据；由用户确定是否另建实例、复用或迁移。
- 更新代码时只覆盖本次授权且已对比的文件。先检查是否正在考试，备份原文件，保留 config.env、config.env.db-host、certs、data、.venv、backups 和运行日志。不要用整目录删除同步。若涉及库迁移，先备份并核对 SQL 与当前结构，不能盲目按编号全量执行。重启 circuit-board，运行验收。纯代码更新失败恢复原文件再重启。数据库回退须单独评估期间新增数据。
- 只读检查本身不重启服务。计划内重启后核对实际运行用户和 PID、双端口与登录。仅验证 enabled/active 时，不声称已经做过断电测试。
