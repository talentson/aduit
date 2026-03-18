from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
from fastapi import Body
from pathlib import Path
import os
import warnings
os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')

warnings.filterwarnings("ignore", category=UserWarning, module="pydantic._internal._fields")

from pathlib import Path

from app.api import routes_optimized as routes
from app.api import knowledge
from app.api import importer
from app.api import web_search
from app.api import ai_assistant

app = FastAPI(
    title="审计问题智能分析系统 V1.0", 
    description="AI辅助审计系统 - 支持文档解析、智能分析、法规查询、取证单/底稿/报告自动生成",
    version="1.0.0",
    # 调整文件上传大小限制至1G
    openapi_url="/api/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 配置请求体大小限制
app.max_request_size = 1024 * 1024 * 1024  # 1GB

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

app.include_router(routes.router)
app.include_router(knowledge.router, prefix="/api", tags=["知识库"])
app.include_router(importer.router, prefix="/api", tags=["知识导入"])
app.include_router(web_search.router, prefix="/api", tags=["全网搜索"])
app.include_router(ai_assistant.router, prefix="/api", tags=["AI助手"])

@app.get("/", response_class=HTMLResponse)
async def home():
    return templates.TemplateResponse("index.html", {"request": {}})

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": "1.0.0",
        "project": "审计问题智能分析系统",
        "features": {
            "ocr": True,
            "ai_analysis": True,
            "evidence_extraction": True,
            "working_paper_generation": True,
            "report_generation": True,
            "llm_providers": ["openai", "deepseek", "moonshot", "baidu", "alibaba", "ollama"],
            "knowledge_base": "5921 audit rules loaded"
        }
    }

if __name__ == "__main__":
    import subprocess
    import sys
    # 使用当前Python解释器，避免硬编码路径
    python_exe = sys.executable
    subprocess.run([python_exe, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"])
