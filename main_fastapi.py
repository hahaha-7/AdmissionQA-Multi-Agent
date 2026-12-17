# main_fastapi.py - 完整的FastAPI实现，替代Streamlit
import os
from dotenv import load_dotenv
load_dotenv()

import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from uuid import uuid4
from langchain_core.messages import HumanMessage, AIMessage

# 导入智能体应用
from src.graph import app as chat_app
from src.planning_graph import planning_app

app = FastAPI(title="中北学院招生智能体")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

sessions: Dict[str, Dict[str, Any]] = {}

def get_session(session_id: str) -> Dict[str, Any]:
    if session_id not in sessions:
        sessions[session_id] = {
            "messages": [],
            "planning_messages": [],
            "final_plan": None,
            "plan_awaiting_approval": False,
            "plan_draft": None
        }
    return sessions[session_id]

class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]
    session_id: Optional[str] = None

class PlanningRequest(BaseModel):
    user_input: str
    session_id: Optional[str] = None

class PlanActionRequest(BaseModel):
    action: str
    session_id: str
    feedback: Optional[str] = None
    edited_plan: Optional[str] = None

class ClearRequest(BaseModel):
    session_id: str

FRONTEND_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>中北学院招生智能体</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <script>
        tailwind.config = {
            theme: {
                extend: {
                    colors: {
                        primary: '#667eea',
                        secondary: '#764ba2',
                    }
                }
            }
        }
    </script>
    <style>
        .typing-indicator {
            display: inline-flex;
            align-items: center;
            gap: 4px;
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
        .workflow-step {
            padding: 8px 12px;
            margin: 5px 0;
            border-radius: 5px;
            background-color: #e7f5ff;
            border-left: 4px solid #339af0;
        }
        .vote-pass {
            background-color: #d3f9d8;
            border-left-color: #51cf66;
            padding: 10px;
            border-radius: 5px;
        }
        .vote-fail {
            background-color: #fff3bf;
            border-left-color: #fcc419;
            padding: 10px;
            border-radius: 5px;
        }
        .plan-display {
            background-color: #f8f9fa;
            border: 1px solid #dee2e6;
            border-radius: 10px;
            padding: 20px;
            margin: 10px 0;
            white-space: pre-wrap;
            word-break: break-all;
        }
        .nav-btn {
            background-color: #f3f4f6;
            color: #6b7280;
        }
        .nav-btn:hover {
            background-color: #e5e7eb;
        }
        .nav-btn.active {
            background-color: #3b82f6;
            color: white;
        }
        .nav-btn.active:hover {
            background-color: #2563eb;
        }
        .sidebar-toggle {
            position: absolute;
            top: 10px;
            right: -20px;
            width: 40px;
            height: 40px;
            background-color: white;
            border: none;
            border-radius: 50%;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            z-index: 100;
            transition: all 0.3s ease;
        }
        .sidebar-toggle:hover {
            background-color: #f3f4f6;
        }
        .sidebar-collapsed {
            width: 0;
            padding: 0;
            overflow: hidden;
        }
        .sidebar-expanded {
            width: 256px;
        }
        main.sidebar-collapsed-main {
            margin-left: 0;
        }
        @media (max-width: 768px) {
            aside {
                position: fixed;
                left: 0;
                top: 0;
                height: 100%;
                z-index: 999;
                transform: translateX(-100%);
                transition: transform 0.3s ease;
            }
            aside.sidebar-expanded {
                transform: translateX(0);
            }
            .sidebar-toggle {
                right: auto;
                left: 10px;
                top: 10px;
                position: fixed;
            }
            .sidebar-toggle.collapsed {
                left: 266px;
            }
        }
        
        /* Markdown 内容与表格样式 */
        .markdown-body {
            font-size: 0.95rem;
            line-height: 1.5;
        }
        .markdown-body table {
            width: 100%;
            border-collapse: collapse;
            margin: 10px 0;
            background-color: white;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }
        .markdown-body th {
            background-color: #f8f9fa;
            font-weight: 600;
            text-align: left;
            padding: 12px;
            border-bottom: 2px solid #e9ecef;
            color: #374151;
        }
        .markdown-body td {
            padding: 10px 12px;
            border-bottom: 1px solid #e9ecef;
            color: #4b5563;
        }
        .markdown-body tr:last-child td {
            border-bottom: none;
        }
        .markdown-body p {
            margin-bottom: 0.5em;
        }
        .markdown-body strong {
            color: #111827;
            font-weight: 600;
        }
    </style>
</head>
<body class="min-h-screen bg-gradient-to-br from-primary to-secondary">
    <div class="flex h-screen">
        <button id="sidebar-toggle" class="sidebar-toggle" onclick="toggleSidebar()">
            <<
        </button>
        <aside id="sidebar" class="w-64 bg-white shadow-lg p-4 flex flex-col">
            <div class="text-center mb-6">
                <h1 class="text-xl font-bold text-gray-800">🎓 中北学院招生智能体</h1>
                <p class="text-sm text-gray-500">v1.0</p>
            </div>
            <nav class="flex-1 space-y-2">
                <button id="chat-btn" class="nav-btn active w-full py-3 px-4 rounded-lg font-medium transition">
                    💬 对话
                </button>
                <button id="planning-btn" class="nav-btn w-full py-3 px-4 rounded-lg font-medium transition">
                    📚 复习规划
                </button>
            </nav>
            <div class="mt-auto pt-4 border-t">
                <p class="text-xs text-gray-400 text-center">基于 LangGraph 多智能体</p>
            </div>
        </aside>

        <main class="flex-1 p-6 overflow-auto">
            <div id="chat-page" class="max-w-3xl mx-auto">
                <div class="bg-white rounded-2xl shadow-xl overflow-hidden">
                    <div class="bg-gradient-to-r from-primary to-secondary px-6 py-4">
                        <h2 class="text-xl font-bold text-white">💬 招生咨询</h2>
                        <p class="text-white/80 text-sm">基于 LangGraph 的多智能体协同系统</p>
                    </div>
                    <div id="chat-messages" class="h-96 overflow-y-auto p-4 space-y-4"></div>
                    <div class="p-4 border-t flex gap-3">
                        <input id="chat-input" type="text" placeholder="例如：2025年江苏物理类计算机专业最低分多少？" 
                               class="flex-1 px-4 py-3 rounded-full border-2 border-gray-200 focus:border-primary focus:outline-none"/>
                        <button id="send-btn" class="px-6 py-3 bg-gradient-to-r from-primary to-secondary text-white rounded-full font-medium hover:opacity-90 transition">
                            发送
                        </button>
                    </div>
                </div>
            </div>

            <div id="planning-page" class="max-w-5xl mx-auto hidden">
                <div class="bg-white rounded-2xl shadow-xl overflow-hidden">
                    <div class="bg-gradient-to-r from-primary to-secondary px-6 py-4">
                        <h2 class="text-xl font-bold text-white">📚 学习规划（对抗式）</h2>
                        <p class="text-white/80 text-sm">多智能体协同学习计划生成系统</p>
                    </div>
                    
                    <div class="bg-blue-50 m-4 p-4 rounded-xl">
                        <h3 class="font-bold text-blue-800 mb-2">🔄 工作流程说明</h3>
                        <ol class="text-sm text-blue-700 space-y-1">
                            <li><strong>起草者 (Drafter)</strong> - 根据需求生成学习计划</li>
                            <li><strong>学术审查员</strong> - 评估计划的科学性和可行性</li>
                            <li><strong>情绪审查员</strong> - 评估计划的心理负担和激励性</li>
                            <li><strong>共识检查</strong> - 双票通过才能输出，否则打回重写</li>
                            <li><strong>人工介入 (HIL)</strong> - 您可以审核、编辑或要求重写计划</li>
                        </ol>
                    </div>

                    <div class="p-4">
                        <div class="grid grid-cols-3 gap-4">
                            <div class="col-span-2">
                                <textarea id="planning-input" placeholder="例如:我是2025届高考考生,理科,目标分数600分,想报考计算机专业,请帮我制定复习计划"
                                          class="w-full h-32 px-4 py-3 border-2 border-gray-200 rounded-xl focus:border-primary focus:outline-none resize-none"></textarea>
                                <div class="flex gap-2 mt-2">
                                    <button id="start-planning-btn" class="flex-1 py-3 bg-gradient-to-r from-primary to-secondary text-white rounded-xl font-medium hover:opacity-90 transition">
                                        🚀 开始规划
                                    </button>
                                    <button id="clear-planning-btn" class="px-6 py-3 bg-gray-200 text-gray-700 rounded-xl font-medium hover:bg-gray-300 transition">
                                        🗑️ 清空
                                    </button>
                                </div>
                            </div>

                            <div class="bg-gray-50 rounded-xl p-4">
                                <h3 class="font-bold text-gray-800 mb-3">⚙️ 当前状态</h3>
                                <div id="planning-status" class="text-green-600 font-medium">📋 等待开始规划</div>
                                <button id="download-plan-btn" class="w-full mt-4 py-2 bg-gray-200 text-gray-700 rounded-lg font-medium hover:bg-gray-300 transition disabled:opacity-50 disabled:cursor-not-allowed" disabled>
                                    📥 下载计划
                                </button>
                            </div>
                        </div>

                        <div id="planning-progress" class="mt-4 hidden">
                            <div class="bg-blue-50 border border-blue-200 rounded-lg p-4">
                                <div class="flex items-center gap-2">
                                    <div class="w-3 h-3 bg-blue-500 rounded-full animate-pulse"></div>
                                    <span class="text-blue-700">对抗式规划进行中...</span>
                                </div>
                                <div id="planning-steps" class="mt-2 text-sm space-y-1"></div>
                            </div>
                        </div>

                        <div id="plan-draft-container" class="mt-4 hidden">
                            <h3 class="font-bold text-gray-800 mb-2">📝 当前计划草稿</h3>
                            <div id="plan-draft-content" class="plan-display"></div>

                            <div class="mt-4 bg-gray-50 rounded-xl p-4">
                                <h3 class="font-bold text-gray-800 mb-3">👤 人工介入 (Human-in-the-Loop)</h3>
                                <p class="text-sm text-gray-600 mb-3">请审核以上学习计划，选择您的操作：</p>
                                <div class="grid grid-cols-2 gap-3">
                                    <button id="approve-btn" class="py-2 bg-green-500 text-white rounded-lg font-medium hover:bg-green-600 transition">
                                        ✅ 确认通过
                                    </button>
                                    <button id="revise-full-btn" class="py-2 bg-red-500 text-white rounded-lg font-medium hover:bg-red-600 transition">
                                        🔄 完全重写
                                    </button>
                                </div>
                                <div class="mt-4 border-t pt-4">
                                    <h4 class="font-medium text-gray-800 mb-2">✏️ 直接编辑计划</h4>
                                    <textarea id="edited-plan" class="w-full h-40 px-4 py-3 border-2 border-gray-200 rounded-xl focus:border-primary focus:outline-none resize-none"></textarea>
                                    <button id="save-edit-btn" class="mt-2 py-2 bg-primary text-white rounded-lg font-medium hover:bg-opacity-90 transition">
                                        💾 保存编辑
                                    </button>
                                </div>
                            </div>
                        </div>

                        <div id="final-plan-container" class="mt-4 hidden">
                            <h3 class="font-bold text-gray-800 mb-2">🎉 最终学习计划</h3>
                            <div id="final-plan-content" class="plan-display"></div>
                            <button id="download-final-btn" class="mt-4 py-3 bg-gradient-to-r from-primary to-secondary text-white rounded-xl font-medium hover:opacity-90 transition">
                                📥 下载计划 (Markdown)
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </main>
    </div>

    <script>
        let sessionId = localStorage.getItem('session_id') || 'session_' + Math.random().toString(36).substr(2, 9);
        localStorage.setItem('session_id', sessionId);

        function toggleSidebar() {
            const sidebar = document.getElementById('sidebar');
            const toggleBtn = document.getElementById('sidebar-toggle');
            
            sidebar.classList.toggle('sidebar-collapsed');
            sidebar.classList.toggle('sidebar-expanded');
            toggleBtn.classList.toggle('collapsed');
            
            if (sidebar.classList.contains('sidebar-expanded')) {
                toggleBtn.innerHTML = '&lt;&lt;';
            } else {
                toggleBtn.innerHTML = '&gt;&gt;';
            }
        }

        document.getElementById('chat-messages').innerHTML = `
            <div class="flex justify-start">
                <div class="bg-gray-100 rounded-2xl rounded-tl-none px-4 py-3 max-w-[85%]">
                    你好呀！我是中北学院专属招生助手。你可以问我历年分数线、转专业政策，或者专业介绍哦！
                </div>
            </div>
        `;

        document.getElementById('chat-btn').addEventListener('click', () => {
            document.getElementById('chat-page').classList.remove('hidden');
            document.getElementById('planning-page').classList.add('hidden');
            document.getElementById('chat-btn').classList.add('active');
            document.getElementById('planning-btn').classList.remove('active');
        });

        document.getElementById('planning-btn').addEventListener('click', () => {
            document.getElementById('chat-page').classList.add('hidden');
            document.getElementById('planning-page').classList.remove('hidden');
            document.getElementById('planning-btn').classList.add('active');
            document.getElementById('chat-btn').classList.remove('active');
        });

        document.getElementById('send-btn').addEventListener('click', sendMessage);
        document.getElementById('chat-input').addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage();
        });

        async function sendMessage() {
            const input = document.getElementById('chat-input');
            const content = input.value.trim();
            if (!content) return;

            const messagesContainer = document.getElementById('chat-messages');
            
            const userDiv = document.createElement('div');
            userDiv.className = 'flex justify-end';
            userDiv.innerHTML = `<div class="bg-gradient-to-r from-primary to-secondary text-white rounded-2xl rounded-tr-none px-4 py-3 max-w-[85%]">${content}</div>`;
            messagesContainer.appendChild(userDiv);
            input.value = '';

            const assistantDiv = document.createElement('div');
            assistantDiv.className = 'flex justify-start';
            // 拓宽了最大宽度，并添加了 overflow-x-auto 以适配表格
            assistantDiv.innerHTML = '<div class="bg-gray-100 rounded-2xl rounded-tl-none px-4 py-3 max-w-[85%] overflow-x-auto"><span class="typing-indicator"><span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span></span></div>';
            messagesContainer.appendChild(assistantDiv);
            messagesContainer.scrollTop = messagesContainer.scrollHeight;

            try {
                const response = await fetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ messages: [{ role: 'user', content }], session_id: sessionId })
                });

                if (!response.ok) throw new Error('请求失败');

                const data = await response.json();
                
                // 使用 marked.parse 渲染 Markdown，包裹在 markdown-body 中
                assistantDiv.querySelector('div').innerHTML = `<div class="markdown-body">${marked.parse(data.response)}</div>`;
                messagesContainer.scrollTop = messagesContainer.scrollHeight;
            } catch (error) {
                assistantDiv.querySelector('div').className = 'bg-red-100 text-red-700 rounded-2xl rounded-tl-none px-4 py-3 max-w-[85%]';
                assistantDiv.querySelector('div').textContent = '抱歉，服务暂时不可用，请稍后重试。错误: ' + error.message;
            }
        }

        // 学习规划功能
        document.getElementById('start-planning-btn').addEventListener('click', startPlanning);
        document.getElementById('clear-planning-btn').addEventListener('click', clearPlanning);
        document.getElementById('approve-btn').addEventListener('click', approvePlan);
        document.getElementById('revise-full-btn').addEventListener('click', reviseFull);
        document.getElementById('save-edit-btn').addEventListener('click', saveEdit);
        document.getElementById('download-plan-btn').addEventListener('click', downloadPlan);
        document.getElementById('download-final-btn').addEventListener('click', downloadFinalPlan);

        async function startPlanning() {
            const userInput = document.getElementById('planning-input').value.trim();
            if (!userInput) {
                alert('请输入您的学习需求');
                return;
            }

            document.getElementById('planning-progress').style.display = 'block';
            document.getElementById('plan-draft-container').style.display = 'none';
            document.getElementById('final-plan-container').style.display = 'none';
            document.getElementById('planning-status').textContent = '🔄 正在生成学习计划...';

            try {
                const response = await fetch('/api/planning', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ user_input: userInput, session_id: sessionId })
                });
                const result = await response.json();
                
                if (result.success) {
                    document.getElementById('plan-draft-content').textContent = result.plan_draft;
                    document.getElementById('edited-plan').value = result.plan_draft;
                    document.getElementById('plan-draft-container').style.display = 'block';
                    document.getElementById('planning-status').textContent = '✅ 计划生成完成，等待审核';
                    document.getElementById('download-plan-btn').disabled = false;
                } else {
                    alert('生成计划失败: ' + result.error);
                    document.getElementById('planning-status').textContent = '❌ 生成失败';
                }
            } catch (e) {
                alert('规划失败: ' + e.message);
                document.getElementById('planning-status').textContent = '❌ 生成失败';
            } finally {
                document.getElementById('planning-progress').style.display = 'none';
            }
        }

        function approvePlan() {
            const plan = document.getElementById('plan-draft-content').textContent;
            document.getElementById('final-plan-content').textContent = plan;
            document.getElementById('final-plan-container').style.display = 'block';
            document.getElementById('plan-draft-container').style.display = 'none';
            document.getElementById('planning-status').textContent = '🎉 计划已确认通过';
        }

        function reviseFull() {
            document.getElementById('plan-draft-container').style.display = 'none';
            document.getElementById('planning-status').textContent = '📋 等待重新规划';
            document.getElementById('download-plan-btn').disabled = true;
        }

        function saveEdit() {
            const editedPlan = document.getElementById('edited-plan').value.trim();
            if (!editedPlan) {
                alert('请输入修改后的计划内容');
                return;
            }
            document.getElementById('plan-draft-content').textContent = editedPlan;
            alert('计划已保存！');
        }

        function downloadPlan() {
            const content = document.getElementById('plan-draft-content').textContent;
            downloadFile(content, '学习计划草稿.md');
        }

        function downloadFinalPlan() {
            const content = document.getElementById('final-plan-content').textContent;
            downloadFile(content, '学习计划.md');
        }

        function downloadFile(content, filename) {
            const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }

        function clearPlanning() {
            document.getElementById('planning-input').value = '';
            document.getElementById('plan-draft-container').style.display = 'none';
            document.getElementById('final-plan-container').style.display = 'none';
            document.getElementById('planning-status').textContent = '📋 等待开始规划';
            document.getElementById('download-plan-btn').disabled = true;
        }
    </script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def get_index():
    return FRONTEND_HTML

@app.post("/api/chat")
async def chat(request: ChatRequest):
    session = get_session(request.session_id or str(uuid4()))
    
    langchain_messages = []
    for msg in session["messages"]:
        if msg["role"] == "user":
            langchain_messages.append(HumanMessage(content=msg["content"]))
        else:
            langchain_messages.append(AIMessage(content=msg["content"]))
    
    for msg in request.messages:
        langchain_messages.append(HumanMessage(content=msg.content))
    
    try:
        result = chat_app.invoke({"messages": langchain_messages})
        final_messages = result.get("messages", [])
        
        if final_messages:
            last_message = final_messages[-1]
            response_content = last_message.content if hasattr(last_message, 'content') else str(last_message)
        else:
            response_content = "抱歉，我无法回答这个问题。"
        
        session["messages"].append({"role": "user", "content": request.messages[-1].content})
        session["messages"].append({"role": "assistant", "content": response_content})
        
        return {"response": response_content}
    
    except Exception as e:
        print(f"Error in chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/planning")
async def planning(request: PlanningRequest):
    session = get_session(request.session_id or str(uuid4()))
    
    if not request.user_input.strip():
        raise HTTPException(status_code=400, detail="请输入学习需求")
    
    session["planning_messages"] = [{"role": "user", "content": request.user_input}]
    session["plan_awaiting_approval"] = False
    session["final_plan"] = None
    session["plan_draft"] = None
    
    plan_content = ""
    current_draft = ""
    
    try:
        langchain_messages = [HumanMessage(content=request.user_input)]
        for event in planning_app.stream({"messages": langchain_messages}):
            for node_name, node_state in event.items():
                if node_name == "drafter" and node_state.get("current_plan"):
                    current_draft = node_state["current_plan"]
                elif node_name == "plan_output" and node_state.get("final_plan"):
                    plan_content = node_state["final_plan"]
        
        session["plan_draft"] = current_draft if current_draft else plan_content
        session["plan_awaiting_approval"] = True
        
        return {"success": True, "plan_draft": session["plan_draft"]}
    
    except Exception as e:
        print(f"Planning error: {e}")
        return {"success": False, "error": str(e)}

@app.post("/api/planning/action")
async def planning_action(request: PlanActionRequest):
    session = get_session(request.session_id)
    
    if request.action == "approve":
        session["final_plan"] = session["plan_draft"]
        session["plan_awaiting_approval"] = False
    elif request.action == "revise_full":
        session["plan_draft"] = None
        session["plan_awaiting_approval"] = False
    elif request.action == "save_edit" and request.edited_plan:
        session["final_plan"] = request.edited_plan
        session["plan_awaiting_approval"] = False
    
    return {"success": True}

@app.post("/api/planning/clear")
async def planning_clear(request: ClearRequest):
    session = get_session(request.session_id)
    session["planning_messages"] = []
    session["final_plan"] = None
    session["plan_awaiting_approval"] = False
    session["plan_draft"] = None
    return {"success": True}

@app.get("/api/planning/state")
async def planning_state(session_id: str):
    session = get_session(session_id)
    return {
        "plan_draft": session["plan_draft"],
        "final_plan": session["final_plan"],
        "plan_awaiting_approval": session["plan_awaiting_approval"]
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=9999)