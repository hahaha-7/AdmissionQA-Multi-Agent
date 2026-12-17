# frontend.py - FastAPI 前端界面
import os
from dotenv import load_dotenv
load_dotenv()

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List

# 导入智能体应用
from src.graph import app as agent_app

app = FastAPI(title="中北学院招生智能体")

# 允许跨域请求
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]

# 聊天界面 HTML
CHAT_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>中北学院招生智能体</title>
    <style>
        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
        }

        .container {
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
        }

        .header {
            text-align: center;
            color: white;
            margin-bottom: 20px;
            padding: 20px;
            background: rgba(255, 255, 255, 0.1);
            border-radius: 15px;
            backdrop-filter: blur(10px);
        }

        .header h1 {
            font-size: 28px;
            margin-bottom: 5px;
        }

        .header p {
            font-size: 14px;
            opacity: 0.8;
        }

        .chat-box {
            background: white;
            border-radius: 15px;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
            overflow: hidden;
            display: flex;
            flex-direction: column;
            height: 600px;
        }

        .messages {
            flex: 1;
            overflow-y: auto;
            padding: 20px;
            display: flex;
            flex-direction: column;
        }

        .message {
            max-width: 70%;
            margin-bottom: 15px;
            padding: 12px 18px;
            border-radius: 20px;
            line-height: 1.5;
        }

        .user-message {
            align-self: flex-end;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border-radius: 20px 5px 20px 20px;
        }

        .assistant-message {
            align-self: flex-start;
            background: #f1f1f1;
            color: #333;
            border-radius: 5px 20px 20px 20px;
        }

        .typing-indicator {
            display: inline-flex;
            align-items: center;
            gap: 4px;
            padding: 12px 18px;
            background: #f1f1f1;
            border-radius: 5px 20px 20px 20px;
            align-self: flex-start;
        }

        .typing-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #999;
            animation: typing 1.4s infinite ease-in-out;
        }

        .typing-dot:nth-child(2) { animation-delay: 0.2s; }
        .typing-dot:nth-child(3) { animation-delay: 0.4s; }

        @keyframes typing {
            0%, 80%, 100% { transform: scale(0.8); opacity: 0.5; }
            40% { transform: scale(1); opacity: 1; }
        }

        .input-area {
            padding: 20px;
            border-top: 1px solid #eee;
            display: flex;
            gap: 10px;
        }

        .input-area input {
            flex: 1;
            padding: 15px 20px;
            border: 2px solid #e0e0e0;
            border-radius: 30px;
            font-size: 16px;
            transition: border-color 0.3s;
        }

        .input-area input:focus {
            outline: none;
            border-color: #667eea;
        }

        .input-area button {
            padding: 15px 30px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 30px;
            font-size: 16px;
            cursor: pointer;
            transition: transform 0.2s, box-shadow 0.2s;
        }

        .input-area button:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 20px rgba(102, 126, 234, 0.4);
        }

        .input-area button:active {
            transform: translateY(0);
        }

        .info-panel {
            background: rgba(255, 255, 255, 0.1);
            border-radius: 10px;
            padding: 15px;
            margin-top: 20px;
            color: white;
            font-size: 14px;
            backdrop-filter: blur(10px);
        }

        .info-panel h3 {
            margin-bottom: 10px;
            font-size: 16px;
        }

        .info-panel ul {
            list-style: none;
            padding-left: 20px;
        }

        .info-panel li {
            margin-bottom: 5px;
            position: relative;
        }

        .info-panel li::before {
            content: "✓";
            position: absolute;
            left: -20px;
            color: #95ec69;
        }

        ::-webkit-scrollbar {
            width: 6px;
        }

        ::-webkit-scrollbar-track {
            background: #f1f1f1;
        }

        ::-webkit-scrollbar-thumb {
            background: #ddd;
            border-radius: 3px;
        }

        ::-webkit-scrollbar-thumb:hover {
            background: #ccc;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎓 中北学院招生智能体</h1>
            <p>基于 LangGraph 的多智能体协同系统</p>
        </div>

        <div class="chat-box">
            <div class="messages" id="messages">
                <div class="message assistant-message">
                    你好呀！我是中北学院专属招生助手。你可以问我历年分数线、转专业政策，或者专业介绍哦！
                </div>
            </div>
            <div class="input-area">
                <input type="text" id="userInput" placeholder="例如：2024年江苏物理类计算机专业最低分多少？" onkeydown="handleKeyDown(event)">
                <button onclick="sendMessage()">发送</button>
            </div>
        </div>

        <div class="info-panel">
            <h3>💡 功能特点</h3>
            <ul>
                <li>支持历年录取分数线查询</li>
                <li>转专业政策解读</li>
                <li>专业介绍与就业前景</li>
                <li>基于 RAG 的政策知识库检索</li>
                <li>多智能体协同分析</li>
            </ul>
        </div>
    </div>

    <script>
        const messagesContainer = document.getElementById('messages');
        const userInput = document.getElementById('userInput');
        const messageHistory = [
            { role: 'assistant', content: '你好呀！我是中北学院专属招生助手。你可以问我历年分数线、转专业政策，或者专业介绍哦！' }
        ];

        async function sendMessage() {
            const content = userInput.value.trim();
            if (!content) return;

            // 添加用户消息
            messageHistory.push({ role: 'user', content });
            addMessage(content, 'user');
            userInput.value = '';

            // 添加打字指示器
            const typingIndicator = document.createElement('div');
            typingIndicator.className = 'typing-indicator';
            typingIndicator.innerHTML = '<span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span>';
            messagesContainer.appendChild(typingIndicator);
            scrollToBottom();

            try {
                const response = await fetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ messages: messageHistory })
                });

                // 移除打字指示器
                typingIndicator.remove();

                if (!response.ok) {
                    throw new Error('请求失败');
                }

                // 流式响应
                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let assistantMessage = '';
                const assistantElement = document.createElement('div');
                assistantElement.className = 'message assistant-message';
                messagesContainer.appendChild(assistantElement);

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    assistantMessage += decoder.decode(value, { stream: true });
                    assistantElement.textContent = assistantMessage;
                    scrollToBottom();
                }

                messageHistory.push({ role: 'assistant', content: assistantMessage });
            } catch (error) {
                typingIndicator.remove();
                addMessage('抱歉，服务暂时不可用，请稍后重试。', 'assistant');
                console.error('Error:', error);
            }
        }

        function addMessage(content, role) {
            const messageElement = document.createElement('div');
            messageElement.className = `message ${role}-message`;
            messageElement.textContent = content;
            messagesContainer.appendChild(messageElement);
            scrollToBottom();
        }

        function handleKeyDown(event) {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                sendMessage();
            }
        }

        function scrollToBottom() {
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }
    </script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def get_index():
    """返回聊天界面"""
    return CHAT_HTML

@app.post("/api/chat")
async def chat_stream(request: ChatRequest):
    """接收消息，返回流式响应"""
    formatted_messages = [
        {"role": m.role, "content": m.content} for m in request.messages
    ]
    
    async def generate_stream():
        async for event in agent_app.astream_events({"messages": formatted_messages}, version="v1"):
            kind = event["event"]
            if kind == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                if chunk.content:
                    yield chunk.content
                    
    return StreamingResponse(generate_stream(), media_type="text/event-stream")

@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
