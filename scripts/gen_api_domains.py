#!/usr/bin/env python3
"""API 域清单生成器 - 扫描 FastAPI 路由并生成 Markdown 文档。

功能：
  - 解析 app/api/v1/router.py 中的 include_router 调用
  - 扫描 app/api/*.py 中的 @router.{method}(path) 装饰器
  - 生成 Markdown 格式的 API 域清单

用法：
  python scripts/gen_api_domains.py
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path
from typing import NamedTuple


class RouteModule(NamedTuple):
    """路由模块信息"""
    module_path: str
    router_var: str
    prefix: str
    tag: str


class Endpoint(NamedTuple):
    """API 端点信息"""
    method: str
    path: str
    summary: str | None = None


def parse_router_registry(router_file: Path) -> list[RouteModule]:
    """解析 router.py 中的路由模块注册信息。"""
    if not router_file.exists():
        raise FileNotFoundError(f"Router 文件不存在: {router_file}")
    
    content = router_file.read_text(encoding="utf-8")
    
    # 匹配 _route_modules 列表中的元组
    # 格式: ("app.api.health", "router", "/health", "健康检查"),
    pattern = r'\(\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]*)",\s*"([^"]*)"\s*\)'
    
    modules = []
    for match in re.finditer(pattern, content):
        module_path, router_var, prefix, tag = match.groups()
        modules.append(RouteModule(module_path, router_var, prefix, tag))
    
    return modules


def extract_endpoints(api_file: Path) -> list[Endpoint]:
    """从 API 文件中提取所有 @router.{method}(path) 装饰器。"""
    if not api_file.exists():
        return []
    
    content = api_file.read_text(encoding="utf-8")
    
    # 匹配 @router.{method}(path, ...) 装饰器
    # 支持: @router.get("/path"), @router.post("/path", summary="...")
    pattern = r'@router\.(get|post|put|delete|patch|options|head)\(\s*"([^"]+)"'
    
    endpoints = []
    for match in re.finditer(pattern, content, re.IGNORECASE):
        method = match.group(1).upper()
        path = match.group(2)
        
        # 尝试提取 summary（如果存在）
        summary = None
        # 查找同一行或下一行的 summary 参数
        line_start = content.rfind('\n', 0, match.start()) + 1
        line_end = content.find('\n', match.end())
        decorator_line = content[line_start:line_end]
        
        summary_match = re.search(r'summary\s*=\s*"([^"]+)"', decorator_line)
        if summary_match:
            summary = summary_match.group(1)
        
        endpoints.append(Endpoint(method, path, summary))
    
    return endpoints


def generate_markdown(modules: list[RouteModule], project_root: Path) -> str:
    """生成 Markdown 格式的 API 域清单。"""
    lines = [
        "# API 域清单",
        "",
        "> 本文档由 `scripts/gen_api_domains.py` 自动生成，请勿手动编辑。",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "---",
        "",
    ]
    
    # 统计信息
    total_domains = len(modules)
    total_endpoints = 0
    
    # 按域生成文档
    for module in modules:
        # 将模块路径转换为文件路径
        # app.api.health -> app/api/health.py
        file_path = project_root / module.module_path.replace(".", "/")
        file_path = file_path.with_suffix(".py")
        
        endpoints = extract_endpoints(file_path)
        total_endpoints += len(endpoints)
        
        # 域标题
        lines.append(f"## {module.tag} ({module.prefix})")
        lines.append("")
        lines.append(f"**模块**: `{module.module_path}`")
        lines.append("")
        lines.append(f"**前缀**: `{module.prefix}`")
        lines.append("")
        
        if not endpoints:
            lines.append("*未找到端点定义*")
            lines.append("")
            continue
        
        # 端点表格
        lines.append("| 方法 | 路径 | 说明 |")
        lines.append("|------|------|------|")
        
        for endpoint in endpoints:
            full_path = module.prefix + endpoint.path
            summary = endpoint.summary or "-"
            lines.append(f"| `{endpoint.method}` | `{full_path}` | {summary} |")
        
        lines.append("")
    
    # 添加统计摘要（插入到头部之后、域内容之前）
    lines.insert(8, f"**统计**: 共 {total_domains} 个 API 域，{total_endpoints} 个端点")
    lines.insert(9, "")
    
    return "\n".join(lines)


def main():
    """主函数"""
    # Windows 控制台默认 cp936(gbk)，本脚本要打印 CJK 路径与 ✓ 等字符，
    # 直接 print 会抛 UnicodeEncodeError —— 文件其实已经写好了，却因为最后一行
    # 日志失败而返回非零，看起来像"生成失败"。
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    project_root = Path(__file__).parent.parent
    router_file = project_root / "app" / "api" / "v1" / "router.py"
    output_file = project_root / "docs" / "API_DOMAINS.md"
    
    print(f"解析路由注册表: {router_file}")
    modules = parse_router_registry(router_file)
    print(f"找到 {len(modules)} 个路由模块")
    
    print("生成 API 域清单...")
    markdown = generate_markdown(modules, project_root)
    
    # 确保输出目录存在
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # 写入文件
    output_file.write_text(markdown, encoding="utf-8")
    print(f"✓ 已生成: {output_file}")
    
    # 统计信息
    total_endpoints = sum(
        len(extract_endpoints(
            (project_root / m.module_path.replace(".", "/")).with_suffix(".py")
        ))
        for m in modules
    )
    print(f"✓ 共 {len(modules)} 个域，{total_endpoints} 个端点")


if __name__ == "__main__":
    main()
