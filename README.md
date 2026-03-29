# Feishu Chat MCP Skill

通过飞书机器人实现飞书对话能力，用户可在飞书私聊或群聊中与 AI 直接交互。

## 功能

- 接收飞书私聊消息
- 接收飞书群聊消息（@机器人触发）
- 自动回复 AI 生成的回复
- 支持多轮对话记忆

## 快速开始

### 1. 创建飞书应用

1. 登录 [飞书开放平台](https://open.feishu.cn/)
2. 创建企业自建应用
3. 开启「机器人」能力
4. 配置事件订阅：添加 `im.message.receive_v1`
5. 发布应用

### 2. 配置凭证

创建本地配置文件 `~/.feishu-chat/config.json`：

```json
{
  "app_id": "你的App ID",
  "app_secret": "你的App Secret"
}
```

**⚠️ 安全提醒：不要将真实凭证提交到 GitHub！**

### 3. 运行服务器

```bash
python3 scripts/feishu_chat_server.py --port 8080
```

### 4. 配置事件订阅地址

在飞书开放平台，将事件订阅地址设置为：

```
http://你的服务器公网IP:8080
```

## 文件结构

```
feishu-chat-mcp/
├── SKILL.md                    # Skill 定义
├── README.md                   # 本文档
├── scripts/
│   ├── feishu_chat_server.py   # 消息接收服务器
│   └── feishu_config_template.json  # 配置模板
├── .gitignore                  # 忽略敏感文件
└── LICENSE
```

## 安全注意事项

- 使用 `.gitignore` 排除敏感配置文件
- 使用环境变量或本地配置文件存储凭证
- 不要在代码中硬编码 App ID 和 App Secret
- 生产环境建议开启飞书签名验证

## License

MIT License