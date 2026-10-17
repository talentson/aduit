#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
资源索引生成脚本
遍历资源收集目录，生成 resources_index.json 索引文件
包含文件路径、大小、修改时间等信息
"""

import os
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any


def get_file_info(file_path: Path, base_path: Path) -> Dict[str, Any]:
    """获取文件详细信息"""
    try:
        stat = file_path.stat()
        return {
            "path": str(file_path.relative_to(base_path)),
            "name": file_path.name,
            "extension": file_path.suffix.lower(),
            "size_bytes": stat.st_size,
            "size_human": format_size(stat.st_size),
            "modified_time": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "created_time": datetime.fromtimestamp(stat.st_ctime).isoformat(),
        }
    except Exception as e:
        print(f"警告: 无法获取文件信息 {file_path}: {e}")
        return None


def format_size(size_bytes: int) -> str:
    """将字节大小转换为人类可读格式"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} TB"


def scan_directory(base_path: Path) -> Dict[str, Any]:
    """扫描目录并生成索引"""
    index = {
        "generated_at": datetime.now().isoformat(),
        "base_directory": str(base_path),
        "total_files": 0,
        "total_size_bytes": 0,
        "total_size_human": "",
        "file_types": {},
        "categories": {},
        "files": []
    }
    
    if not base_path.exists():
        print(f"错误: 目录不存在 {base_path}")
        return index
    
    print(f"开始扫描目录: {base_path}")
    
    for file_path in base_path.rglob('*'):
        if file_path.is_file() and file_path.name != 'resources_index.json':
            file_info = get_file_info(file_path, base_path)
            if file_info:
                index["files"].append(file_info)
                index["total_files"] += 1
                index["total_size_bytes"] += file_info["size_bytes"]
                
                # 统计文件类型
                ext = file_info["extension"]
                if ext:
                    index["file_types"][ext] = index["file_types"].get(ext, 0) + 1
                
                # 按一级分类统计
                try:
                    rel_path = file_path.relative_to(base_path)
                    parts = rel_path.parts
                    if len(parts) > 0:
                        category = parts[0]
                        if category not in index["categories"]:
                            index["categories"][category] = {"count": 0, "size_bytes": 0}
                        index["categories"][category]["count"] += 1
                        index["categories"][category]["size_bytes"] += file_info["size_bytes"]
                except Exception as e:
                    print(f"警告: 无法计算分类 {file_path}: {e}")
    
    index["total_size_human"] = format_size(index["total_size_bytes"])
    
    # 按修改时间排序
    index["files"].sort(key=lambda x: x["modified_time"], reverse=True)
    
    print(f"扫描完成: 共 {index['total_files']} 个文件, 总大小 {index['total_size_human']}")
    
    return index


def save_index(index: Dict[str, Any], output_path: Path):
    """保存索引到 JSON 文件"""
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
        print(f"索引文件已保存: {output_path}")
    except Exception as e:
        print(f"错误: 无法保存索引文件 {output_path}: {e}")


def main():
    """主函数"""
    # 获取资源收集目录路径
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    resources_dir = project_root / "资源收集"
    output_file = resources_dir / "resources_index.json"
    
    print("=" * 60)
    print("资源索引生成工具")
    print("=" * 60)
    
    # 扫描目录
    index = scan_directory(resources_dir)
    
    # 保存索引
    save_index(index, output_file)
    
    # 输出统计信息
    print("\n" + "=" * 60)
    print("统计信息:")
    print(f"  总文件数: {index['total_files']}")
    print(f"  总大小: {index['total_size_human']}")
    print(f"  文件类型数: {len(index['file_types'])}")
    print(f"  分类数: {len(index['categories'])}")
    
    if index['file_types']:
        print("\n文件类型分布:")
        sorted_types = sorted(index['file_types'].items(), key=lambda x: x[1], reverse=True)
        for ext, count in sorted_types[:10]:
            print(f"  {ext or '(无扩展名)'}: {count} 个文件")
    
    if index['categories']:
        print("\n分类统计:")
        for category, stats in sorted(index['categories'].items()):
            print(f"  {category}: {stats['count']} 个文件, {format_size(stats['size_bytes'])}")
    
    print("=" * 60)
    print("索引生成完成!")


if __name__ == "__main__":
    main()
