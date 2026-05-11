"""
批量替换 print 为 logger 的自动化脚本
"""

import re
import os
from pathlib import Path
from typing import List, Tuple


def has_logger_import(content: str) -> bool:
    """检查文件是否已经导入了 logger"""
    return 'logger' in content and ('from app.core.logger import logger' in content or
                                     'from app.modules.core.logger import logger' in content or
                                     'import logging' in content)


def add_logger_import(content: str) -> str:
    """在文件开头添加 logger 导入"""
    # 检查是否已经有 logger 导入
    if 'from app.core.logger import logger' in content:
        return content
    if 'from app.modules.core.logger import logger' in content:
        return content

    # 查找导入区域
    lines = content.split('\n')
    insert_pos = 0

    # 找到最后一个 import 或 from ... import 语句的位置
    for i, line in enumerate(lines):
        if line.startswith('import ') or line.startswith('from '):
            insert_pos = i + 1

    # 确定使用哪个 logger 路径
    if 'app.modules' in content:
        logger_import = 'from app.modules.core.logger import logger'
    else:
        logger_import = 'from app.core.logger import logger'

    # 插入导入语句
    lines.insert(insert_pos, logger_import)
    lines.insert(insert_pos + 1, '')

    return '\n'.join(lines)


def replace_print_with_logger(content: str) -> Tuple[str, int]:
    """
    替换 print 语句为 logger

    Returns:
        Tuple[str, int]: (新内容, 替换次数)
    """
    replacement_count = 0

    # 模式1: print("消息") -> logger.info("消息")
    pattern1 = r'^(\s*)print\((.+?)\)\s*$'

    def replacer(match):
        nonlocal replacement_count
        indent = match.group(1)
        message = match.group(2)

        # 跳过已经被注释的 print
        if message.startswith('#'):
            return match.group(0)

        # 判断日志级别
        message_lower = message.lower()
        if 'error' in message_lower or '失败' in message_lower or '异常' in message_lower:
            level = 'error'
        elif 'warning' in message_lower or 'warn' in message_lower or '警告' in message_lower:
            level = 'warning'
        elif 'debug' in message_lower:
            level = 'debug'
        else:
            level = 'info'

        replacement_count += 1
        return f'{indent}logger.{level}({message})'

    new_content = re.sub(pattern1, replacer, content, flags=re.MULTILINE)

    return new_content, replacement_count


def process_file(file_path: Path) -> Tuple[bool, int]:
    """
    处理单个文件

    Returns:
        Tuple[bool, int]: (是否修改, 替换次数)
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            original_content = f.read()

        content = original_content
        modified = False

        # 检查是否有 print 语句
        if not re.search(r'^\s*print\(', content, re.MULTILINE):
            return False, 0

        # 添加 logger 导入（如果需要）
        if not has_logger_import(content):
            content = add_logger_import(content)
            modified = True

        # 替换 print 为 logger
        new_content, count = replace_print_with_logger(content)

        if count > 0:
            modified = True
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"[OK] {file_path}: replaced {count} print statements")
        else:
            print(f"[-] {file_path}: no changes needed")

        return modified, count

    except Exception as e:
        print(f"[ERROR] {file_path}: failed - {str(e)}")
        return False, 0


def main():
    """主函数"""
    app_dir = Path(__file__).parent.parent / 'app'

    if not app_dir.exists():
        print(f"Error: directory not found - {app_dir}")
        return

    # 查找所有 Python 文件
    py_files = list(app_dir.rglob('*.py'))
    print(f"Found {len(py_files)} Python files\n")

    total_modified = 0
    total_replacements = 0

    for file_path in py_files:
        # 跳过虚拟环境和缓存目录
        if '.venv' in str(file_path) or '__pycache__' in str(file_path):
            continue

        modified, count = process_file(file_path)
        if modified:
            total_modified += 1
            total_replacements += count

    print(f"\n{'='*60}")
    print(f"Done!")
    print(f"  Files modified: {total_modified}")
    print(f"  Total replacements: {total_replacements}")
    print(f"{'='*60}")


if __name__ == '__main__':
    main()
