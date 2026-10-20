#!/usr/bin/env python3
"""
Ollama 本地环境全面检测
"""
import json
import os
import subprocess
import sys

# 常见Ollama安装路径
OLLAMA_PATHS = [
    r"C:\Program Files\Ollama\ollama.exe",
    r"C:\Program Files (x86)\Ollama\ollama.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"),
    r"E:\Ollama\ollama.exe",
    r"D:\Ollama\ollama.exe",
    r"C:\ollama\ollama.exe",
    os.path.join(os.environ.get("USERPROFILE", ""), "AppData\\Local\\Programs\\Ollama\\ollama.exe"),
]

def find_ollama():
    """查找Ollama可执行文件"""
    # 检查PATH
    result = subprocess.run(["where", "ollama"], capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.strip().split("\n")[0]

    # 检查常见路径
    for path in OLLAMA_PATHS:
        if os.path.exists(path):
            return path

    return None

def check_ollama_status(ollama_path):
    """检查Ollama服务状态"""
    try:
        result = subprocess.run(
            [ollama_path, "ps"],
            capture_output=True, text=True, timeout=10
        )
        if "RUNNING" in result.stdout:
            lines = result.stdout.strip().split("\n")
            running = [ln.split()[0] for ln in lines[1:] if "RUNNING" in ln]
            return "running", running
        return "stopped", []
    except Exception:
        # E722→except Exception（Task 5）：原裸 except 会把 Ctrl-C/SystemExit 也吞掉；
        # 本函数是"探测 ollama 状态"，只应吞运行时故障，收不到结果时已返回 unknown/[]。
        return "unknown", []

def get_model_info(ollama_path, model_name):
    """获取模型详细信息"""
    try:
        result = subprocess.run(
            [ollama_path, "show", model_name, "--format", "json"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return json.loads(result.stdout)
    except Exception:
        pass
    return None

def main():
    print("=" * 60)
    print("  Ollama 环境全面检测")
    print("=" * 60)

    # 查找Ollama
    ollama = find_ollama()
    if ollama:
        print(f"\n  Ollama 路径: {ollama}")
    else:
        print(f"\n  {chr(27)}[91mOllama 未安装或不在 PATH 中{chr(27)}[0m")
        print("\n  请选择安装方式:")
        print("  1. 下载安装: https://ollama.com/download")
        print("  2. Docker运行: docker run -d -v ollama:/root/.ollama -p 11434:11434 ollama/ollama")
        print()
        print("  安装后运行: ollama serve")
        return 1

    # 检查服务状态
    status, running_models = check_ollama_status(ollama)
    print(f"  服务状态: {status}")

    if running_models:
        print(f"  运行中模型: {', '.join(running_models)}")

    # 获取已安装模型列表
    print("\n" + "-" * 60)
    print("  已安装模型:")
    try:
        result = subprocess.run(
            [ollama, "list", "--format", "json"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            models = json.loads(result.stdout)
            if not models:
                print("  (无模型，请先拉取模型)")
            for m in models:
                name = m.get("name", "unknown")
                size = m.get("size", 0)
                try:
                    size_mb = int(size) / (1024 * 1024)
                    size_str = f"{size_mb:.0f}MB"
                except Exception:
                    size_str = size

                info = get_model_info(ollama, name)
                family = info.get("model_info", {}).get("family", "?") if info else "?"
                mod = info.get("model_info", {}).get("general.architecture", "?") if info else "?"
                is_running = name in running_models

                print(f"  - {name:<35} {size_str:>8}  {family:<10} {mod:<10} {'RUNNING' if is_running else ''}")

                # 检查是否支持多模态
                if info:
                    mm = info.get("model_info", {}).get("general.multi_modal_pipeline", "")
                    if mm:
                        print(f"    {chr(27)}[92m✓ 支持多模态 (pipeline: {mm}){chr(27)}[0m")
    except Exception:
        pass

    # 推荐操作
    print("\n" + "-" * 60)
    print("  推荐操作:")
    print()

    # 检查是否有支持图像的模型
    has_vision = False
    try:
        result = subprocess.run(
            [ollama, "list", "--format", "json"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            models = json.loads(result.stdout)
            for m in models:
                name = m.get("name", "")
                info = get_model_info(ollama, name)
                if info:
                    mm = info.get("model_info", {}).get("general.multi_modal_pipeline", "")
                    if mm:
                        has_vision = True
                        print(f"  {chr(27)}[92m✓ {name} 支持图像输入{chr(27)}[0m")
    except Exception:
        pass

    if not has_vision:
        print(f"  {chr(27)}[93m⚠ 当前模型不支持图像输入{chr(27)}[0m")
        print("  建议拉取支持图像的模型:")
        print("    ollama pull llava")
        print("    ollama pull llava-llama3")
        print("    ollama pull minicpm-v")
        print("    ollama pull cogvlm")

    print()
    print("  如需使用当前模型进行文字处理，图像输入功能将被跳过")
    return 0

if __name__ == "__main__":
    sys.exit(main())
