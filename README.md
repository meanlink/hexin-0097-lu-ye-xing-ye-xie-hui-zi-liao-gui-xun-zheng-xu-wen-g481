# 录页

桥工联把北区木工、南区金工的技术纪要存放在分会资料柜。秘书要处理同一个术语在不同分会出现、旧款链接在修订后仍被转发、会籍撤销后有人继续追问这三类日常问题。录页把当前分会授权、签发版本和段落坐标带进在线问答。

```sh
python3 -m app demo
python3 -m unittest -q
python3 -m app seed
python3 -m app commands
docker compose up --build -d --wait
```

应用使用 Python 3.11.2 标准库与 SQLite WAL，Docker 默认在 `127.0.0.1:18906` 暴露 JSON HTTP。五个服务分别处理命令、转发、周期任务、存储备份和审计。

用 `viewer / viewer-demo` 登录获取访问令牌。读者另需个人阅览密钥。样例会员 `Ada` 的密钥是 `north-cabinet-fixture-key-38`，访问权限为播种后的一小时。值班文员 `operator / operator-demo` 录入纪要，主管 `admin / admin-demo` 签发版本和调整分会授权。生产接入前按 [运行说明](docs/operating.md) 指定口令、HMAC 签名密钥和持久化位置。

`domain/` 存放版本、授权、倒排检索、会话及引用逻辑，`runtime/` 负责进程和传输，`tests/` 使用 unittest。完整值班实例见 [工作流程](docs/cabinet-desk.md)。项目采用 MIT 许可。
