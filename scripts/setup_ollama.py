#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ollama安装和配置脚本

功能：
- 检测操作系统
- 下载并安装Ollama
- 拉取Qwen3 8B模型
- 配置环境变量

v4.0.0 新增
"""

import os
import sys
import platform
import subprocess
import urllib.request
import tempfile
from pathlib import Path


class Colors:
    """终端颜色"""
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


def print_step(message: str, status: str = "info"):
    """打印步骤信息"""
    icons = {
        "info": f"{Colors.BLUE}ℹ{Colors.END}",
        "ok": f"{Colors.GREEN}✓{Colors.END}",
        "warn": f"{Colors.YELLOW}⚠{Colors.END}",
        "error": f"{Colors.RED}✗{Colors.END}",
        "progress": f"{Colors.BLUE}●{Colors.END}",
    }
    icon = icons.get(status, "•")
    print(f"  {icon} {message}")


def get_system_info() -> dict:
    """获取系统信息"""
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
    }


def check_ollama_installed() -> bool:
    """检查Ollama是否已安装"""
    try:
        result = subprocess.run(
            ["ollama", "--version"],
            capture_output=True,
            text=True
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False


def install_ollama_windows():
    """Windows系统安装Ollama"""
    print_step("正在下载Ollama安装程序...", "progress")

    # Ollama Windows下载地址
    download_url = "https://ollama.com/download/OllamaSetup.exe"

    try:
        # 下载到临时目录
        temp_dir = tempfile.gettempdir()
        installer_path = os.path.join(temp_dir, "OllamaSetup.exe")

        print_step(f"下载地址: {download_url}", "info")
        print_step("请稍候，正在下载...", "info")

        urllib.request.urlretrieve(download_url, installer_path)

        print_step("下载完成，正在启动安装程序...", "ok")
        print_step("请在弹出的安装窗口中完成安装", "warn")

        # 运行安装程序
        subprocess.run([installer_path], check=True)

        return True

    except Exception as e:
        print_step(f"下载失败: {e}", "error")
        print_step("请手动下载安装: https://ollama.com/download", "info")
        return False


def install_ollama_linux():
    """Linux系统安装Ollama"""
    print_step("正在安装Ollama...", "progress")

    try:
        # 使用官方安装脚本
        install_script = "curl -fsSL https://ollama.com/install.sh | sh"

        result = subprocess.run(
            install_script,
            shell=True,
            executable="/bin/bash"
        )

        if result.returncode == 0:
            print_step("Ollama安装成功", "ok")
            return True
        else:
            print_step("安装失败", "error")
            return False

    except Exception as e:
        print_step(f"安装失败: {e}", "error")
        return False


def install_ollama_mac():
    """macOS系统安装Ollama"""
    print_step("正在检查Homebrew...", "progress")

    try:
        # 检查是否安装了Homebrew
        result = subprocess.run(["brew", "--version"], capture_output=True)

        if result.returncode == 0:
            print_step("使用Homebrew安装Ollama...", "progress")
            result = subprocess.run(["brew", "install", "ollama"])
            return result.returncode == 0
        else:
            print_step("未检测到Homebrew", "warn")
            print_step("请手动下载安装: https://ollama.com/download", "info")
            return False

    except FileNotFoundError:
        print_step("未检测到Homebrew", "warn")
        print_step("请手动下载安装: https://ollama.com/download", "info")
        return False


def install_ollama():
    """安装Ollama"""
    system_info = get_system_info()
    system = system_info["system"]

    print_step(f"检测到系统: {system}", "info")

    if system == "Windows":
        return install_ollama_windows()
    elif system == "Linux":
        return install_ollama_linux()
    elif system == "Darwin":
        return install_ollama_mac()
    else:
        print_step(f"不支持的系统: {system}", "error")
        return False


def pull_model(model_name: str = "qwen3:8b"):
    """拉取模型"""
    print_step(f"正在拉取模型: {model_name}", "progress")
    print_step("模型大小约4.7GB，请耐心等待...", "info")

    try:
        # 使用ollama pull命令
        process = subprocess.Popen(
            ["ollama", "pull", model_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )

        # 实时显示进度
        for line in process.stdout:
            print(f"    {line.strip()}")

        process.wait()

        if process.returncode == 0:
            print_step(f"模型 {model_name} 拉取成功", "ok")
            return True
        else:
            print_step("模型拉取失败", "error")
            return False

    except Exception as e:
        print_step(f"模型拉取失败: {e}", "error")
        return False


def start_ollama_service():
    """启动Ollama服务"""
    print_step("正在启动Ollama服务...", "progress")

    try:
        system = platform.system()

        if system == "Windows":
            # Windows: 后台启动
            subprocess.Popen(
                ["ollama", "serve"],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        else:
            # Linux/macOS: 后台启动
            subprocess.Popen(
                ["ollama", "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

        print_step("Ollama服务已启动", "ok")
        return True

    except Exception as e:
        print_step(f"启动服务失败: {e}", "error")
        return False


def verify_installation():
    """验证安装"""
    print_step("验证安装...", "progress")

    import time
    import requests

    # 等待服务启动
    for i in range(10):
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            if response.status_code == 200:
                print_step("Ollama服务运行正常", "ok")

                # 检查模型
                models = response.json().get("models", [])
                model_names = [m.get("name") for m in models]

                if any("qwen" in name.lower() for name in model_names):
                    print_step("Qwen模型已安装", "ok")
                else:
                    print_step("Qwen模型未安装", "warn")

                return True
        except:
            time.sleep(1)

    print_step("Ollama服务未响应", "error")
    return False


def main():
    """主函数"""
    print("\n" + "=" * 60)
    print(f"{Colors.BOLD}Ollama 安装配置工具{Colors.END}")
    print("=" * 60)
    print()

    # 显示系统信息
    system_info = get_system_info()
    print_step(f"操作系统: {system_info['system']}", "info")
    print_step(f"架构: {system_info['machine']}", "info")
    print_step(f"Python: {system_info['python']}", "info")
    print()

    # 检查是否已安装
    if check_ollama_installed():
        print_step("Ollama已安装", "ok")
    else:
        print_step("Ollama未安装", "warn")
        print()

        # 安装Ollama
        if install_ollama():
            print_step("Ollama安装完成", "ok")
        else:
            print_step("Ollama安装失败，请手动安装", "error")
            print_step("下载地址: https://ollama.com/download", "info")
            return

    print()

    # 启动服务
    start_ollama_service()

    print()

    # 拉取模型
    print_step("是否拉取Qwen3 8B模型？(推荐)", "info")
    try:
        response = input("  输入 y 确认，其他键跳过: ").strip().lower()
        if response == 'y':
            pull_model("qwen3:8b")
    except:
        # 非交互模式，自动拉取
        pull_model("qwen3:8b")

    print()

    # 验证安装
    verify_installation()

    print()
    print("=" * 60)
    print("安装配置完成！")
    print("=" * 60)
    print()
    print("常用命令:")
    print("  ollama list          # 查看已安装模型")
    print("  ollama pull <model>  # 拉取模型")
    print("  ollama run <model>   # 运行模型")
    print("  ollama serve         # 启动服务")
    print()


if __name__ == "__main__":
    main()
