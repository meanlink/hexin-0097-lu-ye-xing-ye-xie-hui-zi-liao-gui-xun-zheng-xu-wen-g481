# 分会阅览值班

1. 建立木工分会资料柜 `WOOD-SHOP`，与 `METAL-SHOP` 限权分开。
2. 文员录入北区尺具讨论纪要 `WOOD-14`。扫描编号来自纸质版第 5 页第 2 段。
3. 主管依次批准纪要内容摘要和上一个首版编号。签发同时写入活动版倒排索引。
4. 会员管理员签发个人阅览密钥，再赋予北区柜的时限。授权有独立头版。
5. 读者建立 `DESK-ADA` 会话，问 “wood gauge clamp”。结果在授权柜内查找，由纪要句子和出处组成。
6. 有后续问题时，传 `followup: true`。检索使用前一轮仍有效的参考片段补足短问。
7. 若另一个主管换版，旧引用不能再打开，后续短问提示缺少当前上下文。明确写新关键词会查到新版。
8. 授权撤销或过期后，引用只能通过重新授权且另开会话后重新签发。

```sh
python3 -m app --database ./data/cabinet.sqlite3 seed
python3 -m app --database ./data/cabinet.sqlite3 call start-consultation --body '{"member":"Ada","reader_key":"north-cabinet-fixture-key-38","session":"DESK-ADA","cabinet":"WOOD-SHOP"}'
python3 -m app --database ./data/cabinet.sqlite3 call ask-cabinet --body '{"member":"Ada","reader_key":"north-cabinet-fixture-key-38","session":"DESK-ADA","turn":1,"question":"wood gauge clamp"}'
```

授权、会话和引用检查使用服务器时钟。纪要收件流程接受来自纸档的签发时间戳，用于主管审批。
