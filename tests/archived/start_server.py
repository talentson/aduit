"""
简单的服务器启动脚本
"""
import os
import sys

# 添加项目根目录到Python路径
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)

# 切换到项目根目录
os.chdir(PROJECT_ROOT)

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

# 导入应用
from app.main import app
import uvicorn

if __name__ == "__main__":
    # 获取端口配置
    from app.core.settings import settings
    
    print(f"启动审计工作平台...")
    print(f"服务地址: http://localhost:{settings.PORT}")
    print(f"API文档: http://localhost:{settings.PORT}/docs")
    print(f"健康检查: http://localhost:{settings.PORT}/health")
    
    # 启动服务
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=settings.PORT,
        log_level="info",
        access_log=True
    )
