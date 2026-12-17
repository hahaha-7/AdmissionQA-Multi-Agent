import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek

project_dir = Path(__file__).resolve().parents[2]
load_dotenv(project_dir / ".env", override=True)

api_key = os.getenv("DEEPSEEK_API_KEY")
if not api_key:
    try:
        import streamlit as st
        api_key = st.secrets.get("DEEPSEEK_API_KEY")
    except Exception:
        pass
if not api_key:
    raise ValueError("请在项目 .env 中配置 DEEPSEEK_API_KEY")

llm = ChatDeepSeek(
    model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro"),
    api_key=api_key,
    api_base=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    temperature=0,
    max_tokens=2048,
    timeout=60,
    max_retries=0,
    extra_body={"thinking": {"type": "disabled"}},
)
