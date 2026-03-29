#!/usr/bin/env python3
"""
飞书聊天 MCP 服务器
接收飞书消息，调用 Claude API，返回回复

配置：
- 环境变量 FEISHU_APP_ID / FEISHU_APP_SECRET / ANTHROPIC_API_KEY
- 或本地配置文件 ~/.feishu-chat/config.json
"""

import os
import json
import hashlib
import http.server
import socketserver
from pathlib import Path
from collections import defaultdict
import requests

# 加载配置
def load_config():
    # 先尝试环境变量
    app_id = os.environ.get("FEISHU_APP_ID")
    app_secret = os.environ.get("FEISHU_APP_SECRET")
    claude_api_key = os.environ.get("ANTHROPIC_API_KEY")

    if app_id and app_secret:
        config = {"app_id": app_id, "app_secret": app_secret}
        if claude_api_key:
            config["claude_api_key"] = claude_api_key
        return config

    # 再尝试本地配置文件
    config_path = Path.home() / ".feishu-chat" / "config.json"
    if config_path.exists():
        with open(config_path) as f:
            return json.load(f)

    raise ValueError("请配置 FEISHU_APP_ID 和 FEISHU_APP_SECRET（环境变量或 ~/.feishu-chat/config.json）")

CONFIG = load_config()

# 飞书 API
FEISHU_API = "https://open.feishu.cn/open-apis"

# Claude API
CLAUDE_API = "https://api.anthropic.com/v1/messages"

# 对话记忆（按用户存储）
# 生产环境建议用 Redis，这里用内存做演示
conversation_history = defaultdict(list)

# 系统提示词
SYSTEM_PROMPT = """你是 Claude，一个由 Anthropic 开发的 AI 助手。
你现在通过飞书与用户对话，请用简洁、友好的方式回复。
如果用户问的是技术问题，可以详细解答。
保持回复在 2000 字以内，适合飞书消息展示。"""

def get_tenant_access_token():
    """获取 tenant_access_token"""
    url = f"{FEISHU_API}/auth/v3/tenant_access_token/internal"
    resp = requests.post(url, json={
        "app_id": CONFIG["app_id"],
        "app_secret": CONFIG["app_secret"]
    })
    return resp.json().get("tenant_access_token")

def call_claude(user_id, user_message):
    """调用 Claude API 获取回复"""
    api_key = CONFIG.get("claude_api_key")

    if not api_key:
        return "⚠️ Claude API Key 未配置。请在 ~/.feishu-chat/config.json 中添加 claude_api_key 字段。"

    # 获取该用户的对话历史
    history = conversation_history[user_id]

    # 构建消息
    messages = []
    for msg in history[-10:]:  # 只保留最近10轮对话
        messages.append(msg)

    # 添加用户当前消息
    messages.append({"role": "user", "content": user_message})

    try:
        resp = requests.post(
            CLAUDE_API,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            },
            json={
                "model": "claude-sonnet-4-20250514",  # 可改成 claude-opus-4-20250514 或 claude-haiku-3-5-20241022
                "max_tokens": 2000,
                "system": SYSTEM_PROMPT,
                "messages": messages
            },
            timeout=60
        )

        if resp.status_code != 200:
            return f"Claude API 错误：{resp.status_code} - {resp.text}"

        result = resp.json()
        reply = result.get("content", [{}])[0].get("text", "")

        # 保存对话历史
        conversation_history[user_id].append({"role": "user", "content": user_message})
        conversation_history[user_id].append({"role": "assistant", "content": reply})

        # 保持历史不超过20轮（40条消息）
        if len(conversation_history[user_id]) > 40:
            conversation_history[user_id] = conversation_history[user_id][-40:]

        return reply

    except requests.exceptions.Timeout:
        return "Claude 响应超时，请稍后再试。"
    except Exception as e:
        return f"Claude 调用失败：{str(e)}"

def send_message(open_id, content):
    """发送消息给用户"""
    token = get_tenant_access_token()
    url = f"{FEISHU_API}/im/v1/messages?receive_id_type=open_id"
    headers = {"Authorization": f"Bearer {token}"}

    # 如果内容太长，分段发送
    if len(content) > 4000:
        parts = []
        while len(content) > 4000:
            parts.append(content[:4000])
            content = content[4000:]
        parts.append(content)

        for part in parts:
            body = {
                "receive_id": open_id,
                "msg_type": "text",
                "content": json.dumps({"text": part})
            }
            requests.post(url, headers=headers, json=body)
    else:
        body = {
            "receive_id": open_id,
            "msg_type": "text",
            "content": json.dumps({"text": content})
        }
        requests.post(url, headers=headers, json=body)

def clear_history(user_id):
    """清空用户对话历史"""
    conversation_history[user_id] = []
    return "对话历史已清空。"

class FeishuHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        # 读取请求
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode()

        data = json.loads(body)

        # 处理事件
        if data.get("type") == "url_verification":
            # 首次验证，返回 challenge
            challenge = data.get("challenge", "")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"challenge": challenge}).encode())
            return

        # 处理消息事件
        event = data.get("event", {})
        message = event.get("message", {})

        if message:
            open_id = event.get("sender", {}).get("sender_id", {}).get("open_id")
            msg_type = message.get("msg_type")
            content_json = message.get("content", "{}")

            try:
                content = json.loads(content_json)
            except:
                content = {}

            # 处理文本消息
            if msg_type == "text":
                user_text = content.get("text", "")

                # 特殊命令处理
                if user_text.strip() == "/clear":
                    reply = clear_history(open_id)
                elif user_text.strip() == "/help":
                    reply = """可用命令：
/clear - 清空对话历史
/help - 显示帮助

直接发送消息即可与 Claude 对话。"""
                else:
                    # 调用 Claude API
                    reply = call_claude(open_id, user_text)

                # 发送回复
                if open_id:
                    send_message(open_id, reply)

        self.send_response(200)
        self.end_headers()

def run_server(port=8080):
    """启动服务器"""
    with socketserver.TCPServer(("", port), FeishuHandler) as httpd:
        print(f"飞书聊天服务器启动，监听端口 {port}")
        print(f"请将飞书应用的事件订阅地址设置为：http://你的服务器地址:{port}")
        print(f"配置文件位置：~/.feishu-chat/config.json")
        httpd.serve_forever()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="飞书聊天 MCP 服务器")
    parser.add_argument("--port", type=int, default=8080, help="监听端口")
    args = parser.parse_args()

    run_server(args.port)