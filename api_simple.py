# api_simple.py - 简化版FastAPI服务
import os
from dotenv import load_dotenv
load_dotenv()

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List

app = FastAPI(title="中北学院招生 Agent API", version="1.0")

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

@app.get("/")
async def root():
    """欢迎页面"""
    return JSONResponse(content={
        "message": "欢迎使用中北学院招生智能体 API",
        "endpoints": {
            "/": "欢迎页面",
            "/health": "健康检查",
            "/api/chat": "聊天接口(POST)",
            "/docs": "API文档",
            "/redoc": "Redoc文档"
        }
    })

@app.get("/health")
async def health_check():
    """健康检查接口"""
    return JSONResponse(content={"status": "healthy", "service": "中北学院招生智能体"})

@app.post("/api/chat")
async def chat(request: ChatRequest):
    """聊天接口 - 演示版本"""
    if not request.messages:
        return JSONResponse(content={"error": "消息列表不能为空"}, status_code=400)
    
    last_message = request.messages[-1].content
    print(f"收到用户消息: {last_message}")
    
    # 模拟回复（实际项目中会调用Agent工作流）
    response_content = f"您好！感谢您的咨询。您问的是：'{last_message}'\n\n由于当前环境限制，完整的智能体功能需要配置以下内容：\n\n1. 在 .env 文件中配置 DASHSCOPE_API_KEY\n2. 确保网络可以访问 HuggingFace 下载嵌入模型\n\n配置完成后，可以通过修改 api.py 中的逻辑来启用完整的多智能体对话功能。"
    
    return JSONResponse(content={
        "response": response_content,
        "status": "success",
        "message_count": len(request.messages)
    })

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
