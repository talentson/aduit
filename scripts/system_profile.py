#!/usr/bin/env python3
"""系统资源分析"""
import os, sys, ctypes, subprocess, platform

def get_memory_gb():
    try:
        if sys.platform == "win32":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong)]
            ms = MEMORYSTATUSEX(dwLength=ctypes.sizeof(MEMORYSTATUSEX))
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return round(ms.ullTotalPhys / (1024**3), 1)
    except:
        pass
    return None

mem = get_memory_gb()
cores = os.cpu_count()
print(f"【本地环境】内存: {mem}GB, CPU核心: {cores}")
print(f"无GPU, 无Ollama, 无Docker")

if mem and mem < 16:
    print("\n>>> 推荐 dev-light 配置 (低内存模式)")
    print("  - MockLLMService (不加载实际模型)")
    print("  - all-MiniLM-L6-v2 嵌入模型 (~90MB)")
    print("  - 禁用Reranking, 关闭Ollama")
    print("  - FAISS nlist=32, SQLite替代PostgreSQL")
else:
    print("使用 dev 配置")