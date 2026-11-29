"""离线测试配置：给外部服务填上假的环境变量，让模块可以导入；测试里不会真正访问它们。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for k, v in {
    "OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "http://127.0.0.1:9/v1", "LLM_QWEN_MAX": "test-model",
    "TAVILY_API_KEY": "tvly-test", "RAGFLOW_API_URL": "http://127.0.0.1:9", "RAGFLOW_API_KEY": "test",
    "MYSQL_USER": "u", "MYSQL_PASSWORD": "p", "MYSQL_DATABASE": "d",
}.items():
    os.environ.setdefault(k, v)
