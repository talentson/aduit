#!/usr/bin/env python
"""
快速启动后端服务 - 跳过AI模型加载
"""
import os
import sys

# 设置环境变量，跳过AI模型加载
os.environ['SKIP_AI_MODELS'] = 'true'

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=4080,
        reload=True,
        log_level="info"
    )
